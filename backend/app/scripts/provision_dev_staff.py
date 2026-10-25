import argparse
import os
from getpass import getpass

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.database import SessionLocal
from app.models.auth_user import AuthUser
from app.models.court_access_request import CourtAccessRequest
from app.services.audit import record_audit


def main() -> None:
    if os.getenv("APP_ENV", "").strip().lower() != "development":
        raise SystemExit(
            "This command is development-only. Set APP_ENV=development in the "
            "backend environment and use a development database."
        )

    parser = argparse.ArgumentParser(
        description="Provision staff credentials for an already-approved court request."
    )
    parser.add_argument(
        "--access-request-id",
        type=int,
        required=True,
        help="ID of an existing approved court access request",
    )
    args = parser.parse_args()

    db: Session = SessionLocal()
    try:
        access_request = db.get(CourtAccessRequest, args.access_request_id)
        if access_request is None:
            raise SystemExit("Court access request was not found.")
        if access_request.status != "approved":
            raise SystemExit(
                "Request is not approved. An administrator must review it first."
            )

        email = access_request.email.strip().lower()
        user = (
            db.query(AuthUser)
            .filter(AuthUser.access_request_id == access_request.id)
            .first()
        )
        if user is not None:
            if user.email.lower() == email and user.role == "court_staff":
                if not user.is_active:
                    raise SystemExit(
                        "The linked staff account is inactive. Ask an administrator "
                        "to review it."
                    )
                print("Approved court staff account already exists; it was reused.")
                return
            raise SystemExit(
                "This request is already linked to a different account. "
                "Ask an administrator to review it."
            )

        conflicting_user = (
            db.query(AuthUser)
            .filter(func.lower(AuthUser.email) == email)
            .first()
        )
        if conflicting_user is not None:
            raise SystemExit(
                "This email is already associated with another account."
            )

        password = getpass("Court staff password (minimum 12 characters): ")
        confirmation = getpass("Confirm password: ")
        if not 12 <= len(password) <= 256:
            raise SystemExit("Password must contain between 12 and 256 characters.")
        if password != confirmation:
            raise SystemExit("Passwords do not match.")

        user = AuthUser(
            email=email,
            password_hash=hash_password(password),
            role="court_staff",
            access_request_id=access_request.id,
        )
        db.add(user)
        db.flush()
        record_audit(
            db,
            actor_id=None,
            action="development_staff_account_provisioned",
            record_type="auth_user",
            record_id=user.id,
            details={"access_request_id": access_request.id},
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise SystemExit(
            "Account could not be provisioned because a conflicting account exists."
        ) from exc
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

    print("Approved development court staff account provisioned.")


if __name__ == "__main__":
    main()
