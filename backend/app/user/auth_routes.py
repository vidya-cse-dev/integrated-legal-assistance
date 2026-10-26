
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import (
    Principal,
    create_access_token,
    get_current_principal,
    hash_password,
    verify_password,
)
from app.db.database import get_db
from app.models.auth_user import AuthUser
from app.models.legal_workflow import LawyerProfile, UserProfile

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    location: str | None = Field(default=None, max_length=150)
    preferred_language: str = Field(default="en", max_length=20)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)


class LawyerRegisterRequest(RegisterRequest):
    specialization: str = Field(min_length=2, max_length=100)
    experience_years: int = Field(ge=0, le=80)
    city: str | None = Field(default=None, max_length=150)
    languages: str = Field(default="", max_length=255)
    consultation_fee: float | None = Field(default=None, ge=0, le=1000000)
    biography: str | None = Field(default=None, max_length=5000)


def _legacy_public_user(db: Session, email: str):
    if not inspect(db.get_bind()).has_table("users"):
        return None
    return db.execute(
        text(
            """
            SELECT id, full_name, password_hash, is_active
            FROM users
            WHERE LOWER(email) = :email AND role = 'public_user'
            LIMIT 1
            """
        ),
        {"email": email},
    ).mappings().first()


def _create_user_account(db: Session, data: RegisterRequest, role: str) -> AuthUser:
    account = AuthUser(
        email=str(data.email).strip().lower(),
        password_hash=hash_password(data.password),
        role=role,
        is_active=True,
    )
    db.add(account)
    db.flush()
    db.add(
        UserProfile(
            user_id=account.id,
            full_name=data.full_name.strip(),
            location=data.location.strip() if data.location else None,
            preferred_language=data.preferred_language.strip().lower() or "en",
        )
    )
    return account


def _account_response(account: AuthUser, full_name: str) -> dict:
    return {
        "access_token": create_access_token(account),
        "token_type": "bearer",
        "user": {
            "id": account.id,
            "full_name": full_name,
            "email": account.email,
            "role": account.role,
        },
    }


@router.post("/register", status_code=201)
def register(data: RegisterRequest, db: Session = Depends(get_db)):
    email = str(data.email).lower()
    existing_account = (
        db.query(AuthUser)
        .filter(func.lower(AuthUser.email) == email)
        .first()
    )
    if existing_account or _legacy_public_user(db, email):
        raise HTTPException(status_code=409, detail="Email is already registered.")

    try:
        account = _create_user_account(db, data, "public_user")
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Email is already registered.") from exc
    return {"message": "Registration successful"}


@router.post("/register/lawyer", status_code=status.HTTP_201_CREATED)
def register_lawyer(data: LawyerRegisterRequest, db: Session = Depends(get_db)):
    email = str(data.email).strip().lower()
    if (
        db.query(AuthUser).filter(func.lower(AuthUser.email) == email).first()
        or _legacy_public_user(db, email)
    ):
        raise HTTPException(status_code=409, detail="Email is already registered.")

    try:
        account = _create_user_account(db, data, "lawyer")
        db.add(
            LawyerProfile(
                user_id=account.id,
                full_name=data.full_name.strip(),
                specialization=data.specialization.strip(),
                experience_years=data.experience_years,
                city=data.city.strip() if data.city else None,
                languages=data.languages.strip(),
                consultation_fee=data.consultation_fee,
                biography=data.biography.strip() if data.biography else None,
                is_active=True,
                is_verified=False,
            )
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Email is already registered.") from exc
    return {"message": "Lawyer profile submitted for verification."}


@router.post("/login")
def login(data: LoginRequest, db: Session = Depends(get_db)):
    email = str(data.email).lower()
    account = (
        db.query(AuthUser)
        .filter(func.lower(AuthUser.email) == email)
        .first()
    )
    full_name = None

    if account is not None:
        valid_password = verify_password(data.password, account.password_hash)
        profile = db.get(UserProfile, account.id)
        full_name = profile.full_name if profile else account.email
    else:
        legacy_user = _legacy_public_user(db, email)
        valid_password = bool(
            legacy_user
            and legacy_user["is_active"]
            and verify_password(data.password, legacy_user["password_hash"])
        )
        if valid_password and legacy_user:
            account = AuthUser(
                email=email,
                password_hash=legacy_user["password_hash"],
                role="public_user",
                is_active=True,
            )
            db.add(account)
            db.flush()
            full_name = legacy_user["full_name"]
            db.add(UserProfile(user_id=account.id, full_name=full_name))
            db.commit()

    if account is None or not valid_password:
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    if not account.is_active:
        raise HTTPException(status_code=403, detail="This account is inactive.")

    if account.role == "lawyer":
        lawyer_profile = (
            db.query(LawyerProfile)
            .filter(LawyerProfile.user_id == account.id)
            .first()
        )
        if lawyer_profile is None or not lawyer_profile.is_active:
            raise HTTPException(status_code=403, detail="Lawyer profile is inactive.")
        full_name = lawyer_profile.full_name

    return _account_response(account, full_name or account.email)


@router.get("/me")
def me(
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    account = principal.user
    profile = db.get(UserProfile, account.id)
    lawyer_profile = (
        db.query(LawyerProfile).filter(LawyerProfile.user_id == account.id).first()
        if account.role == "lawyer"
        else None
    )
    return {
        "id": account.id,
        "full_name": (
            lawyer_profile.full_name
            if lawyer_profile
            else profile.full_name if profile else account.email
        ),
        "email": account.email,
        "role": account.role,
    }
