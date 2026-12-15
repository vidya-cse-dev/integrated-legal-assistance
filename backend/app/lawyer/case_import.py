from __future__ import annotations

import csv
import io
import json
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
from zipfile import BadZipFile

import pandas as pd
from fastapi import HTTPException, UploadFile
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.dataset_upload import DatasetUpload
from app.models.uploaded_case_status import UploadedCaseStatus
from app.services.audit import record_audit
from app.services.data_ingestion import prepare_ingestion

UPLOAD_DIR = Path(__file__).resolve().parents[3] / "uploads" / "datasets"
MAX_CASE_UPLOAD_BYTES = 50 * 1024 * 1024
PREVIEW_LIMIT = 10
SUPPORTED_EXTENSIONS = {".csv": "CSV", ".xls": "XLS", ".xlsx": "XLSX"}


async def read_case_upload(file: UploadFile) -> tuple[str, bytes]:
    filename = Path(file.filename or "").name
    extension = Path(filename).suffix.casefold()
    if extension not in SUPPORTED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="Upload a CSV, XLS, or XLSX case file.",
        )
    if len(filename) > 255:
        raise HTTPException(
            status_code=400,
            detail="The case filename must be 255 characters or fewer.",
        )
    content = await file.read(MAX_CASE_UPLOAD_BYTES + 1)
    if not content:
        raise HTTPException(status_code=400, detail="The case file is empty.")
    if len(content) > MAX_CASE_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail="Maximum case file size is 50 MB.",
        )
    return filename, content


def parse_field_mappings(value: str | None) -> dict[str, str] | None:
    if value is None or not value.strip():
        return None
    try:
        mappings = json.loads(value)
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=422,
            detail="Field mappings must be valid JSON.",
        ) from exc
    if not isinstance(mappings, dict) or not all(
        isinstance(target, str) and isinstance(source, str)
        for target, source in mappings.items()
    ):
        raise HTTPException(
            status_code=422,
            detail="Field mappings must map standardized names to source columns.",
        )
    return mappings


def prepare_case_upload(
    content: bytes,
    filename: str,
    field_mappings: dict[str, str] | None = None,
) -> tuple[pd.DataFrame, dict, list[str], dict[str, list[str]]]:
    try:
        dataframe, report, parsed = prepare_ingestion(
            content,
            filename,
            "court_cases",
            field_mappings,
        )
    except ImportError as exc:
        raise HTTPException(
            status_code=503,
            detail="A parser dependency for this file format is unavailable.",
        ) from exc
    except (
        BadZipFile,
        OSError,
        UnicodeDecodeError,
        ValueError,
        csv.Error,
        pd.errors.ParserError,
    ) as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc) if isinstance(exc, ValueError) else "The case file could not be safely parsed.",
        ) from exc

    expected_format = SUPPORTED_EXTENSIONS.get(Path(filename).suffix.casefold())
    if parsed.detected_format != expected_format:
        raise HTTPException(
            status_code=400,
            detail=f"The file extension does not match its {parsed.detected_format} content.",
        )
    length_limits = {
        "case_number": 100,
        "title": 250,
        "case_type": 100,
        "court_name": 200,
    }
    oversized_values = []
    for row_index, (_, row) in enumerate(dataframe.iterrows()):
        row_errors = []
        for field, limit in length_limits.items():
            value = row.get(field)
            if value is not None and not pd.isna(value) and len(str(value).strip()) > limit:
                row_errors.append(f"{field} must be {limit} characters or fewer.")
        if row_errors:
            oversized_values.append((row_index + 2, row_errors))
    if oversized_values:
        invalid_row_numbers = set(report.get("invalid_row_numbers", []))
        invalid_row_numbers.update(row_number for row_number, _ in oversized_values)
        report["invalid_row_numbers"] = sorted(invalid_row_numbers)
        report["invalid_rows"] = len(invalid_row_numbers)
        report["valid_rows"] = max(0, report["total_rows"] - report["invalid_rows"])
        report["invalid_records"] = report["invalid_rows"]
        report["valid_records"] = report["valid_rows"]
        report["rejected_records"] = report["invalid_rows"]
        report["validation_status"] = "invalid"
        report["errors"] = [
            *report["errors"],
            f"{len(oversized_values)} rows exceed supported case field lengths.",
        ]
        existing_errors = {
            item["row"]: item
            for item in report.get("row_errors", [])
        }
        for row_number, messages in oversized_values:
            if row_number not in existing_errors:
                existing_errors[row_number] = {"row": row_number, "errors": []}
            existing_errors[row_number]["errors"].extend(messages)
        report["row_errors"] = [
            existing_errors[row_number]
            for row_number in sorted(existing_errors)[:25]
        ]
    return (
        dataframe,
        report,
        list(parsed.dataframe.columns),
        report["mapping_candidates"],
    )


def preview_rows(dataframe: pd.DataFrame) -> list[dict]:
    return json.loads(
        dataframe.head(PREVIEW_LIMIT).to_json(
            orient="records",
            date_format="iso",
            default_handler=str,
        )
    )


def manual_case_csv(data: dict) -> bytes:
    output = io.StringIO(newline="")
    writer = csv.DictWriter(
        output,
        fieldnames=[
            "case_number",
            "title",
            "case_type",
            "court_name",
            "filing_date",
            "decision_date",
            "status",
        ],
        lineterminator="\n",
    )
    writer.writeheader()
    writer.writerow(data)
    return output.getvalue().encode("utf-8")


def save_lawyer_case_dataset(
    *,
    original_name: str,
    content: bytes,
    dataframe: pd.DataFrame,
    report: dict,
    db: Session,
    identity: dict,
) -> DatasetUpload:
    if report["validation_status"] != "valid" or report["invalid_rows"] != 0:
        raise HTTPException(
            status_code=422,
            detail={
                "message": "Correct the invalid case rows before importing.",
                "report": report,
            },
        )

    existing_numbers = {
        case_number.strip().casefold()
        for (case_number,) in (
            db.query(UploadedCaseStatus.case_number)
            .join(DatasetUpload, DatasetUpload.id == UploadedCaseStatus.dataset_id)
            .filter(UploadedCaseStatus.lawyer_user_id == identity["user_id"])
            .filter(
                DatasetUpload.approval_status.in_(["pending", "approved"]),
                DatasetUpload.processing_status != "archived",
            )
            .all()
        )
    }
    duplicates = sorted({
        str(value).strip()
        for value in dataframe["case_number"].tolist()
        if str(value).strip().casefold() in existing_numbers
    })
    if duplicates:
        raise HTTPException(
            status_code=409,
            detail={
                "message": "Some case numbers are already in your case list.",
                "case_numbers": duplicates[:20],
            },
        )

    extension = Path(original_name).suffix.casefold()
    stored_path: Path | None = None
    canonical_path: Path | None = None
    try:
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        upload_id = uuid4().hex
        stored_filename = f"{upload_id}{extension}"
        canonical_filename = f"{upload_id}.canonical.csv"
        stored_path = UPLOAD_DIR / stored_filename
        canonical_path = UPLOAD_DIR / canonical_filename
        stored_path.write_bytes(content)
        canonical_path.write_bytes(
            dataframe.to_csv(index=False, lineterminator="\n").encode("utf-8")
        )

        report = {
            **report,
            "canonical_filename": canonical_filename,
            "file_size_bytes": len(content),
            "origin": "lawyer_case_upload",
            "self_reported": True,
            "review_note": (
                "Lawyer-submitted cases appear in the lawyer's private analytics "
                "immediately and enter shared lawyer-caseload analytics only after admin approval."
            ),
            "processing_status": "awaiting_approval",
        }
        record = DatasetUpload(
            filename=original_name,
            stored_filename=stored_filename,
            uploaded_by=identity["email"],
            uploaded_by_id=identity["user_id"],
            uploaded_at=datetime.now(timezone.utc).replace(tzinfo=None),
            source_type="court_cases",
            processing_status="awaiting_approval",
            validation_status="valid",
            approval_status="pending",
            validation_report=json.dumps(report, separators=(",", ":")),
        )
        db.add(record)
        db.flush()

        uploaded_cases = []
        for index, (_, row) in enumerate(dataframe.iterrows()):
            case_number = str(row["case_number"]).strip()
            status = str(row.get("status") or "unverified").strip().casefold()
            decision_date = pd.to_datetime(
                row.get("decision_date"),
                errors="coerce",
            )
            workflow_stage = {
                "closed": "closed",
                "ongoing": "accepted",
                "in_progress": "accepted",
                "unverified": "in_review",
            }.get(status, "pending")
            uploaded_cases.append(
                UploadedCaseStatus(
                    dataset_id=record.id,
                    case_number=case_number[:100],
                    case_key=str(index),
                    title=str(row["title"]).strip()[:250],
                    case_type=str(row["case_type"]).strip()[:100],
                    court_name=str(row["court_name"]).strip()[:200],
                    filing_date=pd.to_datetime(
                        row["filing_date"],
                        errors="raise",
                    ).date(),
                    status=status[:20],
                    workflow_stage=workflow_stage,
                    status_source=str(
                        row.get("status_source") or "unverified"
                    )[:32],
                    decision_date=(
                        decision_date.date()
                        if not pd.isna(decision_date) and status == "closed"
                        else None
                    ),
                    lawyer_user_id=identity["user_id"],
                    updated_by_id=identity["user_id"],
                )
            )
        db.add_all(uploaded_cases)
        record_audit(
            db,
            actor_id=identity["user_id"],
            action="lawyer_cases_uploaded",
            record_type="dataset",
            record_id=record.id,
            details={
                "case_count": len(uploaded_cases),
                "detected_format": report["detected_format"],
                "approval_status": record.approval_status,
            },
        )
        db.commit()
        db.refresh(record)
        return record
    except OSError as exc:
        db.rollback()
        for path in (stored_path, canonical_path):
            if path is not None and path.exists():
                path.unlink()
        raise HTTPException(
            status_code=500,
            detail="The case dataset could not be stored.",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        for path in (stored_path, canonical_path):
            if path is not None and path.exists():
                path.unlink()
        raise HTTPException(
            status_code=500,
            detail="The case dataset metadata could not be saved.",
        ) from exc


def is_lawyer_case_dataset(record: DatasetUpload, user_id: int) -> bool:
    if record.uploaded_by_id != user_id or record.source_type != "court_cases":
        return False
    try:
        report = json.loads(record.validation_report or "{}")
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=500,
            detail="The case dataset ownership could not be verified.",
        ) from exc
    return (
        isinstance(report, dict)
        and report.get("origin") == "lawyer_case_upload"
    )


def delete_lawyer_case(
    *,
    case_id: int,
    db: Session,
    identity: dict,
) -> dict:
    uploaded_case = (
        db.query(UploadedCaseStatus)
        .filter(
            UploadedCaseStatus.id == case_id,
            UploadedCaseStatus.lawyer_user_id == identity["user_id"],
        )
        .with_for_update()
        .first()
    )
    if uploaded_case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    dataset = db.get(DatasetUpload, uploaded_case.dataset_id)
    if dataset is None or not is_lawyer_case_dataset(dataset, identity["user_id"]):
        raise HTTPException(status_code=404, detail="Case not found.")

    case_count = (
        db.query(UploadedCaseStatus)
        .filter(UploadedCaseStatus.dataset_id == dataset.id)
        .count()
    )
    if case_count <= 1:
        delete_lawyer_case_dataset(
            dataset_id=dataset.id,
            db=db,
            identity=identity,
        )
        return {"dataset_deleted": True}

    try:
        report = json.loads(dataset.validation_report or "{}")
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=500,
            detail="The case dataset review information could not be updated.",
        ) from exc
    if not isinstance(report, dict):
        raise HTTPException(
            status_code=500,
            detail="The case dataset review information could not be updated.",
        )

    excluded_case_keys = {
        str(key) for key in report.get("excluded_case_keys", [])
    }
    excluded_case_keys.add(uploaded_case.case_key)
    report["excluded_case_keys"] = sorted(excluded_case_keys)
    dataset.validation_report = json.dumps(report, separators=(",", ":"))
    record_audit(
        db,
        actor_id=identity["user_id"],
        action="lawyer_case_deleted",
        record_type="uploaded_case",
        record_id=uploaded_case.id,
        details={
            "dataset_id": dataset.id,
            "case_number": uploaded_case.case_number,
            "case_key": uploaded_case.case_key,
        },
    )
    db.delete(uploaded_case)
    db.commit()
    return {"dataset_deleted": False}


def delete_lawyer_case_dataset(
    *,
    dataset_id: int,
    db: Session,
    identity: dict,
) -> None:
    record = (
        db.query(DatasetUpload)
        .filter(DatasetUpload.id == dataset_id)
        .with_for_update()
        .first()
    )
    if record is None or not is_lawyer_case_dataset(record, identity["user_id"]):
        raise HTTPException(status_code=404, detail="Case dataset not found.")

    try:
        report = json.loads(record.validation_report or "{}")
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=500,
            detail="The case dataset file references could not be read.",
        ) from exc
    if not isinstance(report, dict):
        raise HTTPException(
            status_code=500,
            detail="The case dataset file references could not be read.",
        )

    filenames = [record.stored_filename]
    canonical_filename = report.get("canonical_filename")
    if canonical_filename and canonical_filename != record.stored_filename:
        filenames.append(canonical_filename)
    paths = []
    for filename in filenames:
        if not isinstance(filename, str) or not filename or Path(filename).name != filename:
            raise HTTPException(
                status_code=500,
                detail="The case dataset contains an invalid stored file reference.",
            )
        paths.append(UPLOAD_DIR / filename)

    case_count = (
        db.query(UploadedCaseStatus)
        .filter(UploadedCaseStatus.dataset_id == record.id)
        .count()
    )
    record_audit(
        db,
        actor_id=identity["user_id"],
        action="lawyer_case_dataset_deleted",
        record_type="dataset",
        record_id=record.id,
        details={
            "filename": record.filename,
            "case_count": case_count,
            "approval_status": record.approval_status,
        },
    )
    db.query(UploadedCaseStatus).filter(
        UploadedCaseStatus.dataset_id == record.id
    ).delete(synchronize_session=False)
    db.delete(record)
    db.commit()

    try:
        for path in paths:
            if path.exists():
                path.unlink()
    except OSError as exc:
        raise HTTPException(
            status_code=500,
            detail="The dataset was removed, but a stored file could not be deleted.",
        ) from exc
