
import jwt
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.auth_user import AuthUser
from app.user.auth_routes import JWT_ALGORITHM, bearer_scheme, get_jwt_secret
from app.user.legal_query_classifier import _match_legal_keyword

router = APIRouter(
    prefix="/api/v1/legal-queries",
    tags=["Legal Queries"],
)


def _decode_user_identity(
    credentials: HTTPAuthorizationCredentials,
) -> tuple[int, str, str | None]:
    try:
        payload = jwt.decode(
            credentials.credentials,
            get_jwt_secret(),
            algorithms=[JWT_ALGORITHM],
        )
        user_id = int(payload["sub"])
    except (jwt.InvalidTokenError, KeyError, TypeError, ValueError):
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token.",
        )
    account_source = payload.get("account_source", "users")
    if account_source not in {"users", "auth_users"}:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token.",
        )
    return user_id, account_source, payload.get("role")


def get_current_user_id(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
) -> int:
    user_id, _, _ = _decode_user_identity(credentials)
    return user_id


@router.get("/my")
def get_my_legal_queries(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db),
):
    user_id, account_source, role = _decode_user_identity(credentials)
    if role != "public_user":
        raise HTTPException(
            status_code=403,
            detail="Only public users can access legal question history.",
        )
    if account_source == "users":
        active_user = db.execute(
            text("""
                SELECT id FROM users
                WHERE id = :user_id
                  AND role = 'public_user'
                  AND is_active = 1
            """),
            {"user_id": user_id},
        ).first()
    else:
        auth_user = db.get(AuthUser, user_id)
        active_user = (
            auth_user
            if auth_user is not None
            and auth_user.is_active
            and auth_user.role == "public_user"
            else None
        )
    if active_user is None:
        raise HTTPException(
            status_code=401,
            detail="User not found or inactive.",
        )

    owner_column = "user_id" if account_source == "users" else "auth_user_id"
    queries = db.execute(
        text(f"""
            SELECT id, question, answer, category, status, created_at
            FROM legal_queries
            WHERE {owner_column} = :user_id
            ORDER BY created_at DESC
        """),
        {"user_id": user_id},
    ).mappings().all()

    history = []
    for query in queries:
        record = dict(query)
        keyword_match = _match_legal_keyword(record["question"])
        record["matched_keyword"] = (
            keyword_match[1]
            if keyword_match and keyword_match[0] == record["category"]
            else None
        )
        history.append(record)

    return {"queries": history}
