from fastapi import APIRouter

router = APIRouter(
    prefix="/api/v1/lawyer",
    tags=["Lawyer"]
)


@router.get("/health")
def lawyer_health():
    return {"status": "Lawyer API is running"}