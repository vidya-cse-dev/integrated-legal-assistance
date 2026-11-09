import argparse
import csv
import json
import os
from datetime import date
from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.database import SessionLocal
from app.models.auth_user import AuthUser
from app.models.court_access_request import CourtAccessRequest
from app.models.court_case import CourtCase
from app.models.dataset_upload import DatasetUpload

DEMO_COURT = "NyayaMarga Demo District Court"
DEMO_EMAIL = "demo-court-staff@example.test"
DEMO_DATASET = "nyayamarga_court_demo_analytics_v1.csv"
UPLOAD_DIR = Path(__file__).resolve().parents[3] / "uploads" / "datasets"
CASE_FIELDS = (
    "case_number",
    "title",
    "case_type",
    "court_name",
    "filing_date",
    "decision_date",
    "status",
    "next_hearing_date",
)


def build_demo_cases() -> list[dict[str, str]]:
    return [
        {
            "case_number": "DEMO-KA-2024-001",
            "title": "Synthetic property boundary dispute",
            "case_type": "Civil",
            "court_name": DEMO_COURT,
            "filing_date": "2024-01-15",
            "decision_date": "",
            "status": "pending",
            "next_hearing_date": "2026-12-10",
        },
        {
            "case_number": "DEMO-KA-2024-002",
            "title": "Synthetic contract claim",
            "case_type": "Civil",
            "court_name": DEMO_COURT,
            "filing_date": "2024-03-10",
            "decision_date": "2025-02-14",
            "status": "disposed",
            "next_hearing_date": "",
        },
        {
            "case_number": "DEMO-KA-2024-003",
            "title": "Synthetic consumer complaint",
            "case_type": "Consumer",
            "court_name": DEMO_COURT,
            "filing_date": "2024-06-05",
            "decision_date": "",
            "status": "pending",
            "next_hearing_date": "2026-11-18",
        },
        {
            "case_number": "DEMO-KA-2024-004",
            "title": "Synthetic tenancy petition",
            "case_type": "Civil",
            "court_name": DEMO_COURT,
            "filing_date": "2024-09-20",
            "decision_date": "2025-08-01",
            "status": "disposed",
            "next_hearing_date": "",
        },
        {
            "case_number": "DEMO-KA-2025-001",
            "title": "Synthetic service appeal",
            "case_type": "Appeal",
            "court_name": DEMO_COURT,
            "filing_date": "2025-01-11",
            "decision_date": "",
            "status": "pending",
            "next_hearing_date": "2026-12-22",
        },
        {
            "case_number": "DEMO-KA-2025-002",
            "title": "Synthetic criminal matter",
            "case_type": "Criminal",
            "court_name": DEMO_COURT,
            "filing_date": "2025-05-04",
            "decision_date": "2026-02-20",
            "status": "disposed",
            "next_hearing_date": "",
        },
    ]


def build_demo_dataset_cases() -> list[dict[str, str]]:
    return [
        *build_demo_cases()[:2],
        {
            "case_number": "DEMO-UP-2025-001",
            "title": "Synthetic municipal permit appeal",
            "case_type": "Appeal",
            "court_name": DEMO_COURT,
            "filing_date": "2025-02-02",
            "decision_date": "",
            "status": "pending",
            "next_hearing_date": "2026-12-05",
        },
        {
            "case_number": "DEMO-UP-2025-002",
            "title": "Synthetic workplace dispute",
            "case_type": "Labour",
            "court_name": DEMO_COURT,
            "filing_date": "2025-03-19",
            "decision_date": "2026-03-01",
            "status": "disposed",
            "next_hearing_date": "",
        },
        {
            "case_number": "DEMO-UP-2025-003",
            "title": "Synthetic maintenance petition",
            "case_type": "Family",
            "court_name": DEMO_COURT,
            "filing_date": "2025-07-14",
            "decision_date": "",
            "status": "pending",
            "next_hearing_date": "2026-12-28",
        },
        {
            "case_number": "DEMO-UP-2025-004",
            "title": "Synthetic property appeal",
            "case_type": "Civil",
            "court_name": DEMO_COURT,
            "filing_date": "2025-10-08",
            "decision_date": "2026-05-22",
            "status": "disposed",
            "next_hearing_date": "",
        },
    ]


def _ensure_demo_account(db: Session, password: str) -> bool:
    access_request = (
        db.query(CourtAccessRequest)
        .filter(CourtAccessRequest.email == DEMO_EMAIL)
        .first()
    )
    if access_request is None:
        access_request = CourtAccessRequest(
            court_name=DEMO_COURT,
            court_type="District Court",
            designation="Demo court staff",
            email=DEMO_EMAIL,
            contact_person="NyayaMarga Demo Staff",
            address="Synthetic demo record",
            status="approved",
        )
        db.add(access_request)
        db.flush()
    elif access_request.court_name != DEMO_COURT or access_request.status != "approved":
        raise ValueError("The existing demo registration is not an approved demo court.")

    user = db.query(AuthUser).filter(AuthUser.email == DEMO_EMAIL).first()
    if user is None:
        user = AuthUser(
            email=DEMO_EMAIL,
            password_hash=hash_password(password),
            role="court_staff",
            access_request_id=access_request.id,
        )
        db.add(user)
    elif (
        user.role != "court_staff"
        or user.access_request_id != access_request.id
        or not user.is_active
    ):
        raise ValueError("The existing demo account conflicts with the expected staff role.")
    return user is None


def _write_demo_dataset(db: Session, cases: list[dict[str, str]]) -> bool:
    existing = (
        db.query(DatasetUpload)
        .filter(
            DatasetUpload.uploaded_by == DEMO_EMAIL,
            DatasetUpload.filename == DEMO_DATASET,
        )
        .first()
    )
    path = UPLOAD_DIR / DEMO_DATASET
    if existing is not None:
        if not path.is_file():
            raise FileNotFoundError("The existing demo dataset record has no CSV file.")
        return False
    if path.exists():
        raise FileExistsError(f"Refusing to overwrite existing file: {path.name}")

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=CASE_FIELDS)
        writer.writeheader()
        writer.writerows(cases)

    report = {
        "total_rows": len(cases),
        "valid_rows": len(cases),
        "invalid_rows": 0,
        "columns": list(CASE_FIELDS),
        "canonical_filename": DEMO_DATASET,
        "outcome": "synthetic_demo",
    }
    uploader = db.query(AuthUser).filter(AuthUser.email == DEMO_EMAIL).one()
    db.add(DatasetUpload(
        filename=DEMO_DATASET,
        stored_filename=DEMO_DATASET,
        uploaded_by=DEMO_EMAIL,
        uploaded_by_id=uploader.id,
        source_type="court_cases",
        processing_status="approved",
        validation_status="valid",
        approval_status="approved",
        validation_report=json.dumps(report, separators=(",", ":")),
        review_notes="Synthetic demo data; not a court record.",
    ))
    return True


def seed_demo_data(db: Session, password: str) -> dict[str, int]:
    account_created = _ensure_demo_account(db, password)
    cases = build_demo_cases()
    added_cases = 0
    for row in cases:
        existing = db.query(CourtCase).filter(
            CourtCase.case_number == row["case_number"]
        ).first()
        if existing is not None:
            if existing.court_name != DEMO_COURT:
                raise ValueError(f"Case number {row['case_number']} belongs to another court.")
            continue
        db.add(CourtCase(
            **{
                **row,
                "filing_date": date.fromisoformat(row["filing_date"]),
                "decision_date": date.fromisoformat(row["decision_date"]) if row["decision_date"] else None,
                "next_hearing_date": date.fromisoformat(row["next_hearing_date"]) if row["next_hearing_date"] else None,
                "description": "SYNTHETIC DEMO DATA — not a real case or court record.",
            }
        ))
        added_cases += 1
    dataset_added = _write_demo_dataset(db, build_demo_dataset_cases())
    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        if dataset_added:
            demo_path = UPLOAD_DIR / DEMO_DATASET
            if demo_path.is_file():
                demo_path.unlink()
        raise
    return {
        "cases_added": added_cases,
        "dataset_added": int(dataset_added),
        "account_created": int(account_created),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed synthetic NyayaMarga Court demo data.")
    parser.add_argument("--apply", action="store_true", help="Write demo data; dry-run is the default.")
    args = parser.parse_args()
    if not args.apply:
        print(
            f"Dry run only. Would create {len(build_demo_cases())} synthetic manual cases "
            f"and {len(build_demo_dataset_cases())} uploaded rows."
        )
        print("No database connection or file writes were made.")
        return

    database_name = os.getenv("DB_NAME", "")
    if (
        os.getenv("NYAYAMARGA_ALLOW_DEMO_SEED") != "1"
        or "demo" not in database_name.casefold()
    ):
        raise SystemExit(
            "Refusing to seed: set NYAYAMARGA_ALLOW_DEMO_SEED=1 and use a database "
            "whose DB_NAME contains 'demo'."
        )
    password = os.getenv("NYAYAMARGA_DEMO_STAFF_PASSWORD", "")
    if len(password) < 14:
        raise SystemExit(
            "Set NYAYAMARGA_DEMO_STAFF_PASSWORD to a password of at least 14 characters."
        )

    with SessionLocal() as db:
        try:
            result = seed_demo_data(db, password)
        except Exception:
            db.rollback()
            raise
    print(
        f"Demo seed complete in database {database_name}: "
        f"{result['cases_added']} cases added; dataset added={bool(result['dataset_added'])}."
    )
    print(f"Demo staff login: {DEMO_EMAIL} (password supplied only through the environment).")


if __name__ == "__main__":
    main()
