
import csv
import json
import uuid
from datetime import date, datetime, timezone
from pathlib import Path
from zipfile import BadZipFile

import pandas as pd
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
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
from app.services.data_ingestion import (
    DOMAIN_REQUIRED_FIELDS,
    SUPPORTED_FORMATS,
    SUPPORTED_DOMAINS,
    build_ingestion_report,
    prepare_ingestion,
)
from app.services.audit import record_audit
from app.services.notifications import send_admin_email

router = APIRouter(prefix="/admin/datasets", tags=["Dataset Management"])

UPLOAD_DIR = Path(__file__).resolve().parents[3] / "uploads" / "datasets"
MAX_FILE_SIZE = 20 * 1024 * 1024

MAX_PREVIEW_ROWS = 25
INGESTION_PREVIEW_ROWS = 10


def _report(record: DatasetUpload) -> dict:
    try:
        report = json.loads(record.validation_report or "{}")
    except json.JSONDecodeError:
        report = {}
    if not isinstance(report, dict):
        report = {}
    return report


def _dataset_summary(record: DatasetUpload) -> dict:
    report = _report(record)
    return {
        "id": record.id,
        "filename": record.filename,
        "uploaded_by": record.uploaded_by,
        "validation_status": record.validation_status,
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


def _stored_dataset_path(filename: str) -> Path:
    if not filename or Path(filename).name != filename:
        raise HTTPException(status_code=404, detail="Stored dataset is unavailable.")
    stored_path = (UPLOAD_DIR / filename).resolve()
    if stored_path.parent != UPLOAD_DIR.resolve() or not stored_path.is_file():
        raise HTTPException(status_code=404, detail="Stored dataset is unavailable.")
    return stored_path


def _serialized_standardized_data(dataframe: pd.DataFrame) -> bytes:
    return dataframe.to_csv(index=False, lineterminator="\n").encode("utf-8")


async def _read_upload(file: UploadFile) -> bytes:
    content = await file.read(MAX_FILE_SIZE + 1)
    if not content:
        raise HTTPException(status_code=400, detail="The file is empty.")
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(status_code=413, detail="Maximum upload size is 20 MB.")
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
            validation_status=validation_report["validation_status"],
            approval_status="pending",
            validation_report=json.dumps(validation_report, separators=(",", ":")),
        )
        db.add(record)
        db.flush()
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
    case_type: str | None = None,
    status: str | None = None,
    court_name: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    db: Session = Depends(get_db),
    principal: Principal = Depends(require_approved_staff),
):
    available_records = (
        db.query(DatasetUpload)
        .filter(
            DatasetUpload.uploaded_by == principal.user.email,
            DatasetUpload.approval_status == "approved",
            DatasetUpload.validation_status == "valid",
        )
        .order_by(DatasetUpload.created_at.desc(), DatasetUpload.id.desc())
        .limit(100)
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
        dataframe["_status_group"] = (
            dataframe["status"].fillna("").astype(str).str.strip().str.casefold()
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
            filtered_frame = filtered_frame[
                filtered_frame["_status_group"] == status.strip().casefold()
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
        status_items = (
            [
                {"label": "Pending", "count": int(status_counts.get("pending", 0))},
                {"label": "Disposed", "count": int(status_counts.get("disposed", 0))},
            ]
            if status_available
            else []
        )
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
            "disposed_cases": status_items[1]["count"] if status_items else None,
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
        .filter(DatasetUpload.uploaded_by == principal.user.email)
        .order_by(DatasetUpload.created_at.desc())
        .limit(100)
        .all()
    )
    return [_dataset_summary(record) for record in records]


@router.get("/{dataset_id}/report")
def download_ingestion_report(
    dataset_id: int,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    record = db.get(DatasetUpload, dataset_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    if principal.user.role != "admin" and record.uploaded_by != principal.user.email:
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
