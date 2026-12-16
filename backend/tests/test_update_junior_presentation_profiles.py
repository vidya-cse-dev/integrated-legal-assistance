import os
import unittest

os.environ.update(
    {
        "JWT_SECRET": "junior-profile-test-secret-at-least-32-bytes",
        "AUTH_TOKEN_SECRET": "junior-profile-auth-secret-at-least-32-bytes",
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

from app.scripts.update_junior_presentation_profiles import (
    update_junior_presentation_profiles,
)
from app.user.lawyer_recommendation_routes import _rank_task_aware_lawyers


class UpdateJuniorPresentationProfilesTests(unittest.TestCase):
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

    def _insert_existing_profiles(self):
        self.session.execute(text("""
            INSERT INTO lawyers
                (source_lawyer_id, name, specialization, experience, location,
                 languages, consultation_fee, description, availability,
                 is_active, is_demo, auth_user_id, practice_level, supervisor_name)
            VALUES
                (NULL, 'Aakash Gupta', 'Property Law', 8, 'Bengaluru',
                 'Kannada, English', 900, 'Licensed lawyer profile', 'Weekdays',
                 1, 0, 41, 'licensed', NULL),
                ('J001', 'Sample Junior Advocate 1', 'Document Preparation', 1,
                 'Bengaluru', 'Kannada, English', 250,
                 'Fictional demo profile for testing supervised recommendations.',
                 'Demo Only', 1, 1, NULL, 'junior', 'Demo Supervising Advocate A'),
                ('J002', 'Sample Law Intern 2', 'Notary Services', 0,
                 'Mysuru', 'Kannada, English', 150,
                 'Fictional demo profile for testing supervised recommendations.',
                 'Demo Only', 1, 1, NULL, 'intern', 'Demo Supervising Advocate B')
        """))
        self.session.commit()

    def test_updates_existing_profiles_to_supervised_presentation_details(self):
        self._insert_existing_profiles()

        self.assertEqual(
            update_junior_presentation_profiles(self.session),
            {"updated": 2, "missing": 0},
        )
        self.assertEqual(
            update_junior_presentation_profiles(self.session),
            {"updated": 2, "missing": 0},
        )

        rows = self.session.execute(text("""
            SELECT source_lawyer_id, name, is_demo, auth_user_id, practice_level,
                   supervisor_name, description, availability
            FROM lawyers
            WHERE source_lawyer_id IS NOT NULL
            ORDER BY source_lawyer_id
        """)).mappings().all()
        self.assertEqual([row["source_lawyer_id"] for row in rows], ["J001", "J002"])
        self.assertEqual([row["name"] for row in rows], ["Aarav Kulkarni", "Meera Iyer"])
        self.assertEqual({row["is_demo"] for row in rows}, {1})
        self.assertEqual({row["auth_user_id"] for row in rows}, {None})
        self.assertEqual({row["practice_level"] for row in rows}, {"junior", "intern"})
        self.assertEqual({row["supervisor_name"] for row in rows}, {"Aakash Gupta"})
        self.assertEqual({row["availability"] for row in rows}, {"Weekdays"})
        self.assertTrue(all("demo" not in row["description"].casefold() for row in rows))
        self.assertTrue(all("sample" not in row["description"].casefold() for row in rows))

    def test_updated_profiles_remain_task_aware_and_limited_to_simple_work(self):
        self._insert_existing_profiles()
        update_junior_presentation_profiles(self.session)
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
        self.assertIn("Meera Iyer", {lawyer["name"] for lawyer in simple_matches})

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

    def test_missing_profiles_are_not_created(self):
        self.assertEqual(
            update_junior_presentation_profiles(self.session),
            {"updated": 0, "missing": 2},
        )
        self.assertEqual(
            self.session.execute(text("SELECT COUNT(*) FROM lawyers")).scalar_one(),
            0,
        )

    def test_refuses_to_update_a_licensed_profile_using_a_reserved_profile_id(self):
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

        with self.assertRaisesRegex(RuntimeError, "not an unlinked presentation"):
            update_junior_presentation_profiles(self.session)

        count = self.session.execute(
            text("SELECT COUNT(*) FROM lawyers")
        ).scalar_one()
        self.assertEqual(count, 1)


if __name__ == "__main__":
    unittest.main()
