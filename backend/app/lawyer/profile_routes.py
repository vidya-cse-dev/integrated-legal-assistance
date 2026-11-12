import csv
from decimal import Decimal
from pathlib import Path
from typing import Literal
from uuid import uuid4

import jwt
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.dataset_upload import DatasetUpload
from app.models.uploaded_case_status import UploadedCaseStatus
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
HISTORICAL_CASE_DATASET_PATH = (
    Path(__file__).resolve().parents[3]
    / "datasets"
    / "court"
    / "court_admin_historical_case_dataset.csv"
)
HISTORICAL_CASE_CATEGORY_BY_SPECIALIZATION = {
    "criminal law": "Criminal",
    "consumer law": "Consumer",
    "corporate law": "Corporate",
    "cyber law": "Cyber",
    "employment law": "Labour/Employment",
    "family law": "Family",
    "property law": "Property",
}
def get_historical_case_examples_for_specialization(
    specialization: str | None,
) -> dict:
    category = HISTORICAL_CASE_CATEGORY_BY_SPECIALIZATION.get(
        (specialization or "").strip().casefold()
    )
    notice = (
        "Historical sample records matched by specialization only. "
        "They are not verified cases handled by this lawyer."
    )
    if category is None:
        return {
            "cases": [],
            "count": 0,
            "matched_category": None,
            "source": HISTORICAL_CASE_DATASET_PATH.name,
            "notice": (
                f"The historical dataset has no exact category for "
                f"{specialization or 'this specialization'}; no examples are shown."
            ),
        }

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
            matching_cases = [
                row
                for row in reader
                if (row.get("case_category") or "").strip().casefold()
                == category.casefold()
            ]
    except (OSError, csv.Error) as exc:
        raise HTTPException(
            status_code=500,
            detail="Unable to read historical case examples.",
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
    return {
        "cases": examples,
        "count": len(examples),
        "matched_category": category,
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
            "photo_url": None,
        }
    profile = db.execute(
        text("""
                 SELECT id, name, specialization, experience, location, languages,
                     availability, consultation_fee, profile_photo_filename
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
    data.pop("profile_photo_filename")
    return data


@router.get("/cases")
def get_linked_uploaded_cases(
    identity: dict = Depends(get_linked_lawyer),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(UploadedCaseStatus, DatasetUpload.filename)
        .join(DatasetUpload, DatasetUpload.id == UploadedCaseStatus.dataset_id)
        .filter(
            UploadedCaseStatus.lawyer_user_id == identity["user_id"],
            DatasetUpload.approval_status == "approved",
            DatasetUpload.validation_status == "valid",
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
                "status_source": case.status_source,
                "status_remarks": case.status_remarks,
                "decision_date": case.decision_date.isoformat() if case.decision_date else None,
                "dataset_filename": filename,
                "updated_at": case.updated_at.isoformat(),
            }
            for case, filename in rows
        ]
    }


@router.get("/historical-case-examples")
def get_historical_case_examples(
    identity: dict = Depends(get_linked_lawyer),
    db: Session = Depends(get_db),
):
    if identity["lawyer_id"] is None:
        raise HTTPException(
            status_code=409,
            detail="Save your professional profile before loading related case examples.",
        )

    profile = db.execute(
        text("SELECT specialization FROM lawyers WHERE id = :lawyer_id"),
        {"lawyer_id": identity["lawyer_id"]},
    ).mappings().first()
    if profile is None:
        raise HTTPException(status_code=404, detail="Lawyer profile was not found.")

    return get_historical_case_examples_for_specialization(
        profile["specialization"]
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
    }
    if identity["lawyer_id"] is None:
        result = db.execute(
            text("""
                INSERT INTO lawyers
                    (name, specialization, experience, location, languages,
                     consultation_fee, description, availability, is_active,
                     is_demo, auth_user_id)
                VALUES
                    (:name, :specialization, :experience, :location, :languages,
                     :consultation_fee, :description, :availability, 1, 0, :user_id)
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
                consultation_fee = :consultation_fee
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
    return {"photo_url": f"/api/v1/lawyers/{identity['lawyer_id']}/photo"}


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
    }
    selected_columns = [
        f"{name_column} AS name",
        f"{experience_column} AS experience",
        f"{city_column} AS location",
        "specialization",
    ]
    selected_columns.extend(
        f"{column} AS {alias}" if column in columns else f"NULL AS {alias}"
        for alias, column in optional_columns.items()
    )
    where_clauses = []
    if "is_active" in columns:
        where_clauses.append("is_active = 1")
    if {"is_demo", "source_lawyer_id"} <= columns:
        where_clauses.append(
            "(COALESCE(is_demo, 0) = 0 OR source_lawyer_id IS NOT NULL)"
        )
    where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
    rows = db.execute(
        text(f"""
            SELECT id, {', '.join(selected_columns)}
            FROM lawyers
            {where_sql}
            ORDER BY {name_column}, id
        """)
    ).mappings().all()
    return {
        "lawyers": [
            {
                "id": row["id"],
                "name": row["name"],
                "specialization": row["specialization"],
                "experience": row["experience"],
                "location": row["location"],
                "languages": row["languages"],
                "consultation_fee": row["consultation_fee"],
                "description": row["description"],
                "availability": row["availability"],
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
            }
            for row in rows
        ]
    }