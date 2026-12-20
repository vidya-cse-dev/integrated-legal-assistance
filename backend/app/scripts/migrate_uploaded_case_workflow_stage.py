from __future__ import annotations

from sqlalchemy import Connection, Engine, String, inspect, text

from app.db.database import engine
from app.models.uploaded_case_status import UploadedCaseStatus

_TABLE = UploadedCaseStatus.__table__
_COLUMN = _TABLE.c.workflow_stage
_MIGRATION_LOCK_NAME = "nyayamarga_uploaded_case_workflow_stage_migration"
_MIGRATION_LOCK_TIMEOUT_SECONDS = 60


def _validate_workflow_stage_column(connection: Connection) -> None:
    columns = {
        column["name"]: column for column in inspect(connection).get_columns(_TABLE.name)
    }
    actual = columns.get(_COLUMN.name)
    if actual is None:
        raise RuntimeError("uploaded_case_statuses.workflow_stage was not created.")

    default = actual.get("default")
    if not isinstance(actual["type"], String) or (
        actual["type"].length != _COLUMN.type.length
    ):
        raise RuntimeError(
            "uploaded_case_statuses.workflow_stage must be VARCHAR(20)."
        )
    if actual["nullable"] or default is None or str(default).strip("'\"") != "pending":
        raise RuntimeError(
            "uploaded_case_statuses.workflow_stage must be NOT NULL DEFAULT 'pending'."
        )


def _migrate(connection: Connection) -> bool:
    inspector = inspect(connection)
    if not inspector.has_table(_TABLE.name):
        raise RuntimeError(
            "uploaded_case_statuses is missing; workflow-stage migration cannot run."
        )

    existing_columns = {
        column["name"] for column in inspector.get_columns(_TABLE.name)
    }
    created = _COLUMN.name not in existing_columns
    if created:
        quoted_table = connection.dialect.identifier_preparer.quote(_TABLE.name)
        quoted_column = connection.dialect.identifier_preparer.quote(_COLUMN.name)
        column_type = _COLUMN.type.compile(dialect=connection.dialect)
        connection.exec_driver_sql(
            f"ALTER TABLE {quoted_table} ADD COLUMN {quoted_column} "
            f"{column_type} NOT NULL DEFAULT 'pending'"
        )

    _validate_workflow_stage_column(connection)
    return created


def migrate_uploaded_case_workflow_stage(bind: Engine | Connection = engine) -> bool:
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
                    "Could not acquire the workflow-stage migration lock."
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
    created = migrate_uploaded_case_workflow_stage()
    message = "Added" if created else "Verified existing"
    print(f"{message} uploaded_case_statuses.workflow_stage.")


if __name__ == "__main__":
    main()
