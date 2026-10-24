from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.court_case import CourtCase
from app.schemas.court_case import CourtCaseCreate, CourtCaseResponse

router = APIRouter(prefix="/court/cases", tags=["Court Cases"])


@router.post(
    "",
    response_model=CourtCaseResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_case(
    case_data: CourtCaseCreate,
    db: Session = Depends(get_db),
):
    existing_case = (
        db.query(CourtCase)
        .filter(CourtCase.case_number == case_data.case_number)
        .first()
    )

    if existing_case:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A case with this case number already exists.",
        )

    new_case = CourtCase(**case_data.model_dump())
    db.add(new_case)
    db.commit()
    db.refresh(new_case)

    return new_case


@router.get("", response_model=list[CourtCaseResponse])
def list_cases(
    status_filter: str | None = None,
    search: str | None = None,
    db: Session = Depends(get_db),
):
    query = db.query(CourtCase)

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
):
    case = db.query(CourtCase).filter(CourtCase.id == case_id).first()

    if case is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Case not found.",
        )

    return case