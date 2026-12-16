import os
import unittest

os.environ.update(
    {
        "JWT_SECRET": "sample-junior-test-secret-at-least-32-bytes",
        "AUTH_TOKEN_SECRET": "sample-junior-auth-secret-at-least-32-bytes",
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

from app.scripts.seed_sample_junior_lawyers import seed_sample_junior_lawyers
from app.user.lawyer_recommendation_routes import _rank_task_aware_lawyers


class SeedSampleJuniorLawyersTests(unittest.TestCase):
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
                auth_user_id INTEGER,
                practice_level VARCHAR(16) NOT NULL,
                supervisor_name VARCHAR(150)
            )
        """))
        self.session.commit()

    def tearDown(self):
        self.session.close()
        self.engine.dispose()

    def test_seed_creates_labeled_junior_and_intern_profiles_idempotently(self):
        self.assertEqual(
            seed_sample_junior_lawyers(self.session),
            {"created": 2, "existing": 0},
        )
        self.assertEqual(
            seed_sample_junior_lawyers(self.session),
            {"created": 0, "existing": 2},
        )

        rows = self.session.execute(text("""
            SELECT source_lawyer_id, is_demo, auth_user_id, practice_level,
                   supervisor_name, description, availability
            FROM lawyers
            ORDER BY source_lawyer_id
        """)).mappings().all()
        self.assertEqual([row["source_lawyer_id"] for row in rows], ["J001", "J002"])
        self.assertEqual({row["is_demo"] for row in rows}, {1})
        self.assertEqual({row["auth_user_id"] for row in rows}, {None})
        self.assertEqual({row["practice_level"] for row in rows}, {"junior", "intern"})
        self.assertTrue(all(row["supervisor_name"] for row in rows))
        self.assertTrue(all("Fictional demo profile" in row["description"] for row in rows))
        self.assertEqual({row["availability"] for row in rows}, {"Demo Only"})

    def test_seeded_profiles_match_simple_notary_work_but_not_complex_matters(self):
        seed_sample_junior_lawyers(self.session)
        rows = [
            dict(row)
            for row in self.session.execute(text("SELECT * FROM lawyers")).mappings()
        ]
        available_fields = set(rows[0])

        def rank(complexity, question):
            return _rank_task_aware_lawyers(
                rows,
                category="General",
                task="notary_registration_support",
                complexity=complexity,
                question=question,
                language=None,
                location=None,
                consultation_budget=None,
                available_fields=available_fields,
            )

        simple_matches = rank(
            "simple",
            "I need help with a notary registration application.",
        )
        self.assertIn(
            "Sample Law Intern 2",
            {lawyer["name"] for lawyer in simple_matches},
        )
        self.assertTrue(all(lawyer["is_demo"] for lawyer in simple_matches))

        complex_matches = rank(
            "complex",
            "I need help with a notary registration application and a court appeal.",
        )
        self.assertFalse(
            any(
                lawyer["practice_level"] in {"junior", "intern"}
                for lawyer in complex_matches
            )
        )

    def test_seed_refuses_to_reuse_sample_id_for_a_real_profile(self):
        self.session.execute(text("""
            INSERT INTO lawyers
                (source_lawyer_id, name, specialization, experience, location,
                 languages, consultation_fee, description, availability,
                 is_active, is_demo, auth_user_id, practice_level, supervisor_name)
            VALUES
                ('J001', 'Real Lawyer', 'Family Law', 8, 'Bengaluru',
                 'Kannada', 900, 'Existing profile', 'Available',
                 1, 0, 42, 'licensed', NULL)
        """))
        self.session.commit()

        with self.assertRaisesRegex(RuntimeError, "already in use"):
            seed_sample_junior_lawyers(self.session)

        count = self.session.execute(
            text("SELECT COUNT(*) FROM lawyers")
        ).scalar_one()
        self.assertEqual(count, 1)


if __name__ == "__main__":
    unittest.main()
