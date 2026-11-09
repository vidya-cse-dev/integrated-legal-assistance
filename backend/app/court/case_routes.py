from datetime import date

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import Principal, require_approved_staff
from app.db.database import get_db
from app.models.court_case import CourtCase
from app.schemas.court_case import CourtCaseCreate, CourtCaseResponse
from app.services.audit import record_audit

router = APIRouter(prefix="/court/cases", tags=["Court Cases"])


@router.post(
    "",
    response_model=CourtCaseResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_case(
    case_data: CourtCaseCreate,
    db: Session = Depends(get_db),
    principal: Principal = Depends(require_approved_staff),
):
    if (
        principal.access_request is None
        or case_data.court_name.strip().casefold()
        != principal.access_request.court_name.strip().casefold()
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Court staff may create cases only for their approved court.",
        )

    case_number = case_data.case_number.strip()
    existing_case = (
        db.query(CourtCase)
        .filter(CourtCase.case_number == case_number)
        .first()
    )

    if existing_case:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A case with this case number already exists.",
        )

    case_values = case_data.model_dump()
    case_values["case_number"] = case_number
    new_case = CourtCase(**case_values)
    db.add(new_case)
    try:
        db.flush()
        record_audit(
            db,
            actor_id=principal.user.id,
            action="court_case_created",
            record_type="court_case",
            record_id=new_case.id,
            details={"case_number": new_case.case_number},
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if db.query(CourtCase).filter(CourtCase.case_number == case_number).first():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A case with this case number already exists.",
            ) from exc
        raise
    db.refresh(new_case)

    return new_case


@router.post("/{case_id}/close", response_model=CourtCaseResponse)
def close_case(
    case_id: int,
    db: Session = Depends(get_db),
    principal: Principal = Depends(require_approved_staff),
):
    query = db.query(CourtCase).filter(CourtCase.id == case_id)
    if principal.access_request is not None:
        query = query.filter(
            CourtCase.court_name == principal.access_request.court_name
        )
    case = query.first()
    if case is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Case not found.",
        )
    if case.status == "disposed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This case is already closed.",
        )
    decision_date = date.today()
    if decision_date < case.filing_date:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A case cannot be closed before its filing date.",
        )

    previous_status = case.status
    case.status = "disposed"
    case.decision_date = decision_date
    case.next_hearing_date = None
    record_audit(
        db,
        actor_id=principal.user.id,
        action="court_case_closed",
        record_type="court_case",
        record_id=case.id,
        details={
            "case_number": case.case_number,
            "previous_status": previous_status,
            "new_status": case.status,
            "decision_date": case.decision_date.isoformat(),
        },
    )
    db.commit()
    db.refresh(case)
    return case


@router.get("", response_model=list[CourtCaseResponse])
def list_cases(
    status_filter: str | None = None,
    search: str | None = None,
    db: Session = Depends(get_db),
    principal: Principal = Depends(require_approved_staff),
):
    query = db.query(CourtCase)
    if principal.access_request is not None:
        query = query.filter(
            CourtCase.court_name == principal.access_request.court_name
        )

    if status_filter:
        query = query.filter(CourtCase.status == status_filter)

    if search:
        term = f"%{search.strip()}%"
        query = query.filter(
            CourtCase.case_number.ilike(term)
            | CourtCase.title.ilike(term)
            | CourtCase.court_name.ilike(term)
        )

    return query.order_by(CourtCase.created_at.desc()).all()


@router.get("/{case_id}", response_model=CourtCaseResponse)
def get_case(
    case_id: int,
    db: Session = Depends(get_db),
    principal: Principal = Depends(require_approved_staff),
):
    query = db.query(CourtCase).filter(CourtCase.id == case_id)
    if principal.access_request is not None:
        query = query.filter(
            CourtCase.court_name == principal.access_request.court_name
        )
    case = query.first()

    if case is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Case not found.",
        )

    return case