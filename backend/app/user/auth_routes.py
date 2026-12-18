
import os
from datetime import datetime, timedelta, timezone
from typing import Literal

import jwt
from pwdlib import PasswordHash
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, text
from sqlalchemy.orm import Session

from app.auth.routes import login as authenticate_auth_user
from app.core.security import TOKEN_LIFETIME_SECONDS, hash_password
from app.db.database import get_db
from app.models.auth_user import AuthUser
from app.schemas.auth import LoginRequest as CoreLoginRequest

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])

password_hash = PasswordHash.recommended()
bearer_scheme = HTTPBearer()

JWT_SECRET = os.getenv("JWT_SECRET") or os.getenv("AUTH_TOKEN_SECRET")
JWT_ALGORITHM = "HS256"
TOKEN_MINUTES = TOKEN_LIFETIME_SECONDS // 60


def get_jwt_secret() -> str:
    if not JWT_SECRET:
        raise RuntimeError("Set JWT_SECRET or AUTH_TOKEN_SECRET in your root .env file.")
    return JWT_SECRET


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    role: Literal["public_user", "lawyer"] = "public_user"


class LoginRequest(BaseModel):
    email: EmailStr
    password: str
    role: Literal["public_user", "lawyer", "court_staff", "admin"] = "public_user"


class ApiLoginRequest(BaseModel):
    email: EmailStr
    password: str
    role: Literal["public_user", "lawyer", "court_staff", "admin"]


class ProfileUpdate(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    phone: str = Field(min_length=7, max_length=50)
    address: str = Field(default="", max_length=500)
    city: str = Field(default="", max_length=150)
    state: str = Field(default="", max_length=150)
    preferred_language: str = Field(default="English", min_length=1, max_length=50)


def is_active_public_user(db: Session, user_id: int) -> bool:
    get_record = getattr(db, "get", None)
    auth_user = get_record(AuthUser, user_id) if get_record is not None else None
    if auth_user is not None:
        return auth_user.is_active and auth_user.role == "public_user"

    return db.execute(
        text("SELECT id FROM users WHERE id = :user_id AND is_active = 1"),
        {"user_id": user_id},
    ).first() is not None


def create_token(user_id: int, role: str, account_source: str = "users") -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "role": role,
        "account_source": account_source,
        "iat": now,
        "exp": now + timedelta(minutes=TOKEN_MINUTES),
    }
    return jwt.encode(payload, get_jwt_secret(), algorithm=JWT_ALGORITHM)


@router.post("/register", status_code=201)
def register(data: RegisterRequest, db: Session = Depends(get_db)):
    email = str(data.email).lower()
    existing_auth_user = (
        db.query(AuthUser)
        .filter(func.lower(AuthUser.email) == email)
        .first()
    )
    existing_legacy_user = db.execute(
        text("SELECT id FROM users WHERE LOWER(email) = :email"),
        {"email": email},
    ).first()

    if existing_auth_user is not None or existing_legacy_user is not None:
        raise HTTPException(status_code=409, detail="Email is already registered.")

    if data.role == "lawyer":
        lawyer = AuthUser(
            email=email,
            full_name=data.full_name.strip(),
            password_hash=hash_password(data.password),
            role="lawyer",
        )
        db.add(lawyer)
        db.commit()
        db.refresh(lawyer)
        return {
            "message": "Lawyer account created. Please log in.",
            "user": {
                "id": lawyer.id,
                "full_name": data.full_name.strip(),
                "email": email,
                "role": "lawyer",
            },
        }

    hashed_password = password_hash.hash(data.password)

    result = db.execute(
        text("""
            INSERT INTO users
                (full_name, email, password_hash, role, is_active, created_at)
            VALUES
                (:full_name, :email, :password_hash, 'public_user', 1, :created_at)
        """),
        {
            "full_name": data.full_name.strip(),
            "email": email,
            "password_hash": hashed_password,
            "created_at": datetime.now(timezone.utc).replace(tzinfo=None),
        },
    )
    db.commit()

    user_id = result.lastrowid
    return {
        "message": "Registration successful",
        "user": {
            "id": user_id,
            "full_name": data.full_name.strip(),
            "email": email,
            "role": "public_user",
        },
    }


@router.post("/login")
def login(data: ApiLoginRequest, db: Session = Depends(get_db)):
    email = str(data.email).lower()
    auth_user = (
        db.query(AuthUser)
        .filter(func.lower(AuthUser.email) == email)
        .first()
    )
    if auth_user is not None:
        authenticated = authenticate_auth_user(
            CoreLoginRequest(email=email, password=data.password),
            db,
        )
        if authenticated.role != data.role:
            raise HTTPException(
                status_code=401,
                detail="Invalid email or password for the selected account type.",
            )
        token = (
            authenticated.access_token
            if authenticated.role in {"admin", "court_staff"}
            else create_token(
                auth_user.id,
                authenticated.role,
                account_source="auth_users",
            )
        )
        return {
            "access_token": token,
            "token_type": "bearer",
            "user": {
                "id": auth_user.id,
                "full_name": auth_user.full_name or auth_user.email.split("@", 1)[0],
                "email": auth_user.email,
                "role": authenticated.role,
            },
        }

    user = db.execute(
        text("""
            SELECT id, full_name, email, password_hash, role, is_active
            FROM users WHERE email = :email
        """),
        {"email": email},
    ).mappings().first()

    if not user or not password_hash.verify(data.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    if not user["is_active"]:
        raise HTTPException(status_code=403, detail="This account is inactive.")

    if user["role"] != data.role:
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password for the selected account type.",
        )

    token = create_token(user["id"], user["role"])
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user["id"],
            "full_name": user["full_name"],
            "email": user["email"],
            "role": user["role"],
        },
    }


@router.get("/me")
def me(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db),
):
    token = credentials.credentials
    try:
        payload = jwt.decode(
            token,
            get_jwt_secret(),
            algorithms=[JWT_ALGORITHM],
        )
        user_id = int(payload["sub"])
    except (jwt.InvalidTokenError, KeyError, TypeError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid or expired token.")

    account_source = payload.get("account_source")
    auth_user = db.get(AuthUser, user_id) if account_source != "users" else None
    if auth_user is not None:
        if not auth_user.is_active or auth_user.role != payload.get("role"):
            raise HTTPException(status_code=401, detail="User not found or inactive.")
        return {
            "id": auth_user.id,
            "full_name": auth_user.full_name or auth_user.email.split("@", 1)[0],
            "email": auth_user.email,
            "role": auth_user.role,
        }
    if account_source == "auth_users":
        raise HTTPException(status_code=401, detail="User not found or inactive.")

    user = db.execute(
        text("""
            SELECT id, full_name, email, role, is_active
            FROM users WHERE id = :user_id
        """),
        {"user_id": user_id},
    ).mappings().first()

    if not user or not user["is_active"]:
        raise HTTPException(status_code=401, detail="User not found or inactive.")

    return {
        "id": user["id"],
        "full_name": user["full_name"],
        "email": user["email"],
        "role": user["role"],
    }


def _profile_account(db: Session, payload: dict):
    try:
        user_id = int(payload["sub"])
    except (KeyError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired token.") from exc

    account_source = payload.get("account_source")
    auth_user = db.get(AuthUser, user_id) if account_source != "users" else None
    if auth_user is not None:
        if not auth_user.is_active or auth_user.role != payload.get("role"):
            raise HTTPException(status_code=401, detail="User not found or inactive.")
        return "auth_users", auth_user
    if account_source == "auth_users":
        raise HTTPException(status_code=401, detail="User not found or inactive.")

    user = db.execute(
        text("""
            SELECT id, full_name, email, phone, address, city, state,
                   preferred_language, role, is_active
            FROM users WHERE id = :user_id
        """),
        {"user_id": user_id},
    ).mappings().first()
    if (
        user is None
        or not user["is_active"]
        or user["role"] != payload.get("role")
    ):
        raise HTTPException(status_code=401, detail="User not found or inactive.")
    return "users", user


def _profile_payload(account) -> dict:
    return {
        "full_name": account.full_name if isinstance(account, AuthUser) else account["full_name"],
        "email": account.email if isinstance(account, AuthUser) else account["email"],
        "phone": account.phone if isinstance(account, AuthUser) else account["phone"],
        "address": account.address if isinstance(account, AuthUser) else account["address"],
        "city": account.city if isinstance(account, AuthUser) else account["city"],
        "state": account.state if isinstance(account, AuthUser) else account["state"],
        "preferred_language": (
            account.preferred_language
            if isinstance(account, AuthUser)
            else account["preferred_language"]
        ),
    }


@router.get("/profile")
def get_profile(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db),
):
    try:
        payload = jwt.decode(
            credentials.credentials,
            get_jwt_secret(),
            algorithms=[JWT_ALGORITHM],
        )
    except jwt.InvalidTokenError as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired token.") from exc

    _, account = _profile_account(db, payload)
    data = _profile_payload(account)
    if not data["full_name"]:
        data["full_name"] = data["email"].split("@", 1)[0]
    return data


@router.put("/profile")
def update_profile(
    data: ProfileUpdate,
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db),
):
    try:
        payload = jwt.decode(
            credentials.credentials,
            get_jwt_secret(),
            algorithms=[JWT_ALGORITHM],
        )
    except jwt.InvalidTokenError as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired token.") from exc

    account_store, account = _profile_account(db, payload)
    user_id = account.id if account_store == "auth_users" else account["id"]
    current_email = account.email if account_store == "auth_users" else account["email"]
    email = str(data.email).strip().lower()

    if email != current_email.lower():
        auth_conflict = (
            db.query(AuthUser)
            .filter(func.lower(AuthUser.email) == email)
            .first()
        )
        legacy_conflict = db.execute(
            text("SELECT id FROM users WHERE LOWER(email) = :email"),
            {"email": email},
        ).first()
        if (
            auth_conflict is not None
            and not (account_store == "auth_users" and auth_conflict.id == user_id)
        ) or (
            legacy_conflict is not None
            and not (account_store == "users" and legacy_conflict[0] == user_id)
        ):
            raise HTTPException(status_code=409, detail="Email is already registered.")

    values = {
        "full_name": data.full_name.strip(),
        "email": email,
        "phone": data.phone.strip(),
        "address": data.address.strip(),
        "city": data.city.strip(),
        "state": data.state.strip(),
        "preferred_language": data.preferred_language.strip(),
    }

    if account_store == "auth_users":
        for field, value in values.items():
            setattr(account, field, value)
    else:
        db.execute(
            text("""
                UPDATE users
                SET full_name = :full_name, email = :email, phone = :phone,
                    address = :address, city = :city, state = :state,
                    preferred_language = :preferred_language
                WHERE id = :user_id
            """),
            {**values, "user_id": user_id},
        )

    db.commit()
    return values
