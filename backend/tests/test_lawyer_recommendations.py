import os
import unittest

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

from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.main import app
from app.user import lawyer_recommendation_routes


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
    }


class LawyerRecommendationTests(unittest.TestCase):
    def test_property_law_matches_normalized_specialization_and_prioritizes_status(self):
        rows = [
            lawyer(3, "Available verified", "Property Law", 5, 1, 1),
            lawyer(2, "Verified unavailable", "property law", 15, 1, 0),
            lawyer(1, "Unverified available", "PROPERTY LAW", 20, 0, 1),
        ]
        database = FakeDatabase(rows)

        response = lawyer_recommendation_routes.get_lawyer_recommendations(
            " property law ",
            17,
            database,
        )

        self.assertEqual(response["category"], "Property Law")
        self.assertEqual([item["id"] for item in response["lawyers"]], [3, 2, 1])
        self.assertEqual(database.parameters["specializations"][0], "property law")
        self.assertIn("LOWER(TRIM", database.statement)
        self.assertIn("ORDER BY is_verified DESC, is_available DESC", database.statement)
        self.assertEqual(response["lawyers"][0]["name"], "Available verified")

    def test_employment_law_uses_supported_specialization_aliases(self):
        database = FakeDatabase([lawyer(8, "Labour advocate", "Labour Law", 9, 1, 1)])

        response = lawyer_recommendation_routes.get_lawyer_recommendations(
            "Employment Law",
            17,
            database,
        )

        self.assertIn("labour law", database.parameters["specializations"])
        self.assertEqual(response["lawyers"][0]["id"], 8)

    def test_general_category_matches_existing_general_law_specialization(self):
        database = FakeDatabase([lawyer(4, "General advocate", "General Law", 3, 1, 1)])

        response = lawyer_recommendation_routes.get_lawyer_recommendations(
            "General",
            17,
            database,
        )

        self.assertIn("general law", database.parameters["specializations"])
        self.assertEqual(response["lawyers"][0]["specialization"], "General Law")

    def test_empty_results_return_clear_message(self):
        response = lawyer_recommendation_routes.get_lawyer_recommendations(
            "Cyber Law",
            17,
            FakeDatabase([]),
        )

        self.assertEqual(response["lawyers"], [])
        self.assertIn("No lawyers specializing in Cyber Law", response["message"])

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
