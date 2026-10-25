
from fastapi import APIRouter
from app.db.database import get_db
from app.user.auth_routes import router as auth_router

router = APIRouter(
    prefix="/api/v1/user",
    tags=["User"],
)


@router.get("/test")
def test_user_module():
    return {
        "message": "User module is working"
    }
