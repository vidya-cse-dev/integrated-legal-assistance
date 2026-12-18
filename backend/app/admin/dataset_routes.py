
import csv
import json
import uuid
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Literal
from zipfile import BadZipFile

import pandas as pd
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import inspect as sqlalchemy_inspect
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.security import (
    Principal,
    get_current_principal,
    require_admin,
    require_approved_staff,
)
from app.db.database import get_db
from app.models.dataset_upload import DatasetUpload
from app.models.court_case import CourtCase
from app.models.auth_user import AuthUser
from app.services.data_ingestion import (
    DOMAIN_REQUIRED_FIELDS,
    SUPPORTED_FORMATS,
    SUPPORTED_DOMAINS,
    build_ingestion_report,
    prepare_ingestion,
)
from app.services.audit import record_audit
from app.services.court_ml import run_court_analyses
from app.services.notifications import send_admin_email
from app.models.uploaded_case_status import UploadedCaseStatus

router = APIRouter(prefix="/admin/datasets", tags=["Dataset Management"])

UPLOAD_DIR = Path(__file__).resolve().parents[3] / "uploads" / "datasets"
DEMO_COURT_DATASET = (
    Path(__file__).resolve().parents[3]
    / "datasets"
    / "court"
    / "court_admin_historical_case_dataset.csv"
)
MAX_FILE_SIZE = 1024 * 1024 * 1024

MAX_PREVIEW_ROWS = 25
INGESTION_PREVIEW_ROWS = 10

COURT_MODEL_INVENTORY = [
    {
        "key": "duration_random_forest",
        "artifact_status": "on_demand_not_persisted",
        "execution_status": "candidate_selection_on_dataset",
        "candidate_algorithms": [
            "RandomForestRegressor",
            "GradientBoostingRegressor",
            "DummyRegressor",
        ],
        "selection_metric": "training-only cross-validated MAE",
    },
    {
        "key": "filing_time_random_forest",
        "artifact_status": "on_demand_not_persisted",
        "execution_status": "candidate_selection_on_dataset",
        "candidate_algorithms": [
            "RandomForestRegressor",
            "GradientBoostingRegressor",
            "DummyRegressor",
        ],
        "selection_metric": "training-only cross-validated MAE",
    },
    {
        "key": "justice_duration",
        "artifact_status": "historical",
        "execution_status": "blocked",
        "missing_input": "cleaned/justice_2018_training_candidate.csv",
    },
    {
        "key": "kmeans",
        "artifact_status": "trainer_only",
        "execution_status": "blocked",
        "missing_input": "Reproducible candidate input and fitted output artifact",
    },
    {
        "key": "time_series",
        "artifact_status": "historical_report",
        "execution_status": "blocked",
        "missing_input": "cleaned/justice_2018_training_candidate.csv",
    },
    {
        "key": "correlation",
        "artifact_status": "historical_report",
        "execution_status": "blocked",
        "missing_input": "cleaned/justice_2018_training_candidate.csv",
    },
]


class CourtModelsRunRequest(BaseModel):
    mode: Literal["demo", "upload"]
    dataset_id: int | None = None


class UploadedCaseStatusUpdate(BaseModel):
    row_index: int
    case_number: str
    status: Literal["pending", "ongoing", "closed"]
    public_user_id: int | None = None
    lawyer_user_id: int | None = None
    decision_date: date | None = None
    status_remarks: str | None = Field(default=None, max_length=2000)


def _uploaded_dataset_for_staff(
    db: Session,
    dataset_id: int,
    principal: Principal,
) -> DatasetUpload:
    if principal.access_request is None:
        raise HTTPException(
            status_code=403,
            detail="Approved court registration is required.",
        )
    record = (
        db.query(DatasetUpload)
        .filter(
            DatasetUpload.id == dataset_id,
            DatasetUpload.uploaded_by_id == principal.user.id,
            DatasetUpload.approval_status == "approved",
            DatasetUpload.validation_status == "valid",
        )
        .first()
    )
    if record is None:
        raise HTTPException(
            status_code=404,
            detail="Approved dataset not found for this account.",
        )
    report = _report(record)
    if (
        report.get("archived_at")
        or report.get("invalid_rows", 0) != 0
        or report.get("dataset_type", record.source_type)
        not in {"court_cases", "historical_cases"}
    ):
        raise HTTPException(
            status_code=422,
            detail="Only approved, valid court-case datasets can be managed.",
        )
    return record


def _uploaded_status(
    value: object,
    *,
    missing_status: str = "unverified",
    decision_date: object = None,
) -> str:
    has_decision_date = not pd.isna(
        pd.to_datetime(decision_date, errors="coerce")
    )
    if has_decision_date:
        return "closed"
    if value is None or pd.isna(value) or not str(value).strip():
        return missing_status
    normalized = str(value).strip().casefold().replace(" ", "_")
    if normalized in {"closed", "complete", "completed", "disposed"}:
        return "closed"
    if normalized in {"in_progress", "ongoing", "active"}:
        return "ongoing"
    if normalized == "pending":
        return "pending"
    return "unverified"


def _analytics_status_group(value: str) -> str:
    return _uploaded_status(value)


def _uploaded_status_source(
    value: object,
    *,
    source_status: object,
    dataset_type: str,
    decision_date: object = None,
) -> str:
    allowed_sources = {
        "source_provided",
        "inferred_disposal_date",
        "defaulted_pending",
        "unverified",
        "manual_verification",
    }
    normalized = str(value or "").strip().casefold()
    if normalized in allowed_sources:
        return normalized
    has_decision_date = not pd.isna(
        pd.to_datetime(decision_date, errors="coerce")
    )
    if has_decision_date:
        return "inferred_disposal_date"
    if source_status is not None and not pd.isna(source_status):
        source_value = str(source_status).strip().casefold().replace(" ", "_")
        if source_value in {
            "pending",
            "ongoing",
            "in_progress",
            "active",
            "closed",
            "disposed",
            "complete",
            "completed",
        }:
            return "source_provided"
    if (
        (source_status is None or pd.isna(source_status) or not str(source_status).strip())
        and dataset_type == "court_cases"
    ):
        return "defaulted_pending"
    return "unverified"


def _report(record: DatasetUpload) -> dict:
    try:
        report = json.loads(record.validation_report or "{}")
    except json.JSONDecodeError:
        report = {}
    if not isinstance(report, dict):
        report = {}
    return report


def _case_dataset_type(record: DatasetUpload) -> str:
    if record.source_type != "unknown":
        return _report(record).get("dataset_type", record.source_type)
    return _report(record).get("dataset_type", "court_cases")


def _dataset_summary(record: DatasetUpload) -> dict:
    report = _report(record)
    return {
        "id": record.id,
        "dataset_id": record.id,
        "filename": record.filename,
        "uploaded_by": record.uploaded_by,
        "uploaded_by_id": record.uploaded_by_id,
        "uploaded_at": record.uploaded_at.isoformat() if record.uploaded_at else None,
        "source_type": (
            record.source_type
            if record.source_type != "unknown"
            else report.get("dataset_type", "unknown")
        ),
        "validation_status": record.validation_status,
        "processing_status": (
            record.processing_status
            if record.processing_status != "unknown"
            else report.get("processing_status", "unknown")
        ),
        "approval_status": record.approval_status,
        "validation_report": report,
        "review_notes": record.review_notes,
        "created_at": record.created_at,
        "reviewed_at": record.reviewed_at,
    }


def _read_stored_dataframe(record: DatasetUpload) -> pd.DataFrame:
    report = _report(record)
    canonical_filename = report.get("canonical_filename")
    stored_path = _stored_dataset_path(canonical_filename or record.stored_filename)
    try:
        if stored_path.suffix.lower() == ".csv":
            dataframe = pd.read_csv(
                stored_path,
                dtype=object,
                nrows=MAX_PREVIEW_ROWS,
            )
        elif stored_path.suffix.lower() == ".xlsx":
            dataframe = pd.read_excel(
                stored_path,
                engine="openpyxl",
                dtype=object,
                nrows=MAX_PREVIEW_ROWS,
            )
        else:
            raise HTTPException(
                status_code=422,
                detail="Stored dataset format is unsupported.",
            )
        columns = report.get("columns")
        if isinstance(columns, list):
            preview_columns = [str(column) for column in columns[: len(dataframe.columns)]]
            dataframe = dataframe.iloc[:, : len(preview_columns)].copy()
            dataframe.columns = preview_columns
        return dataframe
    except (OSError, ValueError, pd.errors.ParserError) as exc:
        raise HTTPException(
            status_code=422,
            detail="Stored dataset could not be read for preview.",
        ) from exc


def _read_full_stored_dataframe(record: DatasetUpload) -> pd.DataFrame:
    report = _report(record)
    canonical_filename = report.get("canonical_filename")
    stored_path = _stored_dataset_path(canonical_filename or record.stored_filename)
    try:
        if stored_path.suffix.lower() == ".csv":
            dataframe = pd.read_csv(stored_path, dtype=object)
        elif stored_path.suffix.lower() == ".xlsx":
            dataframe = pd.read_excel(
                stored_path,
                engine="openpyxl",
                dtype=object,
            )
        else:
            raise HTTPException(
                status_code=422,
                detail="Stored dataset format is unsupported.",
            )
        report_columns = report.get("columns")
        if isinstance(report_columns, list) and len(report_columns) == len(dataframe.columns):
            dataframe.columns = [str(column).strip().casefold() for column in report_columns]
        else:
            dataframe.columns = [str(column).strip().casefold() for column in dataframe.columns]
        return dataframe
    except (OSError, ValueError, pd.errors.ParserError, BadZipFile) as exc:
        raise HTTPException(
            status_code=422,
            detail="Stored dataset could not be read for analytics.",
        ) from exc


@router.post("/analytics/models/run")
def run_court_models(
    request: CourtModelsRunRequest,
    db: Session = Depends(get_db),
    principal: Principal = Depends(require_approved_staff),
):
    if request.mode == "demo":
        if not DEMO_COURT_DATASET.is_file():
            raise HTTPException(
                status_code=503,
                detail="The checked-in historical case dataset is unavailable.",
            )
        try:
            dataframe = pd.read_csv(DEMO_COURT_DATASET, low_memory=False)
        except (OSError, ValueError, pd.errors.ParserError) as exc:
            raise HTTPException(
                status_code=503,
                detail="The checked-in historical case dataset could not be read.",
            ) from exc
        filename = DEMO_COURT_DATASET.name
        dataset_id = None
    else:
        if request.dataset_id is None:
            raise HTTPException(
                status_code=422,
                detail="Select an approved dataset before running analyses.",
            )
        record = (
            db.query(DatasetUpload)
            .filter(
                DatasetUpload.id == request.dataset_id,
                DatasetUpload.uploaded_by_id == principal.user.id,
                DatasetUpload.approval_status == "approved",
                DatasetUpload.validation_status == "valid",
            )
            .first()
        )
        if record is None:
            raise HTTPException(
                status_code=404,
                detail="Approved dataset not found for this account.",
            )
        report = _report(record)
        if (
            report.get("archived_at")
            or report.get("invalid_rows", 0) != 0
            or report.get("dataset_type", "court_cases")
            not in {"court_cases", "historical_cases"}
        ):
            raise HTTPException(
                status_code=422,
                detail="Only approved, valid court-case datasets can be analyzed.",
            )
        dataframe = _read_full_stored_dataframe(record)
        filename = record.filename
        dataset_id = record.id

    return {
        "executed_at": datetime.now(timezone.utc).isoformat(),
        "source": {
            "mode": request.mode,
            "dataset_id": dataset_id,
            "filename": filename,
        },
        "results": run_court_analyses(dataframe),
        "limitations": [
            "Results describe the selected historical dataset and are not legal advice or decisions.",
            "Duration estimates are not predictions of remaining time for active cases.",
            "Each analysis runs only when its required columns and minimum usable records are present.",
        ],
    }


def _stored_dataset_path(filename: str) -> Path:
    if not filename or Path(filename).name != filename:
        raise HTTPException(status_code=404, detail="Stored dataset is unavailable.")
    stored_path = (UPLOAD_DIR / filename).resolve()
    if stored_path.parent != UPLOAD_DIR.resolve() or not stored_path.is_file():
        raise HTTPException(status_code=404, detail="Stored dataset is unavailable.")
    return stored_path


def _serialized_standardized_data(dataframe: pd.DataFrame) -> bytes:
    return dataframe.to_csv(index=False, lineterminator="\n").encode("utf-8")


def _analytics_value(value, default: str = "") -> str:
    if value is None or pd.isna(value):
        return default
    return str(value).strip() or default


def _analytics_date(value) -> date | None:
    if value is None or pd.isna(value):
        return None
    parsed = pd.to_datetime(value, errors="coerce")
    return None if pd.isna(parsed) else parsed.date()


def _ensure_uploaded_case_status_rows(
    db: Session,
    dataset: DatasetUpload,
    *,
    actor_id: int,
    default_court: str,
    dataframe: pd.DataFrame | None = None,
) -> int:
    if dataframe is None:
        dataframe = _read_full_stored_dataframe(dataset)
    if "case_number" not in dataframe.columns:
        raise HTTPException(
            status_code=422,
            detail=f"Approved dataset {dataset.id} is missing case_number.",
        )
    existing = {
        item.case_key: item
        for item in db.query(UploadedCaseStatus)
        .filter(UploadedCaseStatus.dataset_id == dataset.id)
        .all()
    }
    excluded_case_keys = {
        str(key) for key in _report(dataset).get("excluded_case_keys", [])
    }
    new_rows = []
    normalized_legacy_keys = 0
    for row_index, (_, row) in enumerate(dataframe.iterrows()):
        case_number = _analytics_value(row.get("case_number"))
        if not case_number:
            continue
        case_key = str(row_index)
        legacy_key = f"{row_index}:{case_number.casefold()}"
        if case_key in excluded_case_keys or legacy_key in excluded_case_keys:
            continue
        if case_key in existing:
            continue
        legacy = existing.get(legacy_key)
        if legacy is not None:
            legacy.case_key = case_key
            existing[case_key] = legacy
            normalized_legacy_keys += 1
            continue
        case_status = _uploaded_status(
            row.get("status"),
            missing_status=(
                "pending" if _case_dataset_type(dataset) == "court_cases" else "unverified"
            ),
            decision_date=row.get("decision_date"),
        )
        status_source = _uploaded_status_source(
            row.get("status_source"),
            source_status=row.get("status"),
            dataset_type=_case_dataset_type(dataset),
            decision_date=row.get("decision_date"),
        )
        new_rows.append(UploadedCaseStatus(
            dataset_id=dataset.id,
            case_number=case_number[:100],
            case_key=case_key,
            title=_analytics_value(row.get("title"), case_number)[:250],
            case_type=_analytics_value(row.get("case_type"), "Unknown")[:100],
            court_name=_analytics_value(row.get("court_name"), default_court)[:200],
            filing_date=_analytics_date(row.get("filing_date")),
            status=case_status,
            status_source=status_source,
            decision_date=(
                _analytics_date(row.get("decision_date"))
                if case_status == "closed"
                else None
            ),
            updated_by_id=dataset.uploaded_by_id or actor_id,
        ))
    if new_rows:
        db.add_all(new_rows)
        db.flush()
    return len(new_rows) + normalized_legacy_keys


def _analytics_case(
    *,
    case_number: str,
    title: str,
    case_type: str,
    court_name: str,
    status: str,
    filing_date,
    decision_date,
    next_hearing_date,
    source: str,
    source_id: int | None = None,
    source_label: str,
) -> dict:
    filing = _analytics_date(filing_date)
    decision = _analytics_date(decision_date)
    hearing = _analytics_date(next_hearing_date)
    normalized_case_number = case_number.casefold()
    normalized_court = court_name.casefold()
    return {
        "case_number": case_number,
        "title": title,
        "case_type": case_type or "Unknown",
        "court_name": court_name or "Unknown",
        "status": status.casefold() or "unknown",
        "filing_date": filing,
        "decision_date": decision,
        "next_hearing_date": hearing,
        "source": source,
        "source_id": source_id,
        "source_label": source_label,
        "dedupe_key": f"{normalized_court}\x00{normalized_case_number}",
    }


def _aggregate_analytics_cases(records: list[dict]) -> dict:
    count = len(records)
    type_counts = Counter(record["case_type"] for record in records)
    court_counts = Counter(record["court_name"] for record in records)
    status_counts = Counter(record["status"] for record in records)
    grouped_status_counts = Counter(
        _analytics_status_group(record["status"]) for record in records
    )
    monthly_filed = Counter(
        record["filing_date"].strftime("%Y-%m")
        for record in records
        if record["filing_date"]
    )
    monthly_disposed = Counter(
        record["decision_date"].strftime("%Y-%m")
        for record in records
        if _analytics_status_group(record["status"]) == "closed"
        and record["decision_date"]
    )
    durations = [
        (record["decision_date"] - record["filing_date"]).days
        for record in records
        if _analytics_status_group(record["status"]) == "closed"
        and record["filing_date"]
        and record["decision_date"]
        and record["decision_date"] >= record["filing_date"]
    ]
    duration_groups = {
        "0-30 days": 0,
        "31-90 days": 0,
        "91-365 days": 0,
        "Over 365 days": 0,
    }
    for duration in durations:
        group = (
            "0-30 days" if duration <= 30
            else "31-90 days" if duration <= 90
            else "91-365 days" if duration <= 365
            else "Over 365 days"
        )
        duration_groups[group] += 1
    upcoming_hearings = sum(
        record["next_hearing_date"] is not None
        and record["next_hearing_date"] >= date.today()
        for record in records
    )
    source_counts = Counter(record["source"] for record in records)
    dataset_counts = Counter(
        (record["source_id"], record["source_label"])
        for record in records
        if record["source"] == "uploaded"
    )
    months = sorted(set(monthly_filed) | set(monthly_disposed))
    return {
        "total_cases": count,
        "pending_cases": grouped_status_counts.get("pending", 0),
        "ongoing_cases": grouped_status_counts.get("ongoing", 0),
        "closed_cases": grouped_status_counts.get("closed", 0),
        "unverified_cases": grouped_status_counts.get("unverified", 0),
        "disposed_cases": grouped_status_counts.get("closed", 0),
        "case_status_distribution": [
            {"status": name, "count": grouped_status_counts.get(name, 0)}
            for name in ("pending", "ongoing", "closed")
        ],
        "upcoming_hearings": upcoming_hearings,
        "average_duration_days": (
            round(sum(durations) / len(durations), 1) if durations else None
        ),
        "duration_case_count": len(durations),
        "duration_distribution": duration_groups,
        "by_type": [
            {
                "label": label,
                "count": value,
                "percentage": round(value * 100 / count, 1) if count else 0,
            }
            for label, value in sorted(type_counts.items(), key=lambda item: (-item[1], item[0]))
        ],
        "by_court": [
            {
                "label": label,
                "count": value,
                "percentage": round(value * 100 / count, 1) if count else 0,
            }
            for label, value in sorted(court_counts.items(), key=lambda item: (-item[1], item[0]))
        ],
        "by_status": [
            {"label": label, "count": value}
            for label, value in sorted(status_counts.items())
        ],
        "by_month": [
            {
                "month": month,
                "filed": monthly_filed.get(month, 0),
                "disposed": monthly_disposed.get(month, 0),
            }
            for month in months
        ],
        "source_breakdown": [
            {"source": source, "count": value}
            for source, value in sorted(source_counts.items())
        ],
        "dataset_breakdown": [
            {"dataset_id": dataset_id, "label": label, "count": value}
            for (dataset_id, label), value in sorted(
                dataset_counts.items(),
                key=lambda item: (item[0][1].casefold(), item[0][0] or 0),
            )
        ],
        "filing_dates_available": bool(monthly_filed),
        "status_available": bool(status_counts),
        "hearing_dates_available": any(
            record["next_hearing_date"] for record in records
        ),
    }


def _combined_analytics(
    *,
    db: Session,
    principal: Principal,
    available_datasets: list[DatasetUpload],
    data_source: str,
    case_type: str | None,
    status: str | None,
    court_name: str | None,
    date_from: date | None,
    date_to: date | None,
) -> dict:
    if principal.access_request is None:
        raise HTTPException(
            status_code=403,
            detail="Approved court registration is required.",
        )
    if data_source not in {"all", "manual", "uploaded"}:
        raise HTTPException(
            status_code=422,
            detail="data_source must be all, manual, or uploaded.",
        )

    approved_court = principal.access_request.court_name.strip()
    candidates: list[dict] = []
    if data_source in {"all", "manual"}:
        manual_cases = (
            db.query(CourtCase)
            .filter(CourtCase.court_name == approved_court)
            .order_by(CourtCase.id)
            .all()
        )
        for record in manual_cases:
            candidates.append(_analytics_case(
                case_number=_analytics_value(record.case_number),
                title=_analytics_value(record.title),
                case_type=_analytics_value(record.case_type, "Unknown"),
                court_name=_analytics_value(record.court_name, "Unknown"),
                status=_analytics_value(record.status, "unknown"),
                filing_date=record.filing_date,
                decision_date=record.decision_date,
                next_hearing_date=record.next_hearing_date,
                source="manual",
                source_label="Manually registered cases",
            ))

    dataset_record_count = 0
    status_table_available = (
        sqlalchemy_inspect(db.get_bind()).has_table(UploadedCaseStatus.__tablename__)
        if data_source in {"all", "uploaded"}
        else False
    )
    if data_source in {"all", "uploaded"}:
        for dataset in available_datasets:
            dataframe = _read_full_stored_dataframe(dataset)
            required_columns = {"case_number", "filing_date"}
            if not required_columns.issubset(dataframe.columns):
                raise HTTPException(
                    status_code=422,
                    detail=f"Approved dataset {dataset.id} is missing required analytics columns.",
                )
            overlays = (
                {
                    item.case_key: item
                    for item in db.query(UploadedCaseStatus)
                    .filter(UploadedCaseStatus.dataset_id == dataset.id)
                    .all()
                }
                if status_table_available
                else {}
            )
            for row_index, (_, row) in enumerate(dataframe.iterrows()):
                case_number = _analytics_value(row.get("case_number"))
                if not case_number:
                    continue
                overlay = (
                    overlays.get(str(row_index))
                    or overlays.get(f"{row_index}:{case_number.casefold()}")
                )
                status_value = (
                    _uploaded_status(
                        overlay.status,
                        decision_date=overlay.decision_date or row.get("decision_date"),
                    )
                    if overlay is not None
                    else _uploaded_status(
                        row.get("status"),
                        missing_status=(
                            "pending"
                            if _case_dataset_type(dataset) == "court_cases"
                            else "unverified"
                        ),
                        decision_date=row.get("decision_date"),
                    )
                )
                decision_date = (
                    overlay.decision_date
                    if overlay is not None and overlay.decision_date
                    else row.get("decision_date")
                )
                candidates.append(_analytics_case(
                    case_number=case_number,
                    title=(
                        overlay.title if overlay is not None
                        else _analytics_value(row.get("title"))
                    ),
                    case_type=(
                        overlay.case_type if overlay is not None
                        else _analytics_value(row.get("case_type"), "Unknown")
                    ),
                    court_name=(
                        overlay.court_name if overlay is not None
                        else _analytics_value(row.get("court_name"), "Unknown")
                    ),
                    status=status_value,
                    filing_date=(
                        overlay.filing_date
                        if overlay is not None and overlay.filing_date
                        else row.get("filing_date")
                    ),
                    decision_date=decision_date,
                    next_hearing_date=(
                        None
                        if status_value == "closed"
                        else row.get("next_hearing_date")
                    ),
                    source="uploaded",
                    source_id=dataset.id,
                    source_label=dataset.filename,
                ))
                dataset_record_count += 1

    filtered = []
    for record in candidates:
        if case_type and record["case_type"].casefold() != case_type.strip().casefold():
            continue
        if status and record["status"] != status.strip().casefold():
            continue
        if court_name and record["court_name"].casefold() != court_name.strip().casefold():
            continue
        if date_from and (
            record["filing_date"] is None or record["filing_date"] < date_from
        ):
            continue
        if date_to and (
            record["filing_date"] is None or record["filing_date"] > date_to
        ):
            continue
        filtered.append(record)

    # Prefer the live case record when an uploaded file repeats that same case.
    filtered.sort(key=lambda record: (record["source"] != "manual", record["source_id"] or 0))
    unique_by_key: dict[str, dict] = {}
    for record in filtered:
        unique_by_key.setdefault(record["dedupe_key"], record)
    unique_records = list(unique_by_key.values())
    dataset_wide = _aggregate_analytics_cases(unique_records)
    court_records = [
        record for record in unique_records
        if record["court_name"].casefold() == approved_court.casefold()
    ]
    court_specific = _aggregate_analytics_cases(court_records)
    source_rows = len(filtered)

    return {
        "available_datasets": [
            {
                "id": record.id,
                "filename": record.filename,
                "created_at": record.created_at,
            }
            for record in available_datasets
        ],
        "selected_dataset": None,
        "approved_court_name": approved_court,
        "scope": "all_sources",
        "data_source": data_source,
        "total_rows": source_rows,
        "valid_rows": len(unique_records),
        "invalid_rows": 0,
        "duplicate_records_removed": source_rows - len(unique_records),
        "dataset_cases": dataset_record_count,
        "column_profile": [],
        "dataset_wide": dataset_wide,
        "court_specific": court_specific,
        "total_cases": dataset_wide["total_cases"],
        "pending_cases": dataset_wide["pending_cases"],
        "disposed_cases": dataset_wide["disposed_cases"],
        "upcoming_hearings": dataset_wide["upcoming_hearings"],
        "average_duration_days": dataset_wide["average_duration_days"],
        "duration_distribution": dataset_wide["duration_distribution"],
        "duration_case_count": dataset_wide["duration_case_count"],
        "status_available": dataset_wide["status_available"],
        "hearing_dates_available": dataset_wide["hearing_dates_available"],
        "filters": {
            "case_types": [item["label"] for item in dataset_wide["by_type"]],
            "statuses": [item["label"] for item in dataset_wide["by_status"]],
            "courts": [item["label"] for item in dataset_wide["by_court"]],
            "case_type_available": bool(dataset_wide["by_type"]),
            "court_available": bool(dataset_wide["by_court"]),
            "filing_date_available": dataset_wide["filing_dates_available"],
        },
        "source_breakdown": dataset_wide["source_breakdown"],
        "dataset_breakdown": dataset_wide["dataset_breakdown"],
        "model_inventory": COURT_MODEL_INVENTORY,
        "document_analytics": {
            "available": False,
            "reason": (
                "Court documents currently store file metadata only; validated "
                "structured case fields are not extracted from those files."
            ),
        },
    }


@router.get("/analytics/status-distribution/mine")
def get_my_case_status_distribution(
    db: Session = Depends(get_db),
    principal: Principal = Depends(require_approved_staff),
):
    if principal.access_request is None:
        raise HTTPException(
            status_code=403,
            detail="Approved court registration is required.",
        )
    approved_court = principal.access_request.court_name.strip()
    available_records = (
        db.query(DatasetUpload)
        .filter(
            DatasetUpload.uploaded_by_id == principal.user.id,
            DatasetUpload.approval_status == "approved",
            DatasetUpload.validation_status == "valid",
        )
        .order_by(DatasetUpload.created_at.desc(), DatasetUpload.id.desc())
        .all()
    )
    available = [
        record
        for record in available_records
        if _report(record).get("invalid_rows", 0) == 0
        and not _report(record).get("archived_at")
        and _case_dataset_type(record)
        in {"court_cases", "historical_cases"}
    ]
    materialized_count = sum(
        _ensure_uploaded_case_status_rows(
            db,
            dataset,
            actor_id=principal.user.id,
            default_court=approved_court,
        )
        for dataset in available
    )
    if materialized_count:
        db.commit()

    cases_by_key: dict[tuple[str, str], str] = {}
    manual_cases = (
        db.query(CourtCase)
        .filter(CourtCase.court_name.ilike(approved_court))
        .all()
    )
    for case in manual_cases:
        if case.court_name.strip().casefold() != approved_court.casefold():
            continue
        key = (case.court_name.strip().casefold(), case.case_number.strip().casefold())
        cases_by_key[key] = _uploaded_status(
            case.status,
            decision_date=case.decision_date,
        )

    uploaded_rows = []
    if available:
        uploaded_rows = (
            db.query(UploadedCaseStatus, DatasetUpload.created_at)
            .join(DatasetUpload, DatasetUpload.id == UploadedCaseStatus.dataset_id)
            .filter(
                UploadedCaseStatus.dataset_id.in_([item.id for item in available]),
                UploadedCaseStatus.court_name.ilike(approved_court),
            )
            .order_by(
                UploadedCaseStatus.updated_at.desc(),
                DatasetUpload.created_at.desc(),
                UploadedCaseStatus.id.desc(),
            )
            .all()
        )
    for uploaded_case, _created_at in uploaded_rows:
        if uploaded_case.court_name.strip().casefold() != approved_court.casefold():
            continue
        key = (
            uploaded_case.court_name.strip().casefold(),
            uploaded_case.case_number.strip().casefold(),
        )
        cases_by_key.setdefault(
            key,
            _uploaded_status(
                uploaded_case.status,
                decision_date=uploaded_case.decision_date,
            ),
        )

    status_counts = Counter(cases_by_key.values())
    return {
        "statuses": [
            {"status": name, "count": status_counts.get(name, 0)}
            for name in ("pending", "ongoing", "closed")
        ],
        "unverified_cases": status_counts.get("unverified", 0),
        "total_cases": len(cases_by_key),
    }


async def _read_upload(file: UploadFile) -> bytes:
    content = await file.read(MAX_FILE_SIZE + 1)
    if not content:
        raise HTTPException(status_code=400, detail="The file is empty.")
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=413,
            detail="Maximum dataset upload size is 1 GB (1,024 MB).",
        )
    return content


def _validate_ingestion_domain(domain: str) -> None:
    if domain not in SUPPORTED_DOMAINS:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported dataset type. Choose one of: {', '.join(SUPPORTED_DOMAINS)}.",
        )


def _prepare_uploaded_data(
    content: bytes,
    filename: str,
    domain: str,
    mappings: dict[str, str] | None = None,
):
    _validate_ingestion_domain(domain)
    try:
        return prepare_ingestion(content, filename, domain, mappings)
    except ImportError as exc:
        raise HTTPException(
            status_code=503,
            detail="A parser dependency for this file format is unavailable.",
        ) from exc
    except (
        csv.Error,
        ValueError,
        OSError,
        BadZipFile,
        UnicodeDecodeError,
        pd.errors.ParserError,
    ) as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc) if isinstance(exc, ValueError) else "Could not safely parse the uploaded dataset.",
        ) from exc


def _save_dataset_upload(
    *,
    original_name: str,
    content: bytes,
    dataframe: pd.DataFrame,
    validation_report: dict,
    db: Session,
    principal: Principal,
) -> DatasetUpload:
    detected_format = validation_report["detected_format"]
    stored_extension = {
        "CSV": ".csv",
        "XLS": ".xls",
        "XLSX": ".xlsx",
        "JSON": ".json",
        "XML": ".xml",
        "TXT": ".txt",
        "PDF": ".pdf",
    }[detected_format]
    validation_report["file_size_bytes"] = len(content)
    validation_report["outcome"] = (
        "accepted_with_warnings"
        if validation_report["validation_status"] == "valid"
        and validation_report["warnings"]
        else "awaiting_approval"
        if validation_report["validation_status"] == "valid"
        else "stored_for_review"
    )
    validation_report["processing_status"] = (
        "awaiting_approval"
        if validation_report["validation_status"] == "valid"
        else "validation_failed"
    )
    stored_path: Path | None = None
    canonical_path: Path | None = None
    try:
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        file_id = uuid.uuid4().hex
        stored_name = f"{file_id}{stored_extension}"
        canonical_name = f"{file_id}.canonical.csv"
        stored_path = UPLOAD_DIR / stored_name
        canonical_path = UPLOAD_DIR / canonical_name
        stored_path.write_bytes(content)
        canonical_path.write_bytes(_serialized_standardized_data(dataframe))
        validation_report["canonical_filename"] = canonical_name
        record = DatasetUpload(
            filename=original_name,
            stored_filename=stored_name,
            uploaded_by=principal.user.email,
            uploaded_by_id=principal.user.id,
            uploaded_at=datetime.now(timezone.utc).replace(tzinfo=None),
            source_type=validation_report["dataset_type"],
            processing_status=validation_report["processing_status"],
            validation_status=validation_report["validation_status"],
            approval_status="pending",
            validation_report=json.dumps(validation_report, separators=(",", ":")),
        )
        db.add(record)
        db.flush()
        if (
            record.validation_status == "valid"
            and record.source_type in {"court_cases", "historical_cases"}
        ):
            _ensure_uploaded_case_status_rows(
                db,
                record,
                actor_id=principal.user.id,
                default_court=(
                    principal.access_request.court_name
                    if principal.access_request is not None
                    else ""
                ),
                dataframe=dataframe,
            )
        record_audit(
            db,
            actor_id=principal.user.id,
            action="dataset_uploaded",
            record_type="dataset",
            record_id=record.id,
            details={
                "validation_status": record.validation_status,
                "row_count": validation_report["total_rows"],
                "invalid_rows": validation_report["invalid_rows"],
                "detected_format": detected_format,
                "dataset_type": validation_report["dataset_type"],
            },
        )
        db.commit()
        db.refresh(record)
        send_admin_email(
            subject=f"Dataset approval required: {record.filename}",
            body=(
                "A new court dataset has been uploaded and requires admin review.\n\n"
                f"Dataset ID: {record.id}\n"
                f"Filename: {record.filename}\n"
                f"Uploaded by: {record.uploaded_by}\n"
                f"Rows: {validation_report['total_rows']}\n"
                f"Detected format: {detected_format}\n"
                f"Validation status: {record.validation_status}\n"
                "Approval status: Pending\n\n"
                "Open the NyayaMarga Admin Dashboard to review this dataset."
            ),
        )
        return record
    except OSError as exc:
        db.rollback()
        for path in (stored_path, canonical_path):
            if path is not None and path.exists():
                path.unlink()
        raise HTTPException(status_code=500, detail="Dataset files could not be stored.") from exc
    except SQLAlchemyError as exc:
        db.rollback()
        for path in (stored_path, canonical_path):
            if path is not None and path.exists():
                path.unlink()
        raise HTTPException(status_code=500, detail="Dataset metadata could not be saved.") from exc


@router.get("/analytics/mine")
def get_my_dataset_analytics(
    dataset_id: int | None = None,
    scope: str = "selected",
    data_source: str = "all",
    case_type: str | None = None,
    status: str | None = None,
    court_name: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    db: Session = Depends(get_db),
    principal: Principal = Depends(require_approved_staff),
):
    if scope not in {"selected", "all"}:
        raise HTTPException(
            status_code=422,
            detail="scope must be selected or all.",
        )
    if date_from and date_to and date_from > date_to:
        raise HTTPException(
            status_code=400,
            detail="date_from must not be after date_to.",
        )
    available_records = (
        db.query(DatasetUpload)
        .filter(
            DatasetUpload.uploaded_by_id == principal.user.id,
            DatasetUpload.approval_status == "approved",
            DatasetUpload.validation_status == "valid",
        )
        .order_by(DatasetUpload.created_at.desc(), DatasetUpload.id.desc())
        .all()
    )
    available = [
        record
        for record in available_records
        if _report(record).get("invalid_rows", 0) == 0
        and not _report(record).get("archived_at")
        and _report(record).get("dataset_type", "court_cases")
        in {"court_cases", "historical_cases"}
    ]
    if scope == "all":
        return _combined_analytics(
            db=db,
            principal=principal,
            available_datasets=available,
            data_source=data_source,
            case_type=case_type,
            status=status,
            court_name=court_name,
            date_from=date_from,
            date_to=date_to,
        )
    if data_source != "all":
        raise HTTPException(
            status_code=422,
            detail="data_source filtering is available when scope=all.",
        )
    selected = next(
        (record for record in available if record.id == dataset_id),
        None,
    ) if dataset_id is not None else (available[0] if available else None)

    response = {
        "available_datasets": [
            {
                "id": record.id,
                "filename": record.filename,
                "created_at": record.created_at,
            }
            for record in available
        ],
        "selected_dataset": None,
        "approved_court_name": (
            principal.access_request.court_name
            if principal.access_request is not None
            else None
        ),
        "dataset_cases": 0,
        "total_cases": 0,
        "by_type": [],
        "by_court": [],
        "by_month": [],
        "filing_dates_available": False,
    }
    if selected is None:
        if dataset_id is not None:
            raise HTTPException(
                status_code=404,
                detail="Approved dataset not found for this account.",
            )
        return response

    if principal.access_request is None:
        raise HTTPException(
            status_code=403,
            detail="Approved court registration is required.",
        )

    dataframe = _read_full_stored_dataframe(selected)
    approved_court_name = principal.access_request.court_name.strip()
    report = _report(selected)
    total_rows = int(
        report.get("total_rows", report.get("row_count", len(dataframe.index)))
    )
    valid_rows = int(report.get("valid_rows", total_rows))
    invalid_rows = int(report.get("invalid_rows", max(0, total_rows - valid_rows)))
    columns = [str(column) for column in dataframe.columns]
    column_profile = [
        {
            "column": column,
            "non_empty": int(
                dataframe[column].map(lambda value: not pd.isna(value) and bool(str(value).strip())).sum()
            ),
            "empty": int(
                dataframe[column].map(lambda value: pd.isna(value) or not str(value).strip()).sum()
            ),
        }
        for column in columns
    ]

    dataframe = dataframe.copy()
    dataframe["_case_key"] = (
        dataframe["case_number"].fillna("").astype(str).str.strip().str.casefold()
        if "case_number" in dataframe.columns
        else pd.Series(dataframe.index.astype(str), index=dataframe.index)
    )
    dataframe = dataframe[dataframe["_case_key"] != ""].copy()
    dataset_case_count = int(dataframe["_case_key"].nunique())
    case_type_available = "case_type" in dataframe.columns
    court_available = "court_name" in dataframe.columns
    filing_date_available = "filing_date" in dataframe.columns
    status_available = "status" in dataframe.columns
    hearing_dates_available = "next_hearing_date" in dataframe.columns

    if case_type_available:
        dataframe["_case_type_value"] = (
            dataframe["case_type"].fillna("").astype(str).str.strip()
        )
    if court_available:
        dataframe["_court_value"] = (
            dataframe["court_name"].fillna("").astype(str).str.strip()
        )
    if status_available:
        dataframe["_status_group"] = dataframe.apply(
            lambda row: _uploaded_status(
                row.get("status"),
                missing_status="unverified",
                decision_date=row.get("decision_date"),
            ),
            axis=1,
        )
    if hearing_dates_available:
        dataframe["_hearing_date"] = pd.to_datetime(
            dataframe["next_hearing_date"],
            errors="coerce",
        )
    parsed_filing_dates = (
        pd.to_datetime(dataframe["filing_date"], errors="coerce")
        if filing_date_available
        else pd.Series(pd.NaT, index=dataframe.index, dtype="datetime64[ns]")
    )

    def grouped_values(series: pd.Series) -> list[tuple[str, int]]:
        values = series.fillna("").astype(str).str.strip()
        values = values[values != ""]
        normalized = values.str.casefold()
        labels = values.groupby(normalized, sort=False).first()
        counts = normalized.value_counts().sort_index()
        return [
            (str(labels[label]), int(count))
            for label, count in counts.items()
        ]

    options = {
        "case_types": (
            [label for label, _ in grouped_values(dataframe["_case_type_value"])]
            if case_type_available
            else []
        ),
        "statuses": (
            sorted(
                value
                for value in dataframe["_status_group"].dropna().unique().tolist()
                if value
            )
            if status_available
            else []
        ),
        "courts": (
            [label for label, _ in grouped_values(dataframe["_court_value"])]
            if court_available
            else []
        ),
        "case_type_available": case_type_available,
        "court_available": court_available,
        "filing_date_available": filing_date_available,
    }

    def apply_filters(frame: pd.DataFrame) -> pd.DataFrame:
        filtered_frame = frame
        if case_type and case_type_available:
            filtered_frame = filtered_frame[
                filtered_frame["_case_type_value"].str.casefold() == case_type.strip().casefold()
            ]
        if status and status_available:
            requested_status = _uploaded_status(status)
            filtered_frame = filtered_frame[
                filtered_frame["_status_group"] == requested_status
            ]
        if court_name:
            if not court_available:
                return filtered_frame.iloc[0:0]
            filtered_frame = filtered_frame[
                filtered_frame["_court_value"].str.casefold() == court_name.strip().casefold()
            ]
        if date_from is not None:
            filtered_frame = filtered_frame[
                parsed_filing_dates.loc[filtered_frame.index] >= pd.Timestamp(date_from)
            ]
        if date_to is not None:
            filtered_frame = filtered_frame[
                parsed_filing_dates.loc[filtered_frame.index]
                < pd.Timestamp(date_to) + pd.Timedelta(days=1)
            ]
        return filtered_frame

    dataset_filtered = apply_filters(dataframe)
    court_filtered = (
        dataframe[
            dataframe["_court_value"].str.casefold() == approved_court_name.casefold()
        ]
        if court_available
        else dataframe.iloc[0:0]
    )
    court_filtered = apply_filters(court_filtered)

    def aggregate(frame: pd.DataFrame) -> dict:
        case_count = int(frame["_case_key"].nunique())
        type_values = (
            grouped_values(frame["_case_type_value"])
            if case_type_available
            else []
        )
        type_items = [
            {
                "label": label,
                "count": count,
                "percentage": round(count * 100 / case_count, 1) if case_count else 0,
            }
            for label, count in type_values
        ]
        court_values = (
            grouped_values(frame["_court_value"])
            if court_available
            else []
        )
        court_items = [
            {
                "label": label,
                "count": count,
                "percentage": round(count * 100 / case_count, 1) if case_count else 0,
            }
            for label, count in court_values
        ]
        status_counts = frame["_status_group"].value_counts() if status_available else pd.Series(dtype=int)
        status_items = [
            {"label": name, "count": int(status_counts.get(name, 0))}
            for name in ("pending", "ongoing", "closed", "unverified")
        ] if status_available else []
        filing_dates = parsed_filing_dates.loc[frame.index].dropna()
        month_items = []
        if not filing_dates.empty:
            monthly_counts = filing_dates.dt.strftime("%Y-%m").value_counts().sort_index()
            month_items = [
                {"month": month, "count": int(count)}
                for month, count in monthly_counts.items()
            ]
        next_hearing_count = None
        if hearing_dates_available:
            hearings = frame["_hearing_date"]
            next_hearing_count = int(
                (hearings.notna() & (hearings >= pd.Timestamp(date.today()))).sum()
            )
        return {
            "total_cases": case_count,
            "by_type": type_items,
            "by_court": court_items,
            "by_status": status_items,
            "pending_cases": status_items[0]["count"] if status_items else None,
            "ongoing_cases": status_items[1]["count"] if status_items else None,
            "closed_cases": status_items[2]["count"] if status_items else None,
            "disposed_cases": status_items[2]["count"] if status_items else None,
            "unverified_cases": status_items[3]["count"] if status_items else None,
            "upcoming_hearings": next_hearing_count,
            "by_month": month_items,
            "filing_dates_available": filing_date_available and not filing_dates.empty,
            "status_available": status_available,
            "hearing_dates_available": hearing_dates_available,
        }

    dataset_analytics = aggregate(dataset_filtered)
    court_analytics = aggregate(court_filtered)
    legacy_categories = ["Civil", "Criminal", "Writ Petition", "Appeal"]
    court_type_counts = {
        item["label"].casefold(): item["count"]
        for item in court_analytics["by_type"]
    }
    legacy_other_count = sum(
        count
        for label, count in court_type_counts.items()
        if label not in {category.casefold() for category in legacy_categories}
    )
    legacy_type_summary = [
        {
            "label": category,
            "count": court_type_counts.get(category.casefold(), 0),
            "percentage": round(
                court_type_counts.get(category.casefold(), 0) * 100
                / court_analytics["total_cases"],
                1,
            )
            if court_analytics["total_cases"]
            else 0,
        }
        for category in legacy_categories
    ]
    legacy_type_summary.append(
        {
            "label": "Other",
            "count": legacy_other_count,
            "percentage": round(
                legacy_other_count * 100 / court_analytics["total_cases"],
                1,
            )
            if court_analytics["total_cases"]
            else 0,
        }
    )

    response.update(
        {
            "selected_dataset": {
                "id": selected.id,
                "filename": selected.filename,
                "created_at": selected.created_at,
                "approval_status": selected.approval_status,
                "validation_status": selected.validation_status,
                "validation_report": _report(selected),
            },
            "total_rows": total_rows,
            "valid_rows": valid_rows,
            "invalid_rows": invalid_rows,
            "dataset_cases": dataset_case_count,
            "column_profile": column_profile,
            "dataset_wide": dataset_analytics,
            "court_specific": court_analytics,
            "total_cases": court_analytics["total_cases"],
            "pending_cases": court_analytics["pending_cases"],
            "disposed_cases": court_analytics["disposed_cases"],
            "upcoming_hearings": court_analytics["upcoming_hearings"],
            "status_available": court_analytics["status_available"],
            "hearing_dates_available": court_analytics["hearing_dates_available"],
            "filters": options,
            "by_type": legacy_type_summary,
            "by_court": court_analytics["by_court"],
            "by_status": court_analytics["by_status"],
            "by_month": court_analytics["by_month"],
            "filing_dates_available": court_analytics["filing_dates_available"],
        }
    )
    return response


@router.post("/upload")
async def upload_dataset(
    file: UploadFile = File(...),
    dataset_type: str = Form("court_cases"),
    db: Session = Depends(get_db),
    principal: Principal = Depends(require_approved_staff),
):
    original_name = Path(file.filename or "").name
    content = await _read_upload(file)
    dataframe, validation_report, _ = _prepare_uploaded_data(
        content,
        original_name,
        dataset_type,
    )
    record = _save_dataset_upload(
        original_name=original_name,
        content=content,
        dataframe=dataframe,
        validation_report=validation_report,
        db=db,
        principal=principal,
    )
    return _dataset_summary(record)


@router.post("/ingestion/preview")
async def preview_ingestion(
    file: UploadFile = File(...),
    dataset_type: str = Form("court_cases"),
    field_mappings: str | None = Form(None),
    principal: Principal = Depends(require_approved_staff),
):
    del principal
    original_name = Path(file.filename or "").name
    content = await _read_upload(file)
    mappings = _parse_field_mappings(field_mappings) if field_mappings is not None else None
    dataframe, report, parsed = _prepare_uploaded_data(
        content,
        original_name,
        dataset_type,
        mappings,
    )
    return {
        "filename": original_name,
        "supported_formats": SUPPORTED_FORMATS,
        "dataset_type": dataset_type,
        "required_fields": DOMAIN_REQUIRED_FIELDS[dataset_type],
        "source_columns": list(parsed.dataframe.columns),
        "detected_format": parsed.detected_format,
        "field_mappings": report["field_mappings"],
        "mapping_candidates": report["mapping_candidates"],
        "report": {
            **report,
            "file_size_bytes": len(content),
            "preview_limit": INGESTION_PREVIEW_ROWS,
        },
        "preview_rows": json.loads(
            dataframe.head(INGESTION_PREVIEW_ROWS).to_json(
                orient="records",
                date_format="iso",
                default_handler=str,
            )
        ),
    }


@router.post("/ingestion/import")
async def import_ingested_dataset(
    file: UploadFile = File(...),
    dataset_type: str = Form("court_cases"),
    field_mappings: str = Form("{}"),
    db: Session = Depends(get_db),
    principal: Principal = Depends(require_approved_staff),
):
    original_name = Path(file.filename or "").name
    content = await _read_upload(file)
    mappings = _parse_field_mappings(field_mappings)
    dataframe, validation_report, _ = _prepare_uploaded_data(
        content,
        original_name,
        dataset_type,
        mappings,
    )
    record = _save_dataset_upload(
        original_name=original_name,
        content=content,
        dataframe=dataframe,
        validation_report=validation_report,
        db=db,
        principal=principal,
    )
    return _dataset_summary(record)


def _parse_field_mappings(field_mappings: str) -> dict[str, str]:
    try:
        mappings = json.loads(field_mappings)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=422, detail="Field mappings must be valid JSON.") from exc
    if not isinstance(mappings, dict) or not all(
        isinstance(target, str) and isinstance(source, str)
        for target, source in mappings.items()
    ):
        raise HTTPException(status_code=422, detail="Field mappings must map standardized names to source columns.")
    return mappings


@router.get("")
def list_datasets(
    db: Session = Depends(get_db),
    _admin: Principal = Depends(require_admin),
):
    records = (
        db.query(DatasetUpload)
        .order_by(DatasetUpload.created_at.desc())
        .all()
    )

    return [
        _dataset_summary(record) for record in records
    ]


@router.get("/mine")
def list_my_datasets(
    db: Session = Depends(get_db),
    principal: Principal = Depends(require_approved_staff),
):
    records = (
        db.query(DatasetUpload)
        .filter(DatasetUpload.uploaded_by_id == principal.user.id)
        .order_by(DatasetUpload.created_at.desc())
        .limit(100)
        .all()
    )
    return [_dataset_summary(record) for record in records]


@router.get("/case-accounts")
def list_uploaded_case_accounts(
    db: Session = Depends(get_db),
    _principal: Principal = Depends(require_approved_staff),
):
    accounts = (
        db.query(AuthUser)
        .filter(
            AuthUser.is_active.is_(True),
            AuthUser.role.in_(("public_user", "lawyer")),
        )
        .order_by(AuthUser.role, AuthUser.email)
        .all()
    )
    return {
        "public_users": [
            {"id": account.id, "name": account.full_name, "email": account.email}
            for account in accounts
            if account.role == "public_user"
        ],
        "lawyers": [
            {"id": account.id, "name": account.full_name, "email": account.email}
            for account in accounts
            if account.role == "lawyer"
        ],
    }


@router.get("/case-statuses")
def list_admin_uploaded_case_statuses(
    db: Session = Depends(get_db),
    _admin: Principal = Depends(require_admin),
):
    rows = (
        db.query(UploadedCaseStatus, DatasetUpload)
        .join(DatasetUpload, DatasetUpload.id == UploadedCaseStatus.dataset_id)
        .filter(
            DatasetUpload.approval_status == "approved",
            DatasetUpload.validation_status == "valid",
        )
        .order_by(UploadedCaseStatus.updated_at.desc())
        .limit(500)
        .all()
    )
    result = []
    for uploaded_case, dataset in rows:
        public_user = (
            db.get(AuthUser, uploaded_case.public_user_id)
            if uploaded_case.public_user_id is not None
            else None
        )
        lawyer = (
            db.get(AuthUser, uploaded_case.lawyer_user_id)
            if uploaded_case.lawyer_user_id is not None
            else None
        )
        result.append({
            "case_number": uploaded_case.case_number,
            "title": uploaded_case.title,
            "case_type": uploaded_case.case_type,
            "court_name": uploaded_case.court_name,
            "status": uploaded_case.status,
            "status_source": uploaded_case.status_source,
            "status_remarks": uploaded_case.status_remarks,
            "decision_date": (
                uploaded_case.decision_date.isoformat()
                if uploaded_case.decision_date
                else None
            ),
            "dataset_filename": dataset.filename,
            "public_user_email": public_user.email if public_user else None,
            "lawyer_email": lawyer.email if lawyer else None,
            "updated_at": uploaded_case.updated_at.isoformat(),
        })
    return {"cases": result}


@router.get("/{dataset_id}/cases")
def list_my_uploaded_dataset_cases(
    dataset_id: int,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    principal: Principal = Depends(require_approved_staff),
):
    dataset = _uploaded_dataset_for_staff(db, dataset_id, principal)
    dataframe = _read_full_stored_dataframe(dataset)
    if "case_number" not in dataframe.columns:
        raise HTTPException(status_code=422, detail="Dataset is missing case_number.")
    default_court = principal.access_request.court_name.strip()
    if _ensure_uploaded_case_status_rows(
        db,
        dataset,
        actor_id=principal.user.id,
        default_court=default_court,
        dataframe=dataframe,
    ):
        db.commit()
    overlays = {
        item.case_key: item
        for item in db.query(UploadedCaseStatus)
        .filter(UploadedCaseStatus.dataset_id == dataset.id)
        .all()
    }
    cases = []
    for row_index, (_, row) in enumerate(dataframe.iterrows()):
        case_number = _analytics_value(row.get("case_number"))
        if not case_number:
            continue
        overlay = (
            overlays.get(str(row_index))
            or overlays.get(f"{row_index}:{case_number.casefold()}")
        )
        row_court = _analytics_value(row.get("court_name"), default_court)
        if row_court.casefold() != default_court.casefold():
            continue
        source_status = _uploaded_status(
            row.get("status"),
            missing_status=(
                "pending" if _case_dataset_type(dataset) == "court_cases" else "unverified"
            ),
            decision_date=row.get("decision_date"),
        )
        decision_date = (
            overlay.decision_date if overlay is not None else row.get("decision_date")
        )
        parsed_decision_date = pd.to_datetime(decision_date, errors="coerce")
        cases.append({
            "row_index": row_index,
            "case_number": case_number,
            "title": (
                overlay.title if overlay is not None
                else _analytics_value(row.get("title"), case_number)
            ),
            "case_type": (
                overlay.case_type if overlay is not None
                else _analytics_value(row.get("case_type"), "Unknown")
            ),
            "court_name": (
                overlay.court_name if overlay is not None
                else row_court
            ),
            "filing_date": (
                overlay.filing_date.isoformat()
                if overlay is not None and overlay.filing_date
                else _analytics_value(row.get("filing_date"))
            ),
            "status": (
                _uploaded_status(
                    overlay.status,
                    decision_date=overlay.decision_date or row.get("decision_date"),
                )
                if overlay is not None
                else source_status
            ),
            "status_source": (
                overlay.status_source
                if overlay is not None
                else _uploaded_status_source(
                    row.get("status_source"),
                    source_status=row.get("status"),
                    dataset_type=_case_dataset_type(dataset),
                    decision_date=row.get("decision_date"),
                )
            ),
            "decision_date": (
                parsed_decision_date.date().isoformat()
                if not pd.isna(parsed_decision_date)
                else None
            ),
            "public_user_id": overlay.public_user_id if overlay is not None else None,
            "lawyer_user_id": overlay.lawyer_user_id if overlay is not None else None,
            "status_remarks": (
                overlay.status_remarks if overlay is not None else None
            ),
        })
    return {
        "cases": cases[offset:offset + limit],
        "total": len(cases),
        "offset": offset,
        "limit": limit,
        "filename": dataset.filename,
    }


@router.patch("/{dataset_id}/case-status")
def update_my_uploaded_case_status(
    dataset_id: int,
    update: UploadedCaseStatusUpdate,
    db: Session = Depends(get_db),
    principal: Principal = Depends(require_approved_staff),
):
    dataset = _uploaded_dataset_for_staff(db, dataset_id, principal)
    dataframe = _read_full_stored_dataframe(dataset)
    if (
        update.row_index < 0
        or update.row_index >= len(dataframe)
        or "case_number" not in dataframe.columns
    ):
        raise HTTPException(status_code=404, detail="Uploaded case not found.")
    row = dataframe.iloc[update.row_index]
    case_number = _analytics_value(row.get("case_number"))
    if case_number.casefold() != update.case_number.strip().casefold():
        raise HTTPException(status_code=404, detail="Uploaded case not found.")
    approved_court = principal.access_request.court_name.strip()
    case_court = _analytics_value(row.get("court_name"), approved_court)
    if case_court.casefold() != approved_court.casefold():
        raise HTTPException(status_code=404, detail="Uploaded case not found.")

    public_user = (
        db.get(AuthUser, update.public_user_id)
        if update.public_user_id is not None
        else None
    )
    lawyer = (
        db.get(AuthUser, update.lawyer_user_id)
        if update.lawyer_user_id is not None
        else None
    )
    if public_user is not None and (
        public_user.role != "public_user" or not public_user.is_active
    ):
        raise HTTPException(status_code=422, detail="Select an active Public User account.")
    if lawyer is not None and (lawyer.role != "lawyer" or not lawyer.is_active):
        raise HTTPException(status_code=422, detail="Select an active Lawyer account.")

    case_key = str(update.row_index)
    legacy_case_key = f"{update.row_index}:{case_number.casefold()}"
    uploaded_case = (
        db.query(UploadedCaseStatus)
        .filter(
            UploadedCaseStatus.dataset_id == dataset.id,
            UploadedCaseStatus.case_key.in_((case_key, legacy_case_key)),
        )
        .with_for_update()
        .first()
    )
    source_status = _uploaded_status(
        row.get("status"),
        missing_status=(
            "pending" if _case_dataset_type(dataset) == "court_cases" else "unverified"
        ),
        decision_date=row.get("decision_date"),
    )
    previous_status = (
        _uploaded_status(
            uploaded_case.status,
            decision_date=uploaded_case.decision_date or row.get("decision_date"),
        )
        if uploaded_case is not None
        else source_status
    )
    if previous_status == "closed" and update.status != "closed":
        raise HTTPException(
            status_code=409,
            detail="A closed uploaded case cannot be reopened from this workflow.",
        )
    allowed_transitions = {
        "pending": {"pending", "ongoing", "closed"},
        "ongoing": {"ongoing", "closed"},
        "closed": {"closed"},
        "unverified": {"pending", "ongoing", "closed"},
    }
    if update.status not in allowed_transitions[previous_status]:
        raise HTTPException(
            status_code=409,
            detail=f"Cannot change an uploaded case from {previous_status} to {update.status}.",
        )
    remarks = update.status_remarks.strip() if update.status_remarks else ""
    if previous_status == "unverified" and update.status != "closed" and not remarks:
        raise HTTPException(
            status_code=422,
            detail="A reason is required to verify an unclassified case status.",
        )
    source_decision = _analytics_date(row.get("decision_date"))
    existing_decision = uploaded_case.decision_date if uploaded_case is not None else None
    disposal_date = update.decision_date or existing_decision or source_decision
    if update.status == "closed" and previous_status != "closed":
        if disposal_date is None:
            raise HTTPException(
                status_code=422,
                detail="An official disposal date is required before closing this case.",
            )
        if not remarks and not (uploaded_case and uploaded_case.status_remarks):
            raise HTTPException(
                status_code=422,
                detail="Judgement or disposal remarks are required before closing this case.",
            )
        filing_date = _analytics_date(row.get("filing_date"))
        if filing_date is not None and disposal_date < filing_date:
            raise HTTPException(
                status_code=422,
                detail="The disposal date cannot be earlier than the filing date.",
            )
        if disposal_date > date.today():
            raise HTTPException(
                status_code=422,
                detail="The disposal date cannot be in the future.",
            )
    if uploaded_case is None:
        uploaded_case = UploadedCaseStatus(
            dataset_id=dataset.id,
            case_number=case_number[:100],
            case_key=case_key,
            title=_analytics_value(row.get("title"), case_number)[:250],
            case_type=_analytics_value(row.get("case_type"), "Unknown")[:100],
            court_name=case_court[:200],
            filing_date=(
                pd.to_datetime(row.get("filing_date"), errors="coerce").date()
                if not pd.isna(pd.to_datetime(row.get("filing_date"), errors="coerce"))
                else None
            ),
            status_source=_uploaded_status_source(
                row.get("status_source"),
                source_status=row.get("status"),
                dataset_type=_case_dataset_type(dataset),
                decision_date=row.get("decision_date"),
            ),
            updated_by_id=principal.user.id,
        )
        db.add(uploaded_case)
    else:
        uploaded_case.case_key = case_key

    status_changed = previous_status != update.status
    uploaded_case.public_user_id = update.public_user_id
    uploaded_case.lawyer_user_id = update.lawyer_user_id
    uploaded_case.status = update.status
    uploaded_case.decision_date = disposal_date if update.status == "closed" else None
    if status_changed:
        uploaded_case.status_source = "manual_verification"
    if remarks:
        uploaded_case.status_remarks = remarks
    uploaded_case.updated_by_id = principal.user.id
    record_audit(
        db,
        actor_id=principal.user.id,
        action="uploaded_case_status_changed" if status_changed else "uploaded_case_linked",
        record_type="uploaded_case",
        record_id=f"{dataset.id}:{case_key}",
        details={
            "dataset_id": dataset.id,
            "filename": dataset.filename,
            "case_number": case_number,
            "previous_status": previous_status,
            "new_status": update.status,
            "status_source": uploaded_case.status_source,
            "update_source": "uploaded_dataset",
            "status_remarks": uploaded_case.status_remarks,
            "public_user_id": update.public_user_id,
            "lawyer_user_id": update.lawyer_user_id,
            "decision_date": (
                uploaded_case.decision_date.isoformat()
                if uploaded_case.decision_date
                else None
            ),
        },
    )
    db.commit()
    db.refresh(uploaded_case)
    return {
        "row_index": update.row_index,
        "case_number": uploaded_case.case_number,
        "title": uploaded_case.title,
        "case_type": uploaded_case.case_type,
        "court_name": uploaded_case.court_name,
        "filing_date": (
            uploaded_case.filing_date.isoformat()
            if uploaded_case.filing_date
            else None
        ),
        "status": uploaded_case.status,
        "status_source": uploaded_case.status_source,
        "status_remarks": uploaded_case.status_remarks,
        "decision_date": (
            uploaded_case.decision_date.isoformat()
            if uploaded_case.decision_date
            else None
        ),
        "public_user_id": uploaded_case.public_user_id,
        "lawyer_user_id": uploaded_case.lawyer_user_id,
    }


@router.delete("/{dataset_id}", status_code=204)
def delete_my_dataset(
    dataset_id: int,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    record = (
        db.query(DatasetUpload)
        .filter(DatasetUpload.id == dataset_id)
        .with_for_update()
        .first()
    )
    if record is None:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    if principal.user.role not in {"admin", "court_staff"}:
        raise HTTPException(status_code=403, detail="Dataset deletion is not permitted.")
    if principal.user.role != "admin" and record.uploaded_by_id != principal.user.id:
        raise HTTPException(
            status_code=403,
            detail="You may delete only datasets that you uploaded.",
        )

    report = _report(record)
    paths = [record.stored_filename]
    canonical_filename = report.get("canonical_filename")
    if canonical_filename and canonical_filename != record.stored_filename:
        paths.append(canonical_filename)
    stored_paths = []
    for filename in paths:
        try:
            stored_paths.append(_stored_dataset_path(filename))
        except HTTPException as exc:
            if exc.status_code != 404:
                raise

    record_audit(
        db,
        actor_id=principal.user.id,
        action="dataset_deleted",
        record_type="dataset",
        record_id=record.id,
        details={
            "filename": record.filename,
            "source_type": record.source_type,
            "approval_status": record.approval_status,
        },
    )
    db.delete(record)
    db.commit()

    for stored_path in stored_paths:
        try:
            stored_path.unlink(missing_ok=True)
        except OSError as exc:
            raise HTTPException(
                status_code=500,
                detail="Dataset metadata was deleted, but a stored file could not be removed.",
            ) from exc


@router.get("/{dataset_id}/report")
def download_ingestion_report(
    dataset_id: int,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    record = db.get(DatasetUpload, dataset_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    if principal.user.role != "admin" and record.uploaded_by_id != principal.user.id:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    report = _report(record)
    export = build_ingestion_report(
        filename=record.filename,
        file_size_bytes=int(report.get("file_size_bytes", 0)),
        report=report,
        created_at=record.created_at,
    )
    export.update({
        "dataset_id": record.id,
        "uploaded_by": record.uploaded_by,
        "uploaded_by_id": record.uploaded_by_id,
        "uploaded_at": record.uploaded_at.isoformat() if record.uploaded_at else None,
        "source_type": record.source_type,
        "processing_status": record.processing_status,
        "approval_status": record.approval_status,
        "archived_at": report.get("archived_at"),
        "reviewed_at": record.reviewed_at.isoformat() + "Z" if record.reviewed_at else None,
    })
    return Response(
        content=json.dumps(export, ensure_ascii=False, indent=2),
        media_type="application/json",
        headers={
            "Content-Disposition": f'attachment; filename="dataset-{record.id}-ingestion-report.json"'
        },
    )


@router.patch("/{dataset_id}/archive")
def archive_dataset(
    dataset_id: int,
    db: Session = Depends(get_db),
    principal: Principal = Depends(require_admin),
):
    record = (
        db.query(DatasetUpload)
        .filter(DatasetUpload.id == dataset_id)
        .with_for_update()
        .first()
    )
    if record is None:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    if record.approval_status == "pending":
        raise HTTPException(
            status_code=409,
            detail="Resolve the pending approval before archiving this dataset.",
        )
    report = _report(record)
    if report.get("archived_at"):
        raise HTTPException(status_code=409, detail="This dataset is already archived.")

    archived_at = datetime.now(timezone.utc)
    report["archived_at"] = archived_at.isoformat().replace("+00:00", "Z")
    report["archived_by"] = principal.user.email
    record.validation_report = json.dumps(report, separators=(",", ":"))
    record.processing_status = "archived"
    record_audit(
        db,
        actor_id=principal.user.id,
        action="dataset_archived",
        record_type="dataset",
        record_id=record.id,
        details={"validation_status": record.validation_status},
    )
    db.commit()
    db.refresh(record)
    return _dataset_summary(record)


@router.get("/{dataset_id}/preview")
def preview_dataset(
    dataset_id: int,
    db: Session = Depends(get_db),
    _admin: Principal = Depends(require_admin),
):
    record = db.get(DatasetUpload, dataset_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    dataframe = _read_stored_dataframe(record)
    columns = _report(record).get("columns")
    if isinstance(columns, list):
        preview_columns = columns[: len(dataframe.columns)]
        dataframe = dataframe.iloc[:, : len(preview_columns)].copy()
        dataframe.columns = preview_columns
    return {
        **_dataset_summary(record),
        "preview_limit": MAX_PREVIEW_ROWS,
        "preview_rows": json.loads(
            dataframe.to_json(
                orient="records",
                date_format="iso",
                default_handler=str,
            )
        ),
    }


@router.patch("/{dataset_id}/review")
def review_dataset(
    dataset_id: int,
    status: str = Form(...),
    review_notes: str = Form(""),
    db: Session = Depends(get_db),
    _admin: Principal = Depends(require_admin),
):
    if status not in {"approved", "rejected"}:
        raise HTTPException(
            status_code=400,
            detail="Status must be approved or rejected.",
        )

    record = (
        db.query(DatasetUpload)
        .filter(DatasetUpload.id == dataset_id)
        .with_for_update()
        .first()
    )

    if record is None:
        raise HTTPException(status_code=404, detail="Dataset not found.")

    if record.approval_status != "pending":
        raise HTTPException(
            status_code=409,
            detail="This dataset has already been reviewed.",
        )

    report = _report(record)
    if report.get("archived_at"):
        raise HTTPException(status_code=409, detail="Archived datasets cannot be reviewed.")
    if status == "approved" and (
        record.validation_status != "valid"
        or report.get("invalid_rows", 0) != 0
    ):
        raise HTTPException(
            status_code=400,
            detail="Invalid datasets cannot be approved.",
        )

    record.approval_status = status
    record.processing_status = status
    record.review_notes = review_notes.strip() or None
    record.reviewed_at = datetime.utcnow()

    record_audit(
        db,
        actor_id=_admin.user.id,
        action=f"dataset_{status}",
        record_type="dataset",
        record_id=record.id,
        details={"validation_status": record.validation_status},
    )
    db.commit()
    db.refresh(record)

    return {
        "id": record.id,
        "filename": record.filename,
        "validation_status": record.validation_status,
        "approval_status": record.approval_status,
        "review_notes": record.review_notes,
    }
