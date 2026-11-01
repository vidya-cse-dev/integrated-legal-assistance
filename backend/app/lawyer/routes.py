import csv
import secrets
from pathlib import Path

import jwt
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.auth_user import AuthUser
from app.user.auth_routes import JWT_ALGORITHM, get_jwt_secret

router = APIRouter(
    prefix="/lawyer",
    tags=["Lawyer"],
)

bearer_scheme = HTTPBearer(auto_error=False)
PROFILE_PHOTO_DIR = Path(__file__).resolve().parents[2] / "uploads" / "lawyer_profiles"
MAX_PROFILE_PHOTO_SIZE = 5 * 1024 * 1024


class LawyerProfileUpdate(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    specialization: str = Field(min_length=2, max_length=100)
    experience: int = Field(ge=0, le=80)
    location: str = Field(min_length=2, max_length=150)
    languages: str = Field(min_length=2, max_length=255)
    availability: str = Field(pattern="^(Available|Busy|Unavailable)$")


def _require_lawyer(
    credentials: HTTPAuthorizationCredentials | None,
    db: Session,
) -> AuthUser:
    if credentials is None:
        raise HTTPException(status_code=401, detail="Authentication required.")
    try:
        claims = jwt.decode(
            credentials.credentials,
            get_jwt_secret(),
            algorithms=[JWT_ALGORITHM],
        )
        user_id = int(claims["sub"])
    except (jwt.InvalidTokenError, KeyError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired token.") from exc

    user = db.get(AuthUser, user_id)
    if user is None or not user.is_active or user.role != "lawyer":
        raise HTTPException(status_code=403, detail="An active lawyer account is required.")
    return user


def _lawyer_profile_row(db: Session, user_id: int):
    return db.execute(
        text("""
            SELECT id, name, specialization, experience, location, languages,
                   description, availability, consultation_fee, profile_photo_filename
            FROM lawyers
            WHERE auth_user_id = :user_id AND is_demo = 0
        """),
        {"user_id": user_id},
    ).mappings().first()


def _lawyer_profile_payload(profile, user: AuthUser) -> dict:
    if profile is None:
        return {
            "id": None,
            "name": user.full_name or user.email.split("@", 1)[0],
            "specialization": "",
            "experience": 0,
            "location": "",
            "languages": "",
            "description": "",
            "availability": "Available",
            "consultation_fee": None,
            "photo_url": None,
        }
    return {
        "id": profile["id"],
        "name": profile["name"],
        "specialization": profile["specialization"],
        "experience": profile["experience"],
        "location": profile["location"],
        "languages": profile["languages"],
        "description": profile["description"],
        "availability": profile["availability"],
        "consultation_fee": profile["consultation_fee"],
        "photo_url": (
            f"/api/v1/lawyers/{profile['id']}/photo"
            if profile["profile_photo_filename"]
            else None
        ),
    }


@router.get("/profile")
def get_lawyer_profile(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
):
    user = _require_lawyer(credentials, db)
    return _lawyer_profile_payload(_lawyer_profile_row(db, user.id), user)


@router.put("/profile")
def update_lawyer_profile(
    data: LawyerProfileUpdate,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
):
    user = _require_lawyer(credentials, db)
    profile = _lawyer_profile_row(db, user.id)
    values = {
        "name": data.name.strip(),
        "specialization": data.specialization.strip(),
        "experience": data.experience,
        "location": data.location.strip(),
        "languages": data.languages.strip(),
        "description": f"{data.specialization.strip()} legal services.",
        "availability": data.availability,
        "user_id": user.id,
    }

    user.full_name = values["name"]
    if profile is None:
        db.execute(
            text("""
                INSERT INTO lawyers
                    (name, specialization, experience, location, languages,
                     consultation_fee, description, is_active, is_demo,
                     auth_user_id, availability)
                VALUES
                    (:name, :specialization, :experience, :location, :languages,
                     0, :description, 1, 0, :user_id, :availability)
            """),
            values,
        )
    else:
        db.execute(
            text("""
                UPDATE lawyers
                SET name = :name, specialization = :specialization,
                    experience = :experience, location = :location,
                    languages = :languages, description = :description,
                    availability = :availability
                WHERE auth_user_id = :user_id
            """),
            values,
        )
    db.commit()
    return _lawyer_profile_payload(_lawyer_profile_row(db, user.id), user)


@router.post("/profile/photo")
async def upload_lawyer_profile_photo(
    file: UploadFile = File(...),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
):
    user = _require_lawyer(credentials, db)
    profile = _lawyer_profile_row(db, user.id)
    if profile is None:
        raise HTTPException(status_code=409, detail="Save your lawyer profile before adding a photo.")

    content = await file.read(MAX_PROFILE_PHOTO_SIZE + 1)
    if not content:
        raise HTTPException(status_code=400, detail="The profile photo is empty.")
    if len(content) > MAX_PROFILE_PHOTO_SIZE:
        raise HTTPException(status_code=413, detail="Profile photos must be 5 MB or smaller.")

    if content.startswith(b"\xff\xd8\xff"):
        extension = ".jpg"
    elif content.startswith(b"\x89PNG\r\n\x1a\n"):
        extension = ".png"
    elif content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        extension = ".webp"
    else:
        raise HTTPException(status_code=400, detail="Use a JPEG, PNG, or WebP profile photo.")

    stored_filename = f"{secrets.token_hex(16)}{extension}"
    PROFILE_PHOTO_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    stored_path = PROFILE_PHOTO_DIR / stored_filename
    with stored_path.open("xb") as output:
        output.write(content)

    old_filename = profile["profile_photo_filename"]
    try:
        db.execute(
            text("UPDATE lawyers SET profile_photo_filename = :filename WHERE id = :id"),
            {"filename": stored_filename, "id": profile["id"]},
        )
        db.commit()
    except Exception:
        db.rollback()
        stored_path.unlink(missing_ok=True)
        raise

    if old_filename:
        old_path = (PROFILE_PHOTO_DIR / old_filename).resolve()
        if old_path.parent == PROFILE_PHOTO_DIR.resolve():
            old_path.unlink(missing_ok=True)
    return {"photo_url": f"/api/v1/lawyers/{profile['id']}/photo"}


# ---------------- AI CASE ANALYSIS ----------------

class CaseAnalysisRequest(BaseModel):
    case_details: str = Field(
        ...,
        min_length=10,
        description="Details of the case submitted by the client",
    )


@router.post("/analyse-case")
def analyse_case_endpoint(request: CaseAnalysisRequest):
    """Generate a preliminary AI-assisted legal case analysis."""

    try:
        from app.lawyer.services.case_analysis import analyse_case

        result = analyse_case(request.case_details)
        return result

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    except (ImportError, ModuleNotFoundError) as exc:
        raise HTTPException(
            status_code=503,
            detail="AI case analysis dependencies are unavailable. Install the backend requirements and try again.",
        ) from exc

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Unable to analyse the case. Please try again later.",
        ) from exc


# ---------------- LAWYER RECOMMENDATIONS ----------------

DATASET_PATH = (
    Path(__file__).resolve().parents[3]
    / "datasets"
    / "sample_lawyers_100.csv"
)


@router.get("/recommend")
def recommend_lawyers(
    specialization: str = Query(..., min_length=2),
    city: str = Query(..., min_length=2),
):
    """Find lawyers matching the requested specialization and city."""

    if not DATASET_PATH.is_file():
        raise HTTPException(
            status_code=500,
            detail="Lawyer dataset not found.",
        )

    try:
        with open(
            DATASET_PATH,
            mode="r",
            encoding="utf-8-sig",
            newline="",
        ) as file:
            lawyers = list(csv.DictReader(file))

        matches = [
            lawyer
            for lawyer in lawyers
            if lawyer.get("specialization", "").strip().casefold()
            == specialization.strip().casefold()
            and lawyer.get("city", "").strip().casefold()
            == city.strip().casefold()
        ]

        return {
            "count": len(matches),
            "lawyers": matches,
        }

    except (OSError, csv.Error) as exc:
        raise HTTPException(
            status_code=500,
            detail="Unable to read the lawyer dataset.",
        ) from exc