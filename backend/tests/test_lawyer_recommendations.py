import os
import unittest
from unittest.mock import patch

os.environ.update(
    {
        "JWT_SECRET": "lawyer-recommendation-test-secret-at-least-32-bytes",
        "DB_HOST": "localhost",
        "DB_PORT": "3306",
        "DB_NAME": "legal_assistance_test",
        "DB_USER": "test",
        "DB_PASSWORD": "test",
        "DB_SSL_REQUIRED": "false",
    }
)

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.user import lawyer_recommendation_routes

app = FastAPI()
app.include_router(lawyer_recommendation_routes.router)


class FakeMappingsResult:
    def __init__(self, rows):
        self.rows = rows

    def mappings(self):
        return self

    def all(self):
        return self.rows


class FakeDatabase:
    def __init__(self, rows):
        self.rows = rows
        self.statement = None
        self.parameters = None

    def execute(self, statement, parameters):
        self.statement = str(statement)
        self.parameters = parameters
        return FakeMappingsResult(self.rows)

    def get_bind(self):
        return None


def lawyer(
    lawyer_id,
    name,
    specialization,
    experience,
    verified,
    available,
    city="Bengaluru",
):
    return {
        "id": lawyer_id,
        "full_name": name,
        "specialization": specialization,
        "experience_years": experience,
        "city": city,
        "is_verified": verified,
        "is_available": available,
        "profile_photo_filename": None,
    }


class LawyerRecommendationTests(unittest.TestCase):
    def recommendations(self, category, database, columns):
        with patch.object(lawyer_recommendation_routes, "inspect") as inspector:
            inspector.return_value.get_columns.return_value = [
                {"name": column} for column in columns
            ]
            return lawyer_recommendation_routes.get_lawyer_recommendations(
                category,
                17,
                database,
            )

    def test_property_law_matches_normalized_specialization_and_prioritizes_status(self):
        rows = [
            lawyer(3, "Available verified", "Property Law", 5, 1, 1),
            lawyer(2, "Verified unavailable", "property law", 15, 1, 0),
            lawyer(1, "Unverified available", "PROPERTY LAW", 20, 0, 1),
        ]
        database = FakeDatabase(rows)

        response = self.recommendations(
            " property law ",
            database,
            {
                "id", "full_name", "specialization", "experience_years",
                "city", "is_verified", "is_available",
            },
        )

        self.assertEqual(response["category"], "Property Law")
        self.assertEqual([item["id"] for item in response["lawyers"]], [3, 2, 1])
        self.assertEqual(database.parameters["specializations"][0], "property law")
        self.assertIn("LOWER(TRIM", database.statement)
        self.assertIn("ORDER BY is_verified DESC, is_available DESC", database.statement)
        self.assertEqual(response["lawyers"][0]["name"], "Available verified")
        self.assertIsNone(response["lawyers"][0]["photo_url"])

    def test_recommendations_include_public_photo_url_when_available(self):
        listed_lawyer = lawyer(3, "Available verified", "Property Law", 5, 1, 1)
        listed_lawyer["profile_photo_filename"] = "lawyer-photo.jpg"
        database = FakeDatabase([listed_lawyer])

        response = self.recommendations(
            "Property Law",
            database,
            {
                "id", "full_name", "specialization", "experience_years",
                "city", "is_verified", "is_available",
                "profile_photo_filename",
            },
        )

        self.assertEqual(
            response["lawyers"][0]["photo_url"],
            "/api/v1/lawyers/3/photo",
        )

    def test_employment_law_uses_supported_specialization_aliases(self):
        database = FakeDatabase([lawyer(8, "Labour advocate", "Labour Law", 9, 1, 1)])

        response = self.recommendations(
            "Employment Law",
            database,
            {
                "id", "full_name", "specialization", "experience_years",
                "city", "is_verified", "is_available",
            },
        )

        self.assertIn("labour law", database.parameters["specializations"])
        self.assertEqual(response["lawyers"][0]["id"], 8)

    def test_general_category_matches_existing_general_law_specialization(self):
        database = FakeDatabase([lawyer(4, "General advocate", "General Law", 3, 1, 1)])

        response = self.recommendations(
            "General",
            database,
            {
                "id", "full_name", "specialization", "experience_years",
                "city", "is_verified", "is_available",
            },
        )

        self.assertIn("general law", database.parameters["specializations"])
        self.assertEqual(response["lawyers"][0]["specialization"], "General Law")

    def test_empty_results_return_clear_message(self):
        response = self.recommendations(
            "Cyber Law",
            FakeDatabase([]),
            {
                "id", "full_name", "specialization", "experience_years",
                "city", "is_verified", "is_available",
            },
        )

        self.assertEqual(response["lawyers"], [])
        self.assertIn("No lawyers specializing in Cyber Law", response["message"])

    def test_main_migration_schema_excludes_demo_and_reports_unknown_status(self):
        database = FakeDatabase(
            [
                {
                    "id": 8,
                    "full_name": "Listed lawyer",
                    "specialization": "Property Law",
                    "experience_years": 9,
                    "city": "Bengaluru",
                    "is_verified": None,
                    "is_available": None,
                    "profile_photo_filename": None,
                }
            ]
        )
        response = self.recommendations(
            "Property Law",
            database,
            {
                "id", "name", "specialization", "experience", "location",
                "is_active", "is_demo",
            },
        )

        self.assertIn("is_demo = 0", database.statement)
        self.assertIn("is_active = 1", database.statement)
        self.assertIn("experience DESC", database.statement)
        self.assertIsNone(response["lawyers"][0]["is_verified"])
        self.assertIsNone(response["lawyers"][0]["is_available"])

    def test_invalid_category_is_rejected(self):
        with self.assertRaises(HTTPException) as error:
            lawyer_recommendation_routes.get_lawyer_recommendations(
                "Unlisted Category",
                17,
                FakeDatabase([]),
            )

        self.assertEqual(error.exception.status_code, 422)

    def test_endpoint_requires_authentication(self):
        with TestClient(app) as client:
            response = client.get(
                "/api/v1/lawyers/recommendations",
                params={"category": "Property Law"},
            )

        self.assertIn(response.status_code, (401, 403))


if __name__ == "__main__":
    unittest.main()
