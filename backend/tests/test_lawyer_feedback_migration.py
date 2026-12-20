import os
import unittest
from datetime import datetime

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

from sqlalchemy import create_engine, inspect, select
from sqlalchemy.exc import IntegrityError

from app.db.database import Base
from app.models.lawyer_feedback import LawyerFeedback
from app.scripts.migrate_lawyer_feedback import (
    migrate_lawyer_feedback,
)


class LawyerFeedbackMigrationTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://")
        for table in Base.metadata.sorted_tables:
            if table.name != LawyerFeedback.__tablename__:
                table.create(self.engine, checkfirst=True)

    def tearDown(self):
        self.engine.dispose()

    def test_creates_only_missing_table_with_model_schema_and_is_repeatable(self):
        tables_before = set(inspect(self.engine).get_table_names())
        self.assertNotIn(LawyerFeedback.__tablename__, tables_before)

        self.assertTrue(migrate_lawyer_feedback(self.engine))
        tables_after = set(inspect(self.engine).get_table_names())
        self.assertEqual(
            tables_after - tables_before,
            {LawyerFeedback.__tablename__},
        )
        self.assertFalse(migrate_lawyer_feedback(self.engine))

        inspector = inspect(self.engine)
        columns = {
            column["name"]: column
            for column in inspector.get_columns(LawyerFeedback.__tablename__)
        }
        self.assertEqual(set(columns), set(LawyerFeedback.__table__.columns.keys()))
        for model_column in LawyerFeedback.__table__.columns:
            self.assertIsInstance(columns[model_column.name]["type"], type(model_column.type))
            self.assertEqual(columns[model_column.name]["nullable"], model_column.nullable)

        indexes = {
            index["name"]: tuple(index["column_names"])
            for index in inspector.get_indexes(LawyerFeedback.__tablename__)
        }
        self.assertEqual(
            indexes,
            {
                index.name: tuple(column.name for column in index.columns)
                for index in LawyerFeedback.__table__.indexes
            },
        )
        self.assertEqual(
            inspector.get_unique_constraints(LawyerFeedback.__tablename__)[0][
                "name"
            ],
            "uq_lawyer_feedback_consultation",
        )
        self.assertEqual(
            inspector.get_check_constraints(LawyerFeedback.__tablename__)[0][
                "name"
            ],
            "ck_lawyer_feedback_rating",
        )

    def test_rating_check_and_consultation_uniqueness_are_enforced(self):
        migrate_lawyer_feedback(self.engine)
        with self.engine.begin() as connection:
            connection.execute(
                LawyerFeedback.__table__.insert().values(
                    consultation_id=7,
                    lawyer_id=2,
                    reviewer_user_id=3,
                    rating=5,
                    created_at=datetime(2026, 1, 1),
                )
            )

        with self.assertRaises(IntegrityError):
            with self.engine.begin() as connection:
                connection.execute(
                    LawyerFeedback.__table__.insert().values(
                        consultation_id=7,
                        lawyer_id=2,
                        reviewer_user_id=4,
                        rating=4,
                        created_at=datetime(2026, 1, 2),
                    )
                )

        with self.assertRaises(IntegrityError):
            with self.engine.begin() as connection:
                connection.execute(
                    LawyerFeedback.__table__.insert().values(
                        consultation_id=8,
                        lawyer_id=2,
                        reviewer_user_id=4,
                        rating=6,
                        created_at=datetime(2026, 1, 2),
                    )
                )

        with self.engine.connect() as connection:
            self.assertEqual(
                connection.execute(
                    select(LawyerFeedback.__table__.c.consultation_id)
                ).scalars().all(),
                [7],
            )

    def test_refuses_to_create_other_missing_model_tables(self):
        with self.engine.begin() as connection:
            connection.exec_driver_sql("DROP TABLE auth_users")

        with self.assertRaisesRegex(RuntimeError, "auth_users"):
            migrate_lawyer_feedback(self.engine)

        self.assertNotIn(
            LawyerFeedback.__tablename__,
            inspect(self.engine).get_table_names(),
        )

    def test_refuses_to_rewrite_an_existing_incompatible_table(self):
        with self.engine.begin() as connection:
            connection.exec_driver_sql(
                "CREATE TABLE lawyer_feedback (id INTEGER PRIMARY KEY, marker TEXT)"
            )
            connection.exec_driver_sql(
                "INSERT INTO lawyer_feedback (id, marker) VALUES (1, 'preserve')"
            )

        with self.assertRaisesRegex(RuntimeError, "columns do not match"):
            migrate_lawyer_feedback(self.engine)

        with self.engine.connect() as connection:
            marker = connection.exec_driver_sql(
                "SELECT marker FROM lawyer_feedback WHERE id = 1"
            ).scalar_one()
        self.assertEqual(marker, "preserve")
