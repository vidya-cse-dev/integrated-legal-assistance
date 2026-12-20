import os
import unittest

os.environ.update(
    {
        "DB_HOST": "localhost",
        "DB_PORT": "3306",
        "DB_NAME": "legal_assistance_test",
        "DB_USER": "test",
        "DB_PASSWORD": "test",
        "DB_SSL_REQUIRED": "false",
    }
)

from sqlalchemy import create_engine, inspect

from app.scripts.migrate_uploaded_case_workflow_stage import (
    migrate_uploaded_case_workflow_stage,
)


class UploadedCaseWorkflowStageMigrationTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://")
        with self.engine.begin() as connection:
            connection.exec_driver_sql(
                "CREATE TABLE uploaded_case_statuses "
                "(id INTEGER PRIMARY KEY, marker TEXT NOT NULL)"
            )
            connection.exec_driver_sql(
                "INSERT INTO uploaded_case_statuses (id, marker) "
                "VALUES (1, 'preserve')"
            )

    def tearDown(self):
        self.engine.dispose()

    def test_adds_only_missing_column_and_is_repeatable(self):
        self.assertTrue(migrate_uploaded_case_workflow_stage(self.engine))
        self.assertFalse(migrate_uploaded_case_workflow_stage(self.engine))

        columns = {
            column["name"]: column
            for column in inspect(self.engine).get_columns("uploaded_case_statuses")
        }
        self.assertEqual(set(columns), {"id", "marker", "workflow_stage"})
        self.assertEqual(str(columns["workflow_stage"]["type"]), "VARCHAR(20)")
        self.assertFalse(columns["workflow_stage"]["nullable"])
        self.assertEqual(columns["workflow_stage"]["default"].strip("'\""), "pending")

        with self.engine.connect() as connection:
            row = connection.exec_driver_sql(
                "SELECT marker, workflow_stage FROM uploaded_case_statuses WHERE id = 1"
            ).one()
        self.assertEqual(row, ("preserve", "pending"))

    def test_refuses_to_change_an_existing_incompatible_column(self):
        with self.engine.begin() as connection:
            connection.exec_driver_sql(
                "ALTER TABLE uploaded_case_statuses "
                "ADD COLUMN workflow_stage VARCHAR(10)"
            )

        with self.assertRaisesRegex(RuntimeError, "VARCHAR\\(20\\)"):
            migrate_uploaded_case_workflow_stage(self.engine)

    def test_refuses_to_create_a_missing_table(self):
        with self.engine.begin() as connection:
            connection.exec_driver_sql("DROP TABLE uploaded_case_statuses")

        with self.assertRaisesRegex(RuntimeError, "uploaded_case_statuses is missing"):
            migrate_uploaded_case_workflow_stage(self.engine)
