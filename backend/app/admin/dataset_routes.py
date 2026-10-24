
import json
import uuid
from datetime import datetime
from pathlib import Path

import pandas as pd
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.dataset_upload import DatasetUpload

router = APIRouter(prefix="/admin/datasets", tags=["Dataset Management"])

UPLOAD_DIR = Path(__file__).resolve().parents[3] / "uploads" / "datasets"
MAX_FILE_SIZE = 20 * 1024 * 1024

REQUIRED_COLUMNS = {
    "case_number",
    "title",
    "case_type",
    "court_name",
    "filing_date",
}


@router.post("/upload")
async def upload_dataset(
    file: UploadFile = File(...),
    uploaded_by: str = Form(...),
    db: Session = Depends(get_db),
):
    original_name = Path(file.filename or "").name
    extension = Path(original_name).suffix.lower()

    if extension not in {".csv", ".xlsx"}:
        raise HTTPException(
            status_code=400,
            detail="Only CSV and XLSX files are supported.",
        )

    if not uploaded_by.strip():
        raise HTTPException(status_code=400, detail="Uploader is required.")

    content = await file.read(MAX_FILE_SIZE + 1)

    if not content:
        raise HTTPException(status_code=400, detail="The file is empty.")

    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=413,
            detail="Maximum upload size is 20 MB.",
        )

    try:
        import io

        if extension == ".csv":
            dataframe = pd.read_csv(io.BytesIO(content))
        else:
            dataframe = pd.read_excel(io.BytesIO(content), engine="openpyxl")

        missing_columns = sorted(
            REQUIRED_COLUMNS - set(dataframe.columns.astype(str))
        )

        errors = []

        if dataframe.empty:
            errors.append("The dataset contains no records.")

        if missing_columns:
            errors.append(
                "Missing required columns: " + ", ".join(missing_columns)
            )

        if dataframe.columns.duplicated().any():
            errors.append("Duplicate column names are not allowed.")

        if dataframe.empty is False and "case_number" in dataframe.columns:
            if dataframe["case_number"].isna().any():
                errors.append("Some records have missing case numbers.")
            elif dataframe["case_number"].astype(str).duplicated().any():
                errors.append("Duplicate case numbers exist in the file.")

        validation_status = "valid" if not errors else "invalid"

        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        stored_name = f"{uuid.uuid4().hex}{extension}"
        stored_path = UPLOAD_DIR / stored_name
        stored_path.write_bytes(content)

        record = DatasetUpload(
            filename=original_name,
            stored_filename=stored_name,
            uploaded_by=uploaded_by.strip(),
            validation_status=validation_status,
            approval_status="pending",
            validation_report=json.dumps({
                "row_count": len(dataframe),
                "columns": list(dataframe.columns.astype(str)),
                "errors": errors,
            }),
        )

        db.add(record)
        db.commit()
        db.refresh(record)

        return {
            "id": record.id,
            "filename": record.filename,
            "row_count": len(dataframe),
            "validation_status": record.validation_status,
            "approval_status": record.approval_status,
            "errors": errors,
        }

    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail=f"Could not read dataset: {exc}",
        ) from exc


@router.get("")
def list_datasets(db: Session = Depends(get_db)):
    records = (
        db.query(DatasetUpload)
        .order_by(DatasetUpload.created_at.desc())
        .all()
    )

    return [
        {
            "id": record.id,
            "filename": record.filename,
            "uploaded_by": record.uploaded_by,
            "validation_status": record.validation_status,
            "approval_status": record.approval_status,
            "validation_report": json.loads(record.validation_report or "{}"),
            "review_notes": record.review_notes,
            "created_at": record.created_at,
        }
        for record in records
    ]


@router.patch("/{dataset_id}/review")
def review_dataset(
    dataset_id: int,
    status: str = Form(...),
    review_notes: str = Form(""),
    db: Session = Depends(get_db),
):
    if status not in {"approved", "rejected"}:
        raise HTTPException(
            status_code=400,
            detail="Status must be approved or rejected.",
        )

    record = db.get(DatasetUpload, dataset_id)

    if record is None:
        raise HTTPException(status_code=404, detail="Dataset not found.")

    if record.approval_status != "pending":
        raise HTTPException(
            status_code=409,
            detail="This dataset has already been reviewed.",
        )

    if status == "approved" and record.validation_status != "valid":
        raise HTTPException(
            status_code=400,
            detail="Invalid datasets cannot be approved.",
        )

    record.approval_status = status
    record.review_notes = review_notes.strip() or None
    record.reviewed_at = datetime.utcnow()

    db.commit()
    db.refresh(record)

    return {
        "id": record.id,
        "filename": record.filename,
        "validation_status": record.validation_status,
        "approval_status": record.approval_status,
        "review_notes": record.review_notes,
    }
