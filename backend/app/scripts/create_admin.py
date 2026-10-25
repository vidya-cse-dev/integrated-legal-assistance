from getpass import getpass
import os

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.database import SessionLocal
from app.models.auth_user import AuthUser
from app.services.audit import record_audit


def main() -> None:
    if os.getenv("APP_ENV", "").strip().lower() != "development":
        raise SystemExit(
            "Administrator bootstrap is development-only. Set APP_ENV=development "
            "and use a development database."
        )

    try:
        email = TypeAdapter(EmailStr).validate_python(
            input("Administrator email: ").strip()
        ).lower()
    except ValidationError as exc:
        raise SystemExit("Enter a valid administrator email address.") from exc
    password = getpass("Administrator password (minimum 12 characters): ")
    confirmation = getpass("Confirm password: ")
    if not 12 <= len(password) <= 256:
        raise SystemExit("Password must contain between 12 and 256 characters.")
    if password != confirmation:
        raise SystemExit("Passwords do not match.")
    if len(os.getenv("AUTH_TOKEN_SECRET", "").encode("utf-8")) < 32:
        raise SystemExit("Configure AUTH_TOKEN_SECRET with at least 32 random bytes.")

    db: Session = SessionLocal()
    try:
        existing = db.query(AuthUser).filter(AuthUser.email == email).first()
        if existing is not None:
            raise SystemExit("An account already exists for that email.")
        administrator = AuthUser(
            email=email,
            password_hash=hash_password(password),
            role="admin",
        )
        db.add(administrator)
        db.flush()
        record_audit(
            db,
            actor_id=administrator.id,
            action="administrator_account_bootstrapped",
            record_type="auth_user",
            record_id=administrator.id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
    print("Administrator account created.")


if __name__ == "__main__":
    main()
