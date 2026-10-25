
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.core.security import Principal, require_admin
from app.models.auth_user import AuthUser
from app.models.court_access_request import CourtAccessRequest
from app.services.audit import record_audit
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
    _admin: Principal = Depends(require_admin),
):
    query = db.query(CourtAccessRequest)

    if status_filter is not None:
        if status_filter not in {"pending", "approved", "rejected"}:
            raise HTTPException(
                status_code=400,
                detail="Invalid status filter",
            )
        query = query.filter(CourtAccessRequest.status == status_filter)

    requests = query.order_by(CourtAccessRequest.created_at.desc()).all()
    request_ids = [item.id for item in requests]
    linked_request_ids = set()
    if request_ids:
        linked_request_ids = {
            request_id
            for (request_id,) in db.query(AuthUser.access_request_id)
            .filter(AuthUser.access_request_id.in_(request_ids))
            .all()
        }
    return [
        CourtAccessRequestResponse.model_validate(item).model_copy(
            update={"has_account": item.id in linked_request_ids}
        )
        for item in requests
    ]


@router.patch(
    "/access-requests/{request_id}",
    response_model=CourtAccessRequestResponse,
)
def review_access_request(
    request_id: int,
    review: CourtAccessRequestReview,
    db: Session = Depends(get_db),
    _admin: Principal = Depends(require_admin),
):
    access_request = (
        db.query(CourtAccessRequest)
        .filter(CourtAccessRequest.id == request_id)
        .with_for_update()
        .first()
    )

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

    record_audit(
        db,
        actor_id=_admin.user.id,
        action=f"court_registration_{review.status}",
        record_type="court_access_request",
        record_id=access_request.id,
        details={"status": review.status},
    )
    db.commit()
    db.refresh(access_request)

    return access_request
