import re
import secrets
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.security import Principal, get_current_principal, require_approved_staff
from app.db.database import get_db
from app.models.admin_services import CourtDocument
from app.models.auth_user import AuthUser
from app.models.court_case import CourtCase
from app.services.audit import record_audit

router = APIRouter(prefix="/court", tags=["Court Documents"])

DOCUMENT_DIR = Path(__file__).resolve().parents[3] / "private_storage" / "court_documents"
MAX_DOCUMENT_SIZE = 10 * 1024 * 1024
ALLOWED_NAME = re.compile(r"[\w .()\-]{1,200}\.pdf", re.IGNORECASE)
DOCUMENT_TYPES = {"court_order", "pleading", "evidence", "affidavit", "other"}


def _authorized_case(
    db: Session,
    case_id: int,
    principal: Principal,
) -> CourtCase:
    query = db.query(CourtCase).filter(CourtCase.id == case_id)
    if principal.user.role != "admin":
        if principal.access_request is None:
            raise HTTPException(status_code=403, detail="Approved court access required.")
        query = query.filter(
            CourtCase.court_name == principal.access_request.court_name
        )
    case = query.first()
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    return case


def _document_metadata(db: Session, document: CourtDocument) -> dict:
    uploader = db.get(AuthUser, document.uploaded_by_id)
    return {
        "id": document.id,
        "case_id": document.case_id,
        "filename": document.filename,
        "document_type": document.document_type,
        "content_type": document.content_type,
        "size_bytes": document.size_bytes,
        "uploaded_by": uploader.email if uploader else None,
        "uploaded_at": document.uploaded_at,
    }


@router.post(
    "/cases/{case_id}/documents",
    status_code=status.HTTP_201_CREATED,
)
async def upload_case_document(
    case_id: int,
    file: UploadFile = File(...),
    document_type: str = Form(...),
    db: Session = Depends(get_db),
    principal: Principal = Depends(require_approved_staff),
):
    case = _authorized_case(db, case_id, principal)
    if document_type not in DOCUMENT_TYPES:
        raise HTTPException(status_code=400, detail="Unsupported document type.")
    filename = file.filename or ""
    if (
        filename != Path(filename).name
        or "/" in filename
        or "\\" in filename
        or not ALLOWED_NAME.fullmatch(filename)
    ):
        raise HTTPException(
            status_code=400,
            detail="Use a safe PDF filename containing only letters, numbers, spaces, dots, parentheses, underscores, or hyphens.",
        )

    content = await file.read(MAX_DOCUMENT_SIZE + 1)
    if not content:
        raise HTTPException(status_code=400, detail="The document is empty.")
    if len(content) > MAX_DOCUMENT_SIZE:
        raise HTTPException(status_code=413, detail="Maximum document size is 10 MB.")
    if not content.startswith(b"%PDF-"):
        raise HTTPException(status_code=400, detail="The uploaded file is not a valid PDF.")

    stored_filename = f"{secrets.token_hex(16)}.pdf"
    DOCUMENT_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    stored_path = DOCUMENT_DIR / stored_filename
    with stored_path.open("xb") as stored_file:
        stored_file.write(content)

    document = CourtDocument(
        case_id=case.id,
        filename=filename,
        document_type=document_type,
        stored_filename=stored_filename,
        content_type="application/pdf",
        size_bytes=len(content),
        uploaded_by_id=principal.user.id,
    )
    try:
        db.add(document)
        db.flush()
        record_audit(
            db,
            actor_id=principal.user.id,
            action="court_document_uploaded",
            record_type="court_document",
            record_id=document.id,
            details={"case_id": case.id, "size_bytes": len(content)},
        )
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        stored_path.unlink(missing_ok=True)
        raise
    db.refresh(document)
    return _document_metadata(db, document)


@router.get("/documents")
def list_case_documents(
    case_id: int,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    _authorized_case(db, case_id, principal)
    documents = (
        db.query(CourtDocument)
        .filter(CourtDocument.case_id == case_id)
        .order_by(CourtDocument.uploaded_at.desc())
        .all()
    )
    return [_document_metadata(db, document) for document in documents]


@router.get("/documents/{document_id}/download")
def download_case_document(
    document_id: int,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    document = db.get(CourtDocument, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    _authorized_case(db, document.case_id, principal)
    stored_path = (DOCUMENT_DIR / document.stored_filename).resolve()
    if stored_path.parent != DOCUMENT_DIR.resolve() or not stored_path.is_file():
        raise HTTPException(status_code=404, detail="Document file not found.")
    record_audit(
        db,
        actor_id=principal.user.id,
        action="court_document_downloaded",
        record_type="court_document",
        record_id=document.id,
        details={"case_id": document.case_id},
    )
    db.commit()
    return FileResponse(
        stored_path,
        media_type="application/pdf",
        filename=document.filename,
        headers={"Cache-Control": "no-store"},
    )
