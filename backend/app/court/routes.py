
from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.court_access_request import CourtAccessRequest
from app.schemas.court_access import (
    CourtAccessRequestCreate,
    CourtAccessRequestResponse,
)

router = APIRouter(prefix="/court", tags=["Court"])


@router.post(
    "/access-requests",
    response_model=CourtAccessRequestResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_access_request(
    request: CourtAccessRequestCreate,
    db: Session = Depends(get_db),
):
    access_request = CourtAccessRequest(
        court_name=request.court_name,
        court_type=request.court_type,
        email=request.email,
        contact_person=request.contact_person,
        address=request.address,
    )

    db.add(access_request)
    db.commit()
    db.refresh(access_request)

    return access_request
