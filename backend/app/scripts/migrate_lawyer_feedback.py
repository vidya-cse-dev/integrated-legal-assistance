from __future__ import annotations

from sqlalchemy import CheckConstraint, Connection, Engine, UniqueConstraint, inspect, text

from app.db.database import Base, engine
from app.models.admin_services import (
    AuditLog,
    CourtDocument,
    SupportTicket,
    TicketInternalNote,
    TicketStatusHistory,
)
from app.models.auth_user import AuthUser, StaffInvite
from app.models.court_access_request import CourtAccessRequest
from app.models.court_case import CourtCase
from app.models.dataset_upload import DatasetUpload
from app.models.lawyer_feedback import LawyerFeedback
from app.models.uploaded_case_status import UploadedCaseStatus

_REGISTERED_MODELS = (
    AuditLog,
    AuthUser,
    CourtAccessRequest,
    CourtCase,
    CourtDocument,
    DatasetUpload,
    LawyerFeedback,
    StaffInvite,
    SupportTicket,
    TicketInternalNote,
    TicketStatusHistory,
    UploadedCaseStatus,
)
_REQUIRED_MODEL_TABLES = frozenset(
    model.__tablename__ for model in _REGISTERED_MODELS
)
_LAWYER_FEEDBACK_TABLE = LawyerFeedback.__table__
_MIGRATION_LOCK_NAME = "nyayamarga_lawyer_feedback_migration"
_MIGRATION_LOCK_TIMEOUT_SECONDS = 60


def _missing_model_tables(connection: Connection) -> set[str]:
    existing_tables = set(inspect(connection).get_table_names())
    return _REQUIRED_MODEL_TABLES.difference(existing_tables)


def _normalize_sql(value: str) -> str:
    return "".join(
        character
        for character in value.casefold()
        if character.isalnum() or character in "<>=!"
    )


def _validate_lawyer_feedback_schema(connection: Connection) -> None:
    inspector = inspect(connection)
    expected_columns = {
        column.name: column for column in _LAWYER_FEEDBACK_TABLE.columns
    }
    actual_columns = {
        column["name"]: column
        for column in inspector.get_columns(_LAWYER_FEEDBACK_TABLE.name)
    }
    if set(actual_columns) != set(expected_columns):
        raise RuntimeError(
            "lawyer_feedback exists but its columns do not match the SQLAlchemy model."
        )

    expected_primary_key = tuple(
        column.name for column in _LAWYER_FEEDBACK_TABLE.primary_key.columns
    )
    actual_primary_key = tuple(
        inspector.get_pk_constraint(_LAWYER_FEEDBACK_TABLE.name).get(
            "constrained_columns"
        )
        or ()
    )
    if actual_primary_key != expected_primary_key:
        raise RuntimeError(
            "lawyer_feedback primary key does not match the SQLAlchemy model."
        )

    for name, expected in expected_columns.items():
        actual = actual_columns[name]
        if (
            not isinstance(actual["type"], type(expected.type))
            or actual["nullable"] != expected.nullable
        ):
            raise RuntimeError(
                f"lawyer_feedback.{name} does not match the SQLAlchemy model."
            )
        expected_default = (
            str(expected.server_default.arg)
            if expected.server_default is not None
            else None
        )
        if actual.get("default") != expected_default:
            raise RuntimeError(
                f"lawyer_feedback.{name} has a different server default than the model."
            )

    expected_indexes = {
        index.name: tuple(column.name for column in index.columns)
        for index in _LAWYER_FEEDBACK_TABLE.indexes
    }
    actual_indexes = {
        index["name"]: tuple(index["column_names"])
        for index in inspector.get_indexes(_LAWYER_FEEDBACK_TABLE.name)
        if not index.get("unique", False)
    }
    if actual_indexes != expected_indexes:
        raise RuntimeError(
            "lawyer_feedback indexes do not match the SQLAlchemy model."
        )

    expected_unique_constraints = {
        constraint.name: tuple(column.name for column in constraint.columns)
        for constraint in _LAWYER_FEEDBACK_TABLE.constraints
        if isinstance(constraint, UniqueConstraint)
    }
    actual_unique_constraints = {
        constraint["name"]: tuple(constraint["column_names"])
        for constraint in inspector.get_unique_constraints(
            _LAWYER_FEEDBACK_TABLE.name
        )
    }
    if actual_unique_constraints != expected_unique_constraints:
        raise RuntimeError(
            "lawyer_feedback unique constraints do not match the SQLAlchemy model."
        )

    expected_checks = {
        constraint.name: _normalize_sql(str(constraint.sqltext))
        for constraint in _LAWYER_FEEDBACK_TABLE.constraints
        if isinstance(constraint, CheckConstraint)
    }
    actual_checks = {
        constraint["name"]: _normalize_sql(constraint["sqltext"])
        for constraint in inspector.get_check_constraints(
            _LAWYER_FEEDBACK_TABLE.name
        )
    }
    if actual_checks != expected_checks:
        raise RuntimeError(
            "lawyer_feedback check constraints do not match the SQLAlchemy model."
        )


def _migrate(connection: Connection) -> bool:
    missing_before = _missing_model_tables(connection)
    unexpected_missing = missing_before.difference({_LAWYER_FEEDBACK_TABLE.name})
    if unexpected_missing:
        missing_names = ", ".join(sorted(unexpected_missing))
        raise RuntimeError(
            "Required SQLAlchemy model tables are missing; this migration only "
            f"creates lawyer_feedback: {missing_names}"
        )

    created = _LAWYER_FEEDBACK_TABLE.name in missing_before
    if created:
        _LAWYER_FEEDBACK_TABLE.create(connection, checkfirst=False)

    _validate_lawyer_feedback_schema(connection)

    missing_after = _missing_model_tables(connection)
    if missing_after:
        missing_names = ", ".join(sorted(missing_after))
        raise RuntimeError(
            f"Required SQLAlchemy model tables remain missing: {missing_names}"
        )
    return created


def migrate_lawyer_feedback(bind: Engine | Connection = engine) -> bool:
    if isinstance(bind, Engine):
        with bind.connect() as connection:
            return _migrate_with_lock(connection)
    return _migrate_with_lock(bind)


def _migrate_with_lock(connection: Connection) -> bool:
    lock_acquired = False
    try:
        if connection.dialect.name == "mysql":
            acquired = connection.execute(
                text("SELECT GET_LOCK(:lock_name, :timeout)"),
                {
                    "lock_name": _MIGRATION_LOCK_NAME,
                    "timeout": _MIGRATION_LOCK_TIMEOUT_SECONDS,
                },
            ).scalar_one()
            if acquired != 1:
                raise RuntimeError(
                    "Could not acquire the MySQL lawyer_feedback migration lock."
                )
            lock_acquired = True
        created = _migrate(connection)
        if connection.in_transaction():
            connection.commit()
        return created
    finally:
        if lock_acquired:
            if connection.in_transaction():
                connection.rollback()
            connection.execute(
                text("SELECT RELEASE_LOCK(:lock_name)"),
                {"lock_name": _MIGRATION_LOCK_NAME},
            )
            connection.commit()


def main() -> None:
    created = migrate_lawyer_feedback()
    message = "Created" if created else "Verified existing"
    print(f"{message} lawyer_feedback table and required model tables.")


if __name__ == "__main__":
    main()
