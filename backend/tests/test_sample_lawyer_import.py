import os
import unittest

os.environ.update(
    {
        "JWT_SECRET": "sample-lawyer-import-test-secret-at-least-32-bytes",
        "AUTH_TOKEN_SECRET": "sample-lawyer-auth-secret-at-least-32-bytes",
        "DB_HOST": "localhost",
        "DB_PORT": "3306",
        "DB_NAME": "legal_assistance_test",
        "DB_USER": "test",
        "DB_PASSWORD": "test",
        "DB_SSL_REQUIRED": "false",
    }
)

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.scripts.import_sample_lawyers import (
    SAMPLE_LAWYERS_CSV,
    import_sample_lawyers,
    load_sample_lawyers,
)


class SampleLawyerImportTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://")
        self.session = sessionmaker(bind=self.engine)()
        self.session.execute(text("""
            CREATE TABLE lawyers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_lawyer_id VARCHAR(10) UNIQUE,
                name VARCHAR(150) NOT NULL,
                specialization VARCHAR(100) NOT NULL,
                experience SMALLINT NOT NULL,
                location VARCHAR(100) NOT NULL,
                languages VARCHAR(255) NOT NULL,
                consultation_fee NUMERIC NOT NULL,
                description TEXT NOT NULL,
                availability VARCHAR(20) NOT NULL,
                is_active BOOLEAN NOT NULL,
                is_demo BOOLEAN NOT NULL,
                auth_user_id INTEGER
            )
        """))
        self.session.execute(text("""
            INSERT INTO lawyers
                (id, name, specialization, experience, location, languages,
                 consultation_fee, description, availability, is_active, is_demo,
                 auth_user_id)
            VALUES
                (7, 'Existing Lawyer', 'Family Law', 8, 'Bengaluru', 'Kannada',
                 900, 'Existing authenticated profile', 'Available', 1, 0, 42)
        """))
        self.session.commit()

    def tearDown(self):
        self.session.close()
        self.engine.dispose()

    def test_import_preserves_ids_and_existing_account_and_is_idempotent(self):
        records = load_sample_lawyers(SAMPLE_LAWYERS_CSV)
        self.assertEqual(len(records), 100)
        self.assertEqual(len({record["source_lawyer_id"] for record in records}), 100)
        self.assertEqual(records[0]["source_lawyer_id"], "L001")
        self.assertEqual(records[0]["languages"], "Kannada, English, Hindi")
        self.assertEqual(records[0]["consultation_fee"], 500)

        self.assertEqual(import_sample_lawyers(self.session), 100)
        self.assertEqual(import_sample_lawyers(self.session), 0)
        rows = self.session.execute(text("""
            SELECT source_lawyer_id, is_demo, auth_user_id, description,
                   availability, consultation_fee
            FROM lawyers
            WHERE source_lawyer_id IS NOT NULL
            ORDER BY source_lawyer_id
        """)).mappings().all()
        self.assertEqual(len(rows), 100)
        self.assertEqual({row["is_demo"] for row in rows}, {1})
        self.assertEqual({row["auth_user_id"] for row in rows}, {None})
        self.assertTrue(all("not a verified advocate" in row["description"] for row in rows))
        self.assertEqual(
            {row["availability"] for row in rows},
            {"Available", "Accepting Requests", "Limited Slots"},
        )
        existing = self.session.execute(
            text("""
                SELECT name, is_demo, auth_user_id
                FROM lawyers WHERE id = 7
            """)
        ).mappings().one()
        self.assertEqual(existing["name"], "Existing Lawyer")
        self.assertEqual(existing["is_demo"], 0)
        self.assertEqual(existing["auth_user_id"], 42)


if __name__ == "__main__":
    unittest.main()
