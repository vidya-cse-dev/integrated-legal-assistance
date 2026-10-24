
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.court_access_request import CourtAccessRequest
from app.schemas.court_access import (
    CourtAccessRequestResponse,
    CourtAccessRequestReview,
)

router = APIRouter(prefix="/admin", tags=["Admin"])


@router.get(
    "/access-requests",
    response_model=list[CourtAccessRequestResponse],
)
def list_access_requests(
    status_filter: str | None = None,
    db: Session = Depends(get_db),
):
    query = db.query(CourtAccessRequest)

    if status_filter is not None:
        if status_filter not in {"pending", "approved", "rejected"}:
            raise HTTPException(
                status_code=400,
                detail="Invalid status filter",
            )
        query = query.filter(CourtAccessRequest.status == status_filter)

    return query.order_by(CourtAccessRequest.created_at.desc()).all()


@router.patch(
    "/access-requests/{request_id}",
    response_model=CourtAccessRequestResponse,
)
def review_access_request(
    request_id: int,
    review: CourtAccessRequestReview,
    db: Session = Depends(get_db),
):
    access_request = db.get(CourtAccessRequest, request_id)

    if access_request is None:
        raise HTTPException(
            status_code=404,
            detail="Court access request not found",
        )

    if access_request.status != "pending":
        raise HTTPException(
            status_code=409,
            detail="This request has already been reviewed",
        )

    access_request.status = review.status
    access_request.review_notes = review.review_notes
    access_request.reviewed_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(access_request)

    return access_request

