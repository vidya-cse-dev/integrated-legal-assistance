
from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.user.auth_routes import bearer_scheme, get_jwt_secret, JWT_ALGORITHM
from fastapi.security import HTTPAuthorizationCredentials
import jwt
from fastapi import HTTPException

router = APIRouter(
    prefix="/api/v1/legal-queries",
    tags=["Legal Queries"],
)


def get_current_user_id(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
) -> int:
    token = credentials.credentials
    try:
        payload = jwt.decode(
            token,
            get_jwt_secret(),
            algorithms=[JWT_ALGORITHM],
        )
        return int(payload["sub"])
    except (jwt.InvalidTokenError, KeyError, TypeError, ValueError):
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token.",
        )


@router.get("/my")
def get_my_legal_queries(
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    queries = db.execute(
        text("""
            SELECT id, question, category, status, created_at
            FROM legal_queries
            WHERE user_id = :user_id
            ORDER BY created_at DESC
        """),
        {"user_id": user_id},
    ).mappings().all()

    return {"queries": [dict(query) for query in queries]}
