import csv
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Literal
from uuid import uuid4

import jwt
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.dataset_upload import DatasetUpload
from app.models.uploaded_case_status import UploadedCaseStatus
from app.lawyer.case_import import (
    delete_lawyer_case,
    delete_lawyer_case_dataset,
    is_lawyer_case_dataset,
    manual_case_csv,
    parse_field_mappings,
    prepare_case_upload,
    preview_rows,
    read_case_upload,
    save_lawyer_case_dataset,
)
from app.lawyer.photo_utils import get_photo_attribution
from app.services.audit import record_audit
from app.user.auth_routes import JWT_ALGORITHM, bearer_scheme, get_jwt_secret

router = APIRouter(prefix="/api/v1/lawyer", tags=["Lawyer Profile"])
public_photo_router = APIRouter(prefix="/api/v1/lawyers", tags=["Lawyer Profiles"])
PHOTO_DIR = Path(__file__).resolve().parents[3] / "private_storage" / "lawyer_photos"
MAX_PHOTO_BYTES = 5 * 1024 * 1024
PHOTO_FORMATS = {
    "image/jpeg": (".jpg", lambda data: data.startswith(b"\xff\xd8\xff")),
    "image/png": (".png", lambda data: data.startswith(b"\x89PNG\r\n\x1a\n")),
    "image/webp": (
        ".webp",
        lambda data: data.startswith(b"RIFF") and data[8:12] == b"WEBP",
    ),
}


class LawyerCaseWorkflowStageUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    workflow_stage: Literal["pending", "in_review", "accepted", "closed"]


HISTORICAL_CASE_DATASET_PATH = (
    Path(__file__).resolve().parents[3]
    / "datasets"
    / "court"
    / "court_admin_historical_case_dataset.csv"
)
HISTORICAL_CASE_CATEGORY_BY_SPECIALIZATION = {
    "criminal law": "Criminal",
    "consumer law": "Consumer",
    "consumer rights": "Consumer",
    "corporate law": "Corporate",
    "cyber law": "Cyber",
    "employment law": "Labour/Employment",
    "family law": "Family",
    "intellectual property rights": "Intellectual Property",
    "intellectual property rights, international trade law, civil disputes": (
        "Intellectual Property"
    ),
    "property law": "Property",
}

HISTORICAL_CASE_CATEGORIES_BY_SPECIALIZATION = {
    **{
        specialization: (category,)
        for specialization, category in HISTORICAL_CASE_CATEGORY_BY_SPECIALIZATION.items()
    },
    "civil law": (
        "Banking/Finance",
        "Consumer",
        "Contract",
        "Motor Vehicle",
        "Property",
        "Tax",
    ),
    "property , criminal": ("Criminal", "Property"),
}


def get_historical_case_examples_for_specialization(
    specialization: str | None,
    display_limit: int | None = None,
) -> dict:
    if display_limit is not None and display_limit < 0:
        raise ValueError("display_limit cannot be negative.")
    normalized_specialization = (specialization or "").strip().casefold()
    categories = HISTORICAL_CASE_CATEGORIES_BY_SPECIALIZATION.get(
        normalized_specialization
    )
    match_type = "specialization_matched"
    if categories is None:
        categories = ()
        match_type = "general_context"
    elif len(categories) > 1:
        match_type = "related_categories"

    try:
        with HISTORICAL_CASE_DATASET_PATH.open(
            mode="r",
            encoding="utf-8-sig",
            newline="",
        ) as file:
            reader = csv.DictReader(file)
            required_columns = {"case_id", "case_category"}
            if not required_columns.issubset(reader.fieldnames or ()):
                raise HTTPException(
                    status_code=500,
                    detail="Historical case dataset is missing required columns.",
                )
            dataset_rows = list(reader)
            matching_cases = (
                dataset_rows
                if match_type == "general_context"
                else [
                    row
                    for row in dataset_rows
                    if (row.get("case_category") or "").strip().casefold()
                    in {category.casefold() for category in categories}
                ]
            )
    except (OSError, csv.Error) as exc:
        raise HTTPException(
            status_code=500,
            detail="Unable to read historical case records.",
        ) from exc

    examples = [
        {
            "case_number": row["case_id"],
            "title": row.get("case_sub_category") or row["case_category"],
            "case_type": row["case_category"],
            "case_sub_category": row.get("case_sub_category") or "",
            "stage": row.get("case_stage") or "",
            "status": row.get("case_status") or "",
            "filing_date": row.get("filing_date") or None,
            "disposal_date": row.get("disposal_date") or None,
            "last_hearing_date": row.get("last_hearing_date") or None,
            "jurisdiction": row.get("jurisdiction") or "",
            "court_level": row.get("court_level") or "",
            "court_type": row.get("court_type") or "",
            "number_of_hearings": row.get("number_of_hearings") or None,
            "resolution_type": row.get("resolution_type") or "",
        }
        for row in matching_cases
    ]
    matched_categories = sorted(
        {
            str(row.get("case_category") or "").strip()
            for row in matching_cases
            if (row.get("case_category") or "").strip()
        }
    )
    if match_type == "general_context":
        notice = (
            f"No exact historical category is available for "
            f"{specialization or 'this specialization'}. General historical "
            "records are shown for context; they are not specialty-matched or "
            "verified as handled by this lawyer."
        )
    elif match_type == "related_categories":
        notice = (
            "Historical records are matched to related civil-law categories "
            f"({', '.join(matched_categories)}); they are not verified cases "
            "handled by this lawyer."
        )
    else:
        notice = (
            "Historical records are matched by specialization only. "
            "They are not verified cases handled by this lawyer."
        )
    display_cases = (
        examples if display_limit is None else examples[:display_limit]
    )
    return {
        "cases": display_cases,
        "count": len(examples),
        "matched_category": (
            matched_categories[0] if len(matched_categories) == 1 else None
        ),
        "matched_categories": matched_categories,
        "match_type": match_type,
        "source": HISTORICAL_CASE_DATASET_PATH.name,
        "notice": notice,
    }


class LawyerProfileUpdate(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    specialization: str = Field(min_length=2, max_length=100)
    experience: int = Field(ge=0, le=80)
    location: str = Field(min_length=2, max_length=100)
    languages: str = Field(min_length=2, max_length=255)
    availability: Literal["Available", "Busy", "Unavailable"] = "Available"
    consultation_fee: Decimal = Field(ge=0, max_digits=10, decimal_places=2)
    practice_level: Literal["licensed", "junior", "intern"] = "licensed"
    supervisor_name: str | None = Field(default=None, max_length=150)

    @field_validator("supervisor_name")
    @classmethod
    def clean_supervisor_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip() or None

    @model_validator(mode="after")
    def require_supervisor_for_junior_profiles(self) -> "LawyerProfileUpdate":
        if self.practice_level in {"junior", "intern"} and not self.supervisor_name:
            raise ValueError("A supervisor name is required for junior and intern profiles.")
        return self


class LawyerManualCase(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    case_number: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=250)
    case_type: str = Field(min_length=1, max_length=100)
    court_name: str = Field(min_length=1, max_length=200)
    filing_date: date
    status: Literal["pending", "ongoing", "closed", "unverified"] = "pending"
    decision_date: date | None = None

def get_linked_lawyer(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> dict:
    try:
        claims = jwt.decode(
            credentials.credentials,
            get_jwt_secret(),
            algorithms=[JWT_ALGORITHM],
        )
        user_id = int(claims["sub"])
    except (jwt.InvalidTokenError, KeyError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired token.") from exc

    account = db.execute(
        text("SELECT role, is_active, full_name, email FROM auth_users WHERE id = :user_id"),
        {"user_id": user_id},
    ).mappings().first()
    if account is None or not account["is_active"] or account["role"] != "lawyer":
        raise HTTPException(status_code=403, detail="An active lawyer account is required.")

    lawyer = db.execute(
        text(
            "SELECT id FROM lawyers "
            "WHERE auth_user_id = :user_id"
        ),
        {"user_id": user_id},
    ).mappings().first()
    return {
        "user_id": user_id,
        "lawyer_id": lawyer["id"] if lawyer is not None else None,
        "full_name": account["full_name"] or account["email"].split("@", 1)[0],
        "email": account["email"],
    }


@router.get("/profile")
def get_lawyer_profile(
    identity: dict = Depends(get_linked_lawyer),
    db: Session = Depends(get_db),
):
    if identity["lawyer_id"] is None:
        return {
            "id": None,
            "name": identity["full_name"],
            "specialization": "",
            "experience": 0,
            "location": "",
            "languages": "",
            "availability": "Available",
            "consultation_fee": 0,
            "practice_level": "licensed",
            "supervisor_name": None,
            "photo_url": None,
            "photo_attribution": None,
        }
    profile = db.execute(
        text("""
                 SELECT id, name, specialization, experience, location, languages,
                     availability, consultation_fee, practice_level, supervisor_name,
                     profile_photo_filename
            FROM lawyers
            WHERE id = :lawyer_id
        """),
        {"lawyer_id": identity["lawyer_id"]},
    ).mappings().first()
    if profile is None:
        raise HTTPException(status_code=404, detail="Lawyer profile was not found.")
    data = dict(profile)
    data["photo_url"] = (
        f"/api/v1/lawyers/{profile['id']}/photo"
        if profile["profile_photo_filename"]
        else None
    )
    data["photo_attribution"] = get_photo_attribution(
        profile["profile_photo_filename"]
    )
    data.pop("profile_photo_filename")
    return data


@router.get("/cases")
def get_linked_uploaded_cases(
    identity: dict = Depends(get_linked_lawyer),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(
            UploadedCaseStatus,
            DatasetUpload.filename,
            DatasetUpload.id,
            DatasetUpload.approval_status,
            DatasetUpload.uploaded_by_id,
            DatasetUpload.review_notes,
        )
        .join(DatasetUpload, DatasetUpload.id == UploadedCaseStatus.dataset_id)
        .filter(
            UploadedCaseStatus.lawyer_user_id == identity["user_id"],
            DatasetUpload.validation_status == "valid",
            DatasetUpload.approval_status.in_(["pending", "approved", "rejected"]),
            DatasetUpload.processing_status != "archived",
            DatasetUpload.source_type.in_(["court_cases", "historical_cases"]),
        )
        .order_by(UploadedCaseStatus.updated_at.desc())
        .all()
    )
    return {
        "cases": [
            {
                "case_number": case.case_number,
                "title": case.title,
                "case_type": case.case_type,
                "court_name": case.court_name,
                "filing_date": case.filing_date.isoformat() if case.filing_date else None,
                "status": case.status,
                "workflow_stage": case.workflow_stage,
                "status_source": case.status_source,
                "status_remarks": case.status_remarks,
                "decision_date": case.decision_date.isoformat() if case.decision_date else None,
                "dataset_filename": filename,
                "updated_at": case.updated_at.isoformat(),
                "dataset_id": dataset_id,
                "case_id": case.id,
                "approval_status": approval_status,
                "self_reported": uploaded_by_id == identity["user_id"],
                "review_notes": review_notes,
            }
            for (
                case,
                filename,
                dataset_id,
                approval_status,
                uploaded_by_id,
                review_notes,
            ) in rows
        ]
    }


@router.patch("/cases/{case_id}/stage")
def update_lawyer_case_workflow_stage(
    case_id: int,
    update: LawyerCaseWorkflowStageUpdate,
    identity: dict = Depends(get_linked_lawyer),
    db: Session = Depends(get_db),
):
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

    previous_stage = uploaded_case.workflow_stage
    uploaded_case.workflow_stage = update.workflow_stage
    uploaded_case.updated_by_id = identity["user_id"]
    record_audit(
        db,
        actor_id=identity["user_id"],
        action="lawyer_case_workflow_stage_updated",
        record_type="uploaded_case",
        record_id=uploaded_case.id,
        details={
            "dataset_id": dataset.id,
            "case_number": uploaded_case.case_number,
            "previous_stage": previous_stage,
            "workflow_stage": update.workflow_stage,
        },
    )
    db.commit()
    db.refresh(uploaded_case)
    return {
        "case_id": uploaded_case.id,
        "workflow_stage": uploaded_case.workflow_stage,
    }


@router.delete("/cases/datasets/{dataset_id}", status_code=204)
def delete_lawyer_case_dataset_route(
    dataset_id: int,
    identity: dict = Depends(get_linked_lawyer),
    db: Session = Depends(get_db),
):
    delete_lawyer_case_dataset(
        dataset_id=dataset_id,
        db=db,
        identity=identity,
    )


@router.delete("/cases/{case_id}")
def delete_lawyer_case_route(
    case_id: int,
    identity: dict = Depends(get_linked_lawyer),
    db: Session = Depends(get_db),
):
    return delete_lawyer_case(
        case_id=case_id,
        db=db,
        identity=identity,
    )


@router.post("/cases/ingestion/preview")
async def preview_lawyer_case_upload(
    file: UploadFile = File(...),
    field_mappings: str | None = Form(None),
    identity: dict = Depends(get_linked_lawyer),
):
    del identity
    filename, content = await read_case_upload(file)
    dataframe, report, source_columns, mapping_candidates = prepare_case_upload(
        content,
        filename,
        parse_field_mappings(field_mappings),
    )
    return {
        "filename": filename,
        "required_fields": [
            "case_number",
            "title",
            "case_type",
            "court_name",
            "filing_date",
        ],
        "source_columns": source_columns,
        "detected_format": report["detected_format"],
        "field_mappings": report["field_mappings"],
        "mapping_candidates": mapping_candidates,
        "report": {
            **report,
            "file_size_bytes": len(content),
            "preview_limit": 10,
        },
        "preview_rows": preview_rows(dataframe),
    }


@router.post("/cases/ingestion/import")
async def import_lawyer_case_upload(
    file: UploadFile = File(...),
    field_mappings: str | None = Form(None),
    identity: dict = Depends(get_linked_lawyer),
    db: Session = Depends(get_db),
):
    filename, content = await read_case_upload(file)
    dataframe, report, _, _ = prepare_case_upload(
        content,
        filename,
        parse_field_mappings(field_mappings),
    )
    dataset = save_lawyer_case_dataset(
        original_name=filename,
        content=content,
        dataframe=dataframe,
        report=report,
        db=db,
        identity=identity,
    )
    return {
        "dataset_id": dataset.id,
        "filename": dataset.filename,
        "validation_status": dataset.validation_status,
        "approval_status": dataset.approval_status,
        "case_count": len(dataframe.index),
    }


@router.post("/cases/manual")
def create_lawyer_case(
    data: LawyerManualCase,
    identity: dict = Depends(get_linked_lawyer),
    db: Session = Depends(get_db),
):
    if data.status == "closed" and data.decision_date is None:
        raise HTTPException(
            status_code=422,
            detail="A closed case requires a decision date.",
        )
    if data.status != "closed" and data.decision_date is not None:
        raise HTTPException(
            status_code=422,
            detail="Only a closed case can have a decision date.",
        )
    if data.decision_date and data.decision_date < data.filing_date:
        raise HTTPException(
            status_code=422,
            detail="The decision date cannot be earlier than the filing date.",
        )
    content = manual_case_csv(data.model_dump(mode="json"))
    filename = "manual-case.csv"
    dataframe, report, _, _ = prepare_case_upload(content, filename)
    dataset = save_lawyer_case_dataset(
        original_name=filename,
        content=content,
        dataframe=dataframe,
        report=report,
        db=db,
        identity=identity,
    )
    return {
        "dataset_id": dataset.id,
        "filename": dataset.filename,
        "validation_status": dataset.validation_status,
        "approval_status": dataset.approval_status,
        "case_count": len(dataframe.index),
    }


@router.get("/historical-case-examples")
def get_historical_case_examples(
    identity: dict = Depends(get_linked_lawyer),
    db: Session = Depends(get_db),
):
    if identity["lawyer_id"] is None:
        raise HTTPException(
            status_code=409,
            detail="Save your professional profile before loading related historical cases.",
        )

    profile = db.execute(
        text("SELECT specialization FROM lawyers WHERE id = :lawyer_id"),
        {"lawyer_id": identity["lawyer_id"]},
    ).mappings().first()
    if profile is None:
        raise HTTPException(status_code=404, detail="Lawyer profile was not found.")

    return get_historical_case_examples_for_specialization(
        profile["specialization"],
        display_limit=10,
    )


@router.put("/profile")
def update_lawyer_profile(
    data: LawyerProfileUpdate,
    identity: dict = Depends(get_linked_lawyer),
    db: Session = Depends(get_db),
):
    values = {
        "lawyer_id": identity["lawyer_id"],
        "user_id": identity["user_id"],
        "name": data.name.strip(),
        "specialization": data.specialization.strip(),
        "experience": data.experience,
        "location": data.location.strip(),
        "languages": data.languages.strip(),
        "availability": data.availability,
        "consultation_fee": str(data.consultation_fee),
        "practice_level": data.practice_level,
        "supervisor_name": data.supervisor_name,
    }
    if identity["lawyer_id"] is None:
        result = db.execute(
            text("""
                INSERT INTO lawyers
                    (name, specialization, experience, location, languages,
                     consultation_fee, description, availability, is_active,
                     is_demo, auth_user_id, practice_level, supervisor_name)
                VALUES
                    (:name, :specialization, :experience, :location, :languages,
                     :consultation_fee, :description, :availability, 1, 0, :user_id,
                     :practice_level, :supervisor_name)
            """),
            {**values, "description": f"{data.specialization.strip()} legal services."},
        )
        values["lawyer_id"] = result.lastrowid
    else:
        db.execute(
            text("""
            UPDATE lawyers
            SET name = :name,
                specialization = :specialization,
                experience = :experience,
                location = :location,
                languages = :languages,
                availability = :availability,
                consultation_fee = :consultation_fee,
                practice_level = :practice_level,
                supervisor_name = :supervisor_name
            WHERE id = :lawyer_id
            """),
            values,
        )
    db.execute(
        text("UPDATE auth_users SET full_name = :name WHERE id = :user_id"),
        {"name": values["name"], "user_id": identity["user_id"]},
    )
    db.commit()
    return {"message": "Lawyer profile updated.", "lawyer_id": values["lawyer_id"]}


@router.put("/profile/photo")
def upload_lawyer_photo(
    file: UploadFile = File(...),
    identity: dict = Depends(get_linked_lawyer),
    db: Session = Depends(get_db),
):
    if identity["lawyer_id"] is None:
        raise HTTPException(
            status_code=409,
            detail="Save your professional profile before uploading a photo.",
        )
    content_type = (file.content_type or "").lower()
    photo_format = PHOTO_FORMATS.get(content_type)
    if photo_format is None:
        raise HTTPException(status_code=415, detail="Use a JPEG, PNG, or WebP photo.")

    image = file.file.read(MAX_PHOTO_BYTES + 1)
    if len(image) > MAX_PHOTO_BYTES:
        raise HTTPException(status_code=413, detail="Photo must be 5 MB or smaller.")
    extension, is_valid_image = photo_format
    if not is_valid_image(image):
        raise HTTPException(status_code=415, detail="The uploaded file is not a valid image.")

    previous = db.execute(
        text("SELECT profile_photo_filename FROM lawyers WHERE id = :lawyer_id"),
        {"lawyer_id": identity["lawyer_id"]},
    ).scalar_one_or_none()
    filename = f"{uuid4().hex}{extension}"
    PHOTO_DIR.mkdir(parents=True, exist_ok=True)
    (PHOTO_DIR / filename).write_bytes(image)
    try:
        db.execute(
            text("UPDATE lawyers SET profile_photo_filename = :filename WHERE id = :lawyer_id"),
            {"filename": filename, "lawyer_id": identity["lawyer_id"]},
        )
        db.commit()
    except Exception:
        (PHOTO_DIR / filename).unlink(missing_ok=True)
        db.rollback()
        raise

    if previous and Path(previous).name == previous:
        (PHOTO_DIR / previous).unlink(missing_ok=True)
    return {
        "photo_url": f"/api/v1/lawyers/{identity['lawyer_id']}/photo",
        "photo_attribution": get_photo_attribution(filename),
    }


@router.delete("/profile/photo")
def delete_lawyer_photo(
    identity: dict = Depends(get_linked_lawyer),
    db: Session = Depends(get_db),
):
    if identity["lawyer_id"] is None:
        raise HTTPException(status_code=404, detail="Profile photo was not found.")
    previous = db.execute(
        text("SELECT profile_photo_filename FROM lawyers WHERE id = :lawyer_id"),
        {"lawyer_id": identity["lawyer_id"]},
    ).scalar_one_or_none()
    db.execute(
        text("UPDATE lawyers SET profile_photo_filename = NULL WHERE id = :lawyer_id"),
        {"lawyer_id": identity["lawyer_id"]},
    )
    db.commit()
    if previous and Path(previous).name == previous:
        (PHOTO_DIR / previous).unlink(missing_ok=True)
    return {"message": "Profile photo removed."}


@public_photo_router.get("/{lawyer_id}/photo")
def get_public_lawyer_photo(lawyer_id: int, db: Session = Depends(get_db)):
    columns = {column["name"] for column in inspect(db.get_bind()).get_columns("lawyers")}
    if "profile_photo_filename" not in columns:
        raise HTTPException(status_code=404, detail="Lawyer photo was not found.")
    conditions = ["id = :lawyer_id", "profile_photo_filename IS NOT NULL"]
    if "is_active" in columns:
        conditions.append("is_active = 1")
    if "is_demo" in columns:
        if "source_lawyer_id" in columns:
            conditions.append(
                "(COALESCE(is_demo, 0) = 0 OR source_lawyer_id IS NOT NULL)"
            )
        else:
            conditions.append("is_demo = 0")
    filename = db.execute(
        text(
            "SELECT profile_photo_filename FROM lawyers WHERE "
            + " AND ".join(conditions)
        ),
        {"lawyer_id": lawyer_id},
    ).scalar_one_or_none()
    if not filename or Path(filename).name != filename:
        raise HTTPException(status_code=404, detail="Lawyer photo was not found.")
    photo_path = PHOTO_DIR / filename
    if not photo_path.is_file():
        raise HTTPException(status_code=404, detail="Lawyer photo was not found.")
    media_type = next(
        (content_type for content_type, (extension, _) in PHOTO_FORMATS.items()
         if photo_path.suffix == extension),
        "application/octet-stream",
    )
    return FileResponse(photo_path, media_type=media_type)


@public_photo_router.get("/directory")
def get_public_lawyer_directory(db: Session = Depends(get_db)):
    columns = {column["name"] for column in inspect(db.get_bind()).get_columns("lawyers")}
    name_column = "full_name" if "full_name" in columns else "name"
    experience_column = "experience_years" if "experience_years" in columns else "experience"
    city_column = "city" if "city" in columns else "location"
    if not {"id", name_column, experience_column, city_column, "specialization"} <= columns:
        raise HTTPException(status_code=503, detail="The lawyer directory schema is unavailable.")

    optional_columns = {
        "languages": "languages",
        "consultation_fee": "consultation_fee",
        "description": "description",
        "availability": "availability",
        "is_demo": "is_demo",
        "source_lawyer_id": "source_lawyer_id",
        "is_verified": "is_verified",
        "profile_photo_filename": "profile_photo_filename",
        "practice_level": "practice_level",
        "supervisor_name": "supervisor_name",
    }
    selected_columns = [
        f"l.{name_column} AS name",
        f"l.{experience_column} AS experience",
        f"l.{city_column} AS location",
        "l.specialization",
    ]
    selected_columns.extend(
        f"l.{column} AS {alias}" if column in columns else f"NULL AS {alias}"
        for alias, column in optional_columns.items()
    )
    selected_columns.extend([
        "COALESCE(completed.completed_consultations, 0) AS completed_consultations",
        "COALESCE(feedback.rating_count, 0) AS rating_count",
        "feedback.average_rating AS average_rating",
    ])
    where_clauses = []
    if "is_active" in columns:
        where_clauses.append("l.is_active = 1")
    if {"is_demo", "source_lawyer_id"} <= columns:
        where_clauses.append(
            "(COALESCE(l.is_demo, 0) = 0 OR l.source_lawyer_id IS NOT NULL)"
        )
    where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
    rows = db.execute(
        text(f"""
            SELECT l.id, {', '.join(selected_columns)}
            FROM lawyers AS l
            LEFT JOIN (
                SELECT lawyer_id, COUNT(*) AS completed_consultations
                FROM consultation_requests
                WHERE status = 'Completed'
                GROUP BY lawyer_id
            ) AS completed ON completed.lawyer_id = l.id
            LEFT JOIN (
                SELECT lawyer_id, COUNT(*) AS rating_count,
                       AVG(rating) AS average_rating
                FROM lawyer_feedback
                GROUP BY lawyer_id
            ) AS feedback ON feedback.lawyer_id = l.id
            {where_sql}
            ORDER BY l.{name_column}, l.id
        """)
    ).mappings().all()
    lawyers = []
    for row in rows:
        experience = max(0.0, float(row["experience"] or 0))
        completed_count = int(row["completed_consultations"] or 0)
        rating_count = int(row["rating_count"] or 0)
        practice_level = str(row["practice_level"] or "licensed").casefold()
        average_rating = (
            float(row["average_rating"]) if rating_count else None
        )
        bayesian_rating = (
            ((average_rating or 0) * rating_count + 3.5 * 5)
            / (rating_count + 5)
        )
        performance_score = (
            min(experience, 30) / 30 * 20
            + min(completed_count, 50) / 50 * 30
            + bayesian_rating / 5 * 50
        )
        lawyer = {
            "id": row["id"],
            "name": row["name"],
            "specialization": row["specialization"],
            "experience": row["experience"],
            "location": row["location"],
            "languages": row["languages"],
            "consultation_fee": row["consultation_fee"],
            "description": row["description"],
            "availability": row["availability"],
            "practice_level": practice_level,
            "supervisor_name": row["supervisor_name"],
            "requires_supervision": practice_level in {"junior", "intern"},
            "is_demo": bool(row["is_demo"]) if row["is_demo"] is not None else False,
            "is_sample_data": bool(row["is_demo"]) if row["is_demo"] is not None else False,
            "lawyer_id": row["source_lawyer_id"],
            "is_verified": (
                bool(row["is_verified"])
                if row["is_verified"] is not None
                else None
            ),
            "photo_url": (
                f"/api/v1/lawyers/{row['id']}/photo"
                if row["profile_photo_filename"]
                else None
            ),
            "photo_attribution": get_photo_attribution(
                row["profile_photo_filename"]
            ),
            "completed_consultations": completed_count,
            "average_rating": round(average_rating, 2) if average_rating is not None else None,
            "rating_count": rating_count,
            "performance_score": round(performance_score, 2),
            "_experience_for_sort": experience,
        }
        lawyers.append(lawyer)

    lawyers.sort(
        key=lambda lawyer: (
            -lawyer["performance_score"],
            -lawyer["rating_count"],
            -lawyer["completed_consultations"],
            -lawyer["_experience_for_sort"],
            str(lawyer["name"] or "").casefold(),
            lawyer["id"],
        )
    )
    for position, lawyer in enumerate(lawyers, start=1):
        lawyer["performance_rank"] = position
        del lawyer["_experience_for_sort"]
    return {
        "lawyers": lawyers
    }