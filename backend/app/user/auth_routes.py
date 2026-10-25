
import os
from datetime import datetime, timedelta, timezone

import jwt
from pwdlib import PasswordHash
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.database import get_db

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])

password_hash = PasswordHash.recommended()
bearer_scheme = HTTPBearer()

JWT_SECRET = os.getenv("JWT_SECRET") or os.getenv("AUTH_TOKEN_SECRET")
JWT_ALGORITHM = "HS256"
TOKEN_MINUTES = 60


def get_jwt_secret() -> str:
    if not JWT_SECRET:
        raise RuntimeError("Set JWT_SECRET or AUTH_TOKEN_SECRET in your root .env file.")
    return JWT_SECRET


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    role: str = "public_user"


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


def create_token(user_id: int, role: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "role": role,
        "iat": now,
        "exp": now + timedelta(minutes=TOKEN_MINUTES),
    }
    return jwt.encode(payload, get_jwt_secret(), algorithm=JWT_ALGORITHM)


@router.post("/register", status_code=201)
def register(data: RegisterRequest, db: Session = Depends(get_db)):
    # Public self-registration must not grant privileged roles.
    if data.role != "public_user":
        raise HTTPException(
            status_code=403,
            detail="Self-registration is only available for public users.",
        )

    email = str(data.email).lower()
    existing = db.execute(
        text("SELECT id FROM users WHERE email = :email"),
        {"email": email},
    ).first()

    if existing:
        raise HTTPException(status_code=409, detail="Email is already registered.")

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
def login(data: LoginRequest, db: Session = Depends(get_db)):
    email = str(data.email).lower()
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
