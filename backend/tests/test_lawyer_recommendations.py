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

STANDARD_FIELDS = {
    "location",
    "languages",
    "experience",
    "is_verified",
    "availability",
}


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

    def execute(self, statement):
        self.statement = str(statement)
        return FakeMappingsResult(self.rows)

    def get_bind(self):
        return None


def lawyer(
    lawyer_id,
    name,
    specialization,
    experience,
    *,
    location="Bengaluru",
    languages="English",
    verified=None,
    availability="Available",
):
    return {
        "id": lawyer_id,
        "name": name,
        "specialization": specialization,
        "experience": experience,
        "location": location,
        "languages": languages,
        "is_verified": verified,
        "is_available": None,
        "availability": availability,
        "profile_photo_filename": None,
    }


class LawyerRecommendationTests(unittest.TestCase):
    def recommendations(self, category, database, columns, **preferences):
        request = lawyer_recommendation_routes.LawyerRecommendationRequest(
            category=category,
            **preferences,
        )
        with patch.object(lawyer_recommendation_routes, "inspect") as inspector:
            inspector.return_value.get_columns.return_value = [
                {"name": column} for column in columns
            ]
            return lawyer_recommendation_routes.get_lawyer_recommendations(
                request,
                17,
                database,
            )

    def test_explicit_specialization_location_and_language_filter_before_ranking(self):
        rows = [
            lawyer(
                1,
                "Local Kannada Lawyer",
                "Property Law",
                10,
                location="Bengaluru",
                languages="English, Kannada",
                verified=True,
            ),
            lawyer(
                2,
                "Remote Kannada Lawyer",
                "Property Law",
                20,
                location="Mysuru",
                languages="English, Kannada",
                verified=True,
            ),
            lawyer(
                3,
                "Local English Lawyer",
                "Property Law",
                15,
                location="Bengaluru",
                languages="English",
                verified=True,
            ),
            lawyer(
                4,
                "Unrelated Specialist",
                "Family Law",
                30,
                location="Bengaluru",
                languages="English, Kannada",
                verified=True,
            ),
        ]

        result = lawyer_recommendation_routes.rank_lawyers(
            rows,
            category="Property Law",
            question="Find a property lawyer in Bengaluru who speaks Kannada.",
            language="English",
            available_fields=STANDARD_FIELDS,
        )

        self.assertEqual([item["id"] for item in result], [1, 3, 2])
        self.assertEqual(result[0]["priority_score"], 95)
        self.assertIn("Location matches Bengaluru", result[0]["matching_reasons"])
        self.assertIn(
            "Speaks preferred language: kannada",
            result[0]["matching_reasons"],
        )

    def test_category_stays_relevant_and_returns_other_city_alternatives(self):
        rows = [
            lawyer(1, "Property Lawyer", "Property Law", 10),
            lawyer(
                2,
                "Family Lawyer",
                "Family Law",
                10,
                location="Hyderabad",
            ),
        ]

        result = lawyer_recommendation_routes.rank_lawyers(
            rows,
            category="Property Law",
            question="Find a property lawyer in Hyderabad.",
            available_fields=STANDARD_FIELDS,
        )

        self.assertEqual([item["id"] for item in result], [1])
        self.assertIn(
            "Location preference not matched",
            result[0]["matching_reasons"],
        )

    def test_priority_score_orders_matches_and_returns_only_top_five(self):
        rows = [
            lawyer(
                index,
                f"Lawyer {index}",
                "Family Law",
                index,
                location="Bengaluru" if index == 10 else "Mysuru",
                languages="Kannada" if index == 10 else "English",
                verified=index == 10,
                availability="Available" if index == 10 else "Busy",
            )
            for index in range(1, 11)
        ]

        result = lawyer_recommendation_routes.rank_lawyers(
            rows,
            category="Family Law",
            language="Kannada",
            location="Bengaluru",
            available_fields=STANDARD_FIELDS,
        )

        self.assertEqual(len(result), 5)
        self.assertEqual(result[0]["id"], 10)
        self.assertEqual(
            [item["priority_score"] for item in result],
            sorted((item["priority_score"] for item in result), reverse=True),
        )
        self.assertTrue(all(0 <= item["priority_score"] <= 100 for item in result))

    def test_budget_and_availability_rank_matching_sample_profiles(self):
        rows = [
            {
                **lawyer(1, "Over Budget", "Cyber Law", 18, availability="Available"),
                "consultation_fee": 2000,
                "is_demo": True,
            },
            {
                **lawyer(2, "Within Budget", "Cyber Law", 6, availability="Limited Slots"),
                "consultation_fee": 750,
                "is_demo": True,
            },
        ]

        result = lawyer_recommendation_routes.rank_lawyers(
            rows,
            category="Cyber Law",
            consultation_budget=1000,
            available_fields={
                "experience",
                "availability",
                "consultation_fee",
            },
        )

        self.assertEqual([item["id"] for item in result], [2, 1])
        self.assertIn(
            "Consultation fee fits within ₹1000",
            result[0]["matching_reasons"],
        )
        self.assertIn(
            "Sample profile; not a verified advocate",
            result[0]["matching_reasons"],
        )
        self.assertIn(
            "Consultation fee exceeds budget by ₹1000",
            result[1]["matching_reasons"],
        )

    def test_missing_optional_data_does_not_exclude_a_suitable_lawyer(self):
        rows = [
            lawyer(
                1,
                "Profile without optional details",
                "Property Law",
                5,
                location=None,
                languages=None,
                verified=None,
                availability=None,
            )
        ]

        result = lawyer_recommendation_routes.rank_lawyers(
            rows,
            category="Property Law",
            question="Find a property lawyer who speaks Kannada.",
            language="Kannada",
            location="Bengaluru",
            available_fields=STANDARD_FIELDS,
        )

        self.assertEqual([item["id"] for item in result], [1])
        self.assertIn(
            "Preferred language not listed",
            result[0]["matching_reasons"],
        )

    def test_specialization_aliases_and_underscores_match_categories(self):
        rows = [
            lawyer(1, "Family Lawyer", "Family", 8),
            lawyer(2, "Family Law Lawyer", "Family Law", 7),
            lawyer(3, "Underscored Family Lawyer", "family_law", 6),
            lawyer(4, "Cyber Lawyer", "cyber_law", 9),
        ]

        family_result = lawyer_recommendation_routes.rank_lawyers(
            rows,
            category="Family Law",
            available_fields=STANDARD_FIELDS,
        )
        cyber_result = lawyer_recommendation_routes.rank_lawyers(
            rows,
            category="Cyber Law",
            available_fields=STANDARD_FIELDS,
        )

        self.assertEqual([item["id"] for item in family_result], [1, 2, 3])
        self.assertEqual([item["id"] for item in cyber_result], [4])

    def test_unverified_or_unknown_status_is_never_returned_as_verified(self):
        rows = [
            lawyer(
                1,
                "Unverified lawyer",
                "Family Law",
                8,
                verified=False,
                availability="Unavailable",
            ),
            lawyer(
                2,
                "Unknown verification",
                "Family Law",
                4,
                verified=None,
                availability=None,
            ),
        ]

        result = lawyer_recommendation_routes.rank_lawyers(
            rows,
            category="Family Law",
            available_fields=STANDARD_FIELDS,
        )

        self.assertEqual(result[0]["is_verified"], False)
        self.assertEqual(result[1]["is_verified"], None)
        self.assertNotIn("Profile is verified", result[0]["matching_reasons"])
        self.assertNotIn("Profile is verified", result[1]["matching_reasons"])
        self.assertIsNone(result[1]["is_available"])

    def test_returns_matching_reasons_and_actual_profile_fields(self):
        database = FakeDatabase(
            [
                lawyer(
                    7,
                    "Listed Family Lawyer",
                    "Family Law",
                    9,
                    location="Mysuru",
                    languages="Kannada, English",
                    verified=True,
                )
            ]
        )
        columns = {
            "id", "name", "specialization", "experience", "location",
            "languages", "is_active", "is_demo", "is_verified", "availability",
        }

        response = self.recommendations(
            "Family Law",
            database,
            columns,
            language="Kannada",
        )

        self.assertEqual(response["lawyers"][0]["name"], "Listed Family Lawyer")
        self.assertEqual(response["lawyers"][0]["city"], "Mysuru")
        self.assertEqual(response["lawyers"][0]["languages"], "Kannada, English")
        self.assertTrue(response["lawyers"][0]["is_verified"])
        self.assertEqual(response["lawyers"][0]["priority_score"], 100)
        self.assertTrue(response["lawyers"][0]["matching_reasons"])
        self.assertIn("is_active = 1", database.statement)
        self.assertNotIn("is_demo = 0", database.statement)

    def test_family_law_returns_only_matching_family_profiles(self):
        rows = [
            lawyer(
                11,
                "Family Practice",
                "Family Law",
                12,
                location="Bengaluru",
                languages="English, Kannada",
                verified=True,
            ),
            lawyer(
                12,
                "Property Practice",
                "Property Law",
                25,
                location="Bengaluru",
                languages="English, Kannada",
                verified=True,
            ),
        ]

        result = lawyer_recommendation_routes.rank_lawyers(
            rows,
            category="Family Law",
            language="Kannada",
            available_fields=STANDARD_FIELDS,
        )

        self.assertEqual([item["name"] for item in result], ["Family Practice"])
        self.assertEqual(result[0]["specialization"], "Family Law")
        self.assertIn(
            "Speaks preferred language: kannada",
            result[0]["matching_reasons"],
        )

    def test_schema_without_optional_fields_returns_unknown_values(self):
        database = FakeDatabase(
            [
                {
                    "id": 8,
                    "name": "Listed Lawyer",
                    "specialization": "Property Law",
                    "experience": 9,
                    "location": "Bengaluru",
                    "languages": None,
                    "is_verified": None,
                    "is_available": None,
                    "availability": None,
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

        self.assertIsNone(response["lawyers"][0]["languages"])
        self.assertIsNone(response["lawyers"][0]["is_verified"])
        self.assertIsNone(response["lawyers"][0]["is_available"])
        self.assertEqual(response["lawyers"][0]["priority_score"], 100)

    def test_empty_results_return_clear_message(self):
        response = self.recommendations(
            "Cyber Law",
            FakeDatabase([]),
            {
                "id", "name", "specialization", "experience", "location",
                "languages", "is_active", "is_demo", "availability",
            },
        )

        self.assertEqual(response["lawyers"], [])
        self.assertIn("No suitable Cyber Law lawyers", response["message"])

    def test_invalid_category_is_rejected(self):
        with self.assertRaises(HTTPException) as error:
            self.recommendations(
                "Unlisted Category",
                FakeDatabase([]),
                {"id", "name", "specialization", "experience", "location"},
            )

        self.assertEqual(error.exception.status_code, 422)

    def test_post_endpoint_returns_ranked_actual_database_fields(self):
        database = FakeDatabase(
            [
                lawyer(
                    17,
                    "Property Profile",
                    "Property Law",
                    10,
                    location="Bengaluru",
                    languages="English, Kannada",
                    verified=True,
                )
            ]
        )
        columns = {
            "id", "name", "specialization", "experience", "location",
            "languages", "is_active", "is_demo", "is_verified", "availability",
        }
        app.dependency_overrides[lawyer_recommendation_routes.get_current_user_id] = (
            lambda: 17
        )
        app.dependency_overrides[lawyer_recommendation_routes.get_db] = (
            lambda: database
        )
        try:
            with (
                patch.object(lawyer_recommendation_routes, "inspect") as inspector,
                TestClient(app) as client,
            ):
                inspector.return_value.get_columns.return_value = [
                    {"name": column} for column in columns
                ]
                response = client.post(
                    "/api/v1/lawyers/recommendations",
                    json={
                        "category": "Property Law",
                        "question": "Find a property lawyer in Bengaluru.",
                        "language": "English",
                    },
                )
        finally:
            app.dependency_overrides.clear()

        self.assertEqual(response.status_code, 200)
        recommendation = response.json()["lawyers"][0]
        self.assertEqual(recommendation["name"], "Property Profile")
        self.assertEqual(recommendation["city"], "Bengaluru")
        self.assertEqual(recommendation["priority_score"], 100)

    def test_get_endpoint_returns_ranked_actual_database_fields(self):
        database = FakeDatabase(
            [
                lawyer(
                    18,
                    "Bengaluru Property Lawyer",
                    "Property Law",
                    10,
                    location="Bengaluru",
                    languages="English, Kannada",
                    verified=True,
                )
            ]
        )
        columns = {
            "id", "name", "specialization", "experience", "location",
            "languages", "is_active", "is_demo", "is_verified", "availability",
        }
        app.dependency_overrides[lawyer_recommendation_routes.get_current_user_id] = (
            lambda: 18
        )
        app.dependency_overrides[lawyer_recommendation_routes.get_db] = (
            lambda: database
        )
        try:
            with (
                patch.object(lawyer_recommendation_routes, "inspect") as inspector,
                TestClient(app) as client,
            ):
                inspector.return_value.get_columns.return_value = [
                    {"name": column} for column in columns
                ]
                response = client.get(
                    "/api/v1/lawyers/recommendations",
                    params={
                        "category": "Property Law",
                        "language": "Kannada",
                        "location": "Bengaluru",
                    },
                )
        finally:
            app.dependency_overrides.clear()

        self.assertEqual(response.status_code, 200)
        recommendation = response.json()["lawyers"][0]
        self.assertEqual(recommendation["name"], "Bengaluru Property Lawyer")
        self.assertEqual(recommendation["city"], "Bengaluru")
        self.assertEqual(recommendation["priority_score"], 100)

    def test_recommendations_include_directory_visible_demo_profiles(self):
        database = FakeDatabase(
            [
                lawyer(
                    1,
                    "Ananya Sharma",
                    "Family Law",
                    8,
                    location="Bengaluru",
                    languages="English, Kannada, Hindi",
                )
            ]
        )
        columns = {
            "id", "name", "specialization", "experience", "location",
            "is_active", "is_demo",
        }

        response = self.recommendations(
            "Family Law",
            database,
            columns,
        )

        self.assertEqual([item["name"] for item in response["lawyers"]], ["Ananya Sharma"])
        self.assertIn("WHERE is_active = 1", database.statement)
        self.assertNotIn("is_demo = 0", database.statement)

    def test_schema_without_status_fields_uses_directory_policy(self):
        database = FakeDatabase([])
        response = self.recommendations(
            "Property Law",
            database,
            {"id", "name", "specialization", "experience", "location"},
        )

        self.assertEqual(response["lawyers"], [])
        self.assertNotIn("WHERE", database.statement)

    def test_endpoint_requires_authentication(self):
        with TestClient(app) as client:
            post_response = client.post(
                "/api/v1/lawyers/recommendations",
                json={"category": "Property Law"},
            )
            get_response = client.get(
                "/api/v1/lawyers/recommendations",
                params={"category": "Property Law"},
            )

        self.assertIn(post_response.status_code, (401, 403))
        self.assertIn(get_response.status_code, (401, 403))


if __name__ == "__main__":
    unittest.main()
