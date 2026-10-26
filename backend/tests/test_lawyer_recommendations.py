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
        "AUTH_TOKEN_SECRET": "lawyer-recommendation-test-secret-at-least-32-bytes",
    }
)

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.user import lawyer_recommendation_routes

app = FastAPI()
app.include_router(lawyer_recommendation_routes.router)


class LawyerRecommendationTests(unittest.TestCase):
    def test_supported_categories_have_profile_match_aliases(self):
        self.assertIn("property", lawyer_recommendation_routes.CATEGORY_SPECIALIZATIONS["Property Law"])
        self.assertIn("labour law", lawyer_recommendation_routes.CATEGORY_SPECIALIZATIONS["Employment Law"])
        self.assertIn("general law", lawyer_recommendation_routes.CATEGORY_SPECIALIZATIONS["General"])

    def test_invalid_category_is_rejected(self):
        with self.assertRaises(HTTPException) as error:
            lawyer_recommendation_routes.get_lawyer_recommendations(
                "Unlisted Category", None, None, None
            )
        self.assertEqual(error.exception.status_code, 422)

    def test_endpoint_requires_shared_authentication(self):
        with TestClient(app) as client:
            response = client.get(
                "/api/v1/lawyers/recommendations",
                params={"category": "Property Law"},
            )
        self.assertIn(response.status_code, (401, 403))


if __name__ == "__main__":
    unittest.main()
