
from fastapi import APIRouter, Depends
from sqlalchemy import Date, cast, func
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.court_access_request import CourtAccessRequest

router = APIRouter(
    prefix="/admin/analytics",
    tags=["Admin Analytics"],
)


@router.get("/summary")
def get_analytics_summary(db: Session = Depends(get_db)):
    total_requests = (
        db.query(func.count(CourtAccessRequest.id)).scalar() or 0
    )

    pending_requests = (
        db.query(func.count(CourtAccessRequest.id))
        .filter(CourtAccessRequest.status == "pending")
        .scalar()
        or 0
    )

    approved_requests = (
        db.query(func.count(CourtAccessRequest.id))
        .filter(CourtAccessRequest.status == "approved")
        .scalar()
        or 0
    )

    rejected_requests = (
        db.query(func.count(CourtAccessRequest.id))
        .filter(CourtAccessRequest.status == "rejected")
        .scalar()
        or 0
    )

    def percentage(count: int) -> float:
        if total_requests == 0:
            return 0.0

        return round((count / total_requests) * 100, 2)

    return {
        "total_requests": total_requests,
        "pending_requests": pending_requests,
        "approved_requests": approved_requests,
        "rejected_requests": rejected_requests,
        "status_percentages": {
            "pending": percentage(pending_requests),
            "approved": percentage(approved_requests),
            "rejected": percentage(rejected_requests),
        },
    }


@router.get("/daily")
def get_daily_analytics(db: Session = Depends(get_db)):
    request_date = cast(CourtAccessRequest.created_at, Date)

    results = (
        db.query(
            request_date.label("date"),
            func.count(CourtAccessRequest.id).label("total_requests"),
        )
        .group_by(request_date)
        .order_by(request_date)
        .all()
    )

    return [
        {
            "date": str(row.date),
            "total_requests": row.total_requests,
        }
        for row in results
    ]
