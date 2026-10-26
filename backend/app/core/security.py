import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from dataclasses import dataclass

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pwdlib import PasswordHash
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.auth_user import AuthUser
from app.models.court_access_request import CourtAccessRequest

TOKEN_LIFETIME_SECONDS = 60 * 60
PASSWORD_ITERATIONS = 600_000
bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class Principal:
    user: AuthUser
    access_request: CourtAccessRequest | None


def _secret() -> bytes:
    secret = os.getenv("AUTH_TOKEN_SECRET", "")
    if len(secret.encode("utf-8")) < 32:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication is not configured.",
        )
    return secret.encode("utf-8")


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, PASSWORD_ITERATIONS
    )
    return "$".join(
        (
            "pbkdf2_sha256",
            str(PASSWORD_ITERATIONS),
            base64.urlsafe_b64encode(salt).decode("ascii"),
            base64.urlsafe_b64encode(digest).decode("ascii"),
        )
    )


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algorithm, iterations, encoded_salt, encoded_digest = stored_hash.split("$")
    except (ValueError, TypeError):
        algorithm = ""

    if algorithm == "pbkdf2_sha256":
        try:
            expected = base64.urlsafe_b64decode(encoded_digest.encode("ascii"))
            actual = hashlib.pbkdf2_hmac(
                "sha256",
                password.encode("utf-8"),
                base64.urlsafe_b64decode(encoded_salt.encode("ascii")),
                int(iterations),
            )
            return hmac.compare_digest(actual, expected)
        except (ValueError, TypeError):
            return False

    try:
        return PasswordHash.recommended().verify(password, stored_hash)
    except (ValueError, TypeError):
        return False


def create_access_token(user: AuthUser) -> str:
    now = int(time.time())
    payload = json.dumps(
        {
            "sub": user.id,
            "role": user.role,
            "iat": now,
            "exp": now + TOKEN_LIFETIME_SECONDS,
        },
        separators=(",", ":"),
    ).encode("utf-8")
    encoded_payload = base64.urlsafe_b64encode(payload).rstrip(b"=")
    signature = hmac.new(_secret(), encoded_payload, hashlib.sha256).digest()
    encoded_signature = base64.urlsafe_b64encode(signature).rstrip(b"=")
    return f"{encoded_payload.decode('ascii')}.{encoded_signature.decode('ascii')}"


def _decode_token(token: str) -> dict:
    try:
        encoded_payload, encoded_signature = token.encode("ascii").split(b".")
        expected = hmac.new(_secret(), encoded_payload, hashlib.sha256).digest()
        supplied = base64.urlsafe_b64decode(
            encoded_signature + b"=" * (-len(encoded_signature) % 4)
        )
        if not hmac.compare_digest(expected, supplied):
            raise ValueError("Invalid signature")
        payload = base64.urlsafe_b64decode(
            encoded_payload + b"=" * (-len(encoded_payload) % 4)
        )
        claims = json.loads(payload)
        if (
            not isinstance(claims, dict)
            or not isinstance(claims.get("exp"), int)
            or claims["exp"] <= int(time.time())
            or not isinstance(claims.get("sub"), int)
        ):
            raise ValueError("Invalid or expired claims")
        return claims
    except (ValueError, TypeError, UnicodeError, json.JSONDecodeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


def get_current_principal(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> Principal:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    claims = _decode_token(credentials.credentials)
    user = db.get(AuthUser, claims["sub"])
    if user is None or not user.is_active or user.role != claims.get("role"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or inactive account.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    access_request = (
        db.get(CourtAccessRequest, user.access_request_id)
        if user.access_request_id is not None
        else None
    )
    if user.role == "court_staff" and (
        access_request is None or access_request.status != "approved"
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="An approved court registration is required.",
        )
    return Principal(user=user, access_request=access_request)


def require_admin(
    principal: Principal = Depends(get_current_principal),
) -> Principal:
    if principal.user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access required.",
        )
    return principal


def require_approved_staff(
    principal: Principal = Depends(get_current_principal),
) -> Principal:
    if principal.user.role != "court_staff":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Approved court staff access required.",
        )
    return principal


def require_public_user(
    principal: Principal = Depends(get_current_principal),
) -> Principal:
    if principal.user.role != "public_user":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Public user access required.",
        )
    return principal


def require_lawyer(
    principal: Principal = Depends(get_current_principal),
) -> Principal:
    if principal.user.role != "lawyer":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Lawyer access required.",
        )
    return principal
