import asyncio
import os
import unittest
from decimal import Decimal
from unittest.mock import AsyncMock, patch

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
from fastapi.security import HTTPAuthorizationCredentials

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
QUALIFIED_PROFILE_FIELDS = {
    "id",
    "name",
    "specialization",
    "experience",
    "location",
    "languages",
    "is_active",
    "is_demo",
    "source_lawyer_id",
    "auth_user_id",
    "auth_is_active",
    "auth_role",
    "is_verified",
    "qualification_verified",
    "legal_authorization_verified",
    "availability",
    "profile_photo_filename",
    "consultation_fee",
    "description",
    "practice_level",
    "supervisor_name",
    "is_available",
    "user_id",
    "role",
}


class FakeMappingsResult:
    def __init__(self, rows):
        self.rows = rows

    def mappings(self):
        return self

    def all(self):
        return self.rows

    def first(self):
        return self.rows[0] if self.rows else None


class FakeDatabase:
    def __init__(self, rows):
        self.rows = rows
        self.statement = None

    def execute(self, statement, _parameters=None):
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


def eligible_lawyer(
    lawyer_id,
    name,
    specialization,
    experience,
    *,
    location="Bengaluru",
    languages="English",
    availability="Available",
    task_relevant_experience=None,
):
    return {
        **lawyer(
            lawyer_id,
            name,
            specialization,
            experience,
            location=location,
            languages=languages,
            verified=True,
            availability=availability,
        ),
        "is_active": True,
        "is_demo": False,
        "source_lawyer_id": None,
        "auth_is_active": True,
        "auth_role": "lawyer",
        "qualification_verified": True,
        "legal_authorization_verified": True,
        "task_relevant_experience": task_relevant_experience,
    }


class LawyerRecommendationTests(unittest.TestCase):
    def recommendations(self, category, database, columns, **preferences):
        request = lawyer_recommendation_routes.LawyerRecommendationRequest(
            category=category,
            **preferences,
        )
        understanding = {
            "category_classification": {
                "predicted_category": category,
                "confidence": 0.9,
                "is_uncertain": False,
            },
            "task": "rental_agreement_drafting",
            "required_expertise": category,
            "complexity": "simple",
            "notarization_requested": False,
            "parsed_budget": None,
        }
        with patch.object(lawyer_recommendation_routes, "inspect") as inspector:
            inspector.return_value.get_columns.return_value = [
                {"name": column} for column in columns
            ]
            with patch.object(
                lawyer_recommendation_routes,
                "_understand_query",
                new=AsyncMock(return_value=understanding),
            ):
                return asyncio.run(
                    lawyer_recommendation_routes._build_recommendations(
                        request,
                        database,
                    )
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
            consultation_budget=1100,
            available_fields={
                "experience",
                "availability",
                "consultation_fee",
            },
        )

        self.assertEqual([item["id"] for item in result], [2, 1])
        self.assertIn(
            "Consultation fee fits within ₹1100",
            result[0]["matching_reasons"],
        )
        self.assertFalse(any("verified advocate" in reason for reason in result[0]["matching_reasons"]))
        self.assertIn(
            "Consultation fee exceeds budget by ₹900",
            result[1]["matching_reasons"],
        )

    def test_each_budget_returns_only_its_configured_experience_band(self):
        rows = []
        for years in range(1, 26):
            row = eligible_lawyer(
                years,
                f"Lawyer with {years} years",
                "Property Law",
                years,
            )
            row["consultation_fee"] = 500
            rows.append(row)
        fields = {
            "id", "name", "specialization", "experience", "location",
            "is_active", "is_demo", "source_lawyer_id", "auth_user_id",
            "auth_is_active", "auth_role", "qualification_verified",
            "legal_authorization_verified", "availability",
            "consultation_fee", "is_available", "task_relevant_experience",
        }

        expected_bands = {
            500: (1, 3),
            750: (4, 6),
            1000: (7, 10),
            1250: (11, 13),
            1500: (14, 16),
            1750: (17, 19),
            2000: (20, 22),
            2250: (23, 25),
        }
        for budget, (minimum, maximum) in expected_bands.items():
            with self.subTest(budget=budget):
                result = lawyer_recommendation_routes._rank_task_aware_lawyers(
                    rows,
                    category="Property Law",
                    task="property_dispute",
                    complexity="moderate",
                    question="I have a property ownership dispute",
                    language=None,
                    location=None,
                    consultation_budget=Decimal(str(budget)),
                    available_fields=fields,
                )
                self.assertEqual(
                    {item["experience"] for item in result},
                    set(range(minimum, maximum + 1)),
                )
                self.assertTrue(all(
                    any(
                        f"{minimum}–{maximum} years" in reason
                        for reason in item["matching_reasons"]
                    )
                    for item in result
                ))

    def test_budget_band_prefers_task_specific_experience_when_present(self):
        junior_for_task = eligible_lawyer(
            1,
            "Task-experienced Lawyer",
            "Property Law",
            12,
            task_relevant_experience=2,
        )
        outside_task_band = eligible_lawyer(
            2,
            "General-experienced Lawyer",
            "Property Law",
            2,
            task_relevant_experience=8,
        )
        fields = {
            "id", "name", "specialization", "experience", "location",
            "is_active", "is_demo", "source_lawyer_id", "auth_user_id",
            "auth_is_active", "auth_role", "qualification_verified",
            "legal_authorization_verified", "availability",
            "consultation_fee", "is_available", "task_relevant_experience",
        }

        result = lawyer_recommendation_routes._rank_task_aware_lawyers(
            [junior_for_task, outside_task_band],
            category="Property Law",
            task="property_dispute",
            complexity="moderate",
            question="I have a property ownership dispute",
            language=None,
            location=None,
            consultation_budget=Decimal("500"),
            available_fields=fields,
        )

        self.assertEqual([item["name"] for item in result], ["Task-experienced Lawyer"])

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
                eligible_lawyer(
                    7,
                    "Listed Family Lawyer",
                    "Family Law",
                    9,
                    location="Mysuru",
                    languages="Kannada, English",
                    availability="Available",
                )
            ]
        )

        response = self.recommendations(
            "Family Law",
            database,
            QUALIFIED_PROFILE_FIELDS,
            language="Kannada",
        )

        self.assertEqual(response["lawyers"][0]["name"], "Listed Family Lawyer")
        self.assertEqual(response["lawyers"][0]["city"], "Mysuru")
        self.assertEqual(response["lawyers"][0]["languages"], "Kannada, English")
        self.assertTrue(response["lawyers"][0]["is_verified"])
        self.assertEqual(
            response["lawyers"][0]["score_breakdown"]["specialization"]["weight"],
            20,
        )
        self.assertTrue(response["lawyers"][0]["matching_reasons"])
        self.assertIn("is_active = 1", database.statement)
        self.assertIn("lawyer.is_demo", database.statement)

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

        self.assertEqual(response["lawyers"], [])
        self.assertIn("No matching Property Law", response["message"])
        self.assertIn(
            "No active lawyer profiles",
            response["eligibility_notice"],
        )
        self.assertFalse(response["needs_clarification"])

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
        self.assertIn("No matching Cyber Law", response["message"])

    def test_junior_lawyer_can_outrank_senior_for_routine_task(self):
        junior = eligible_lawyer(
            1,
            "Junior Property Lawyer",
            "Property Law",
            3,
        )
        senior = eligible_lawyer(
            2,
            "Senior Property Lawyer",
            "Property Law",
            20,
        )
        fields = {
            "is_active",
            "is_demo",
            "is_verified",
            "qualification_verified",
            "legal_authorization_verified",
            "auth_is_active",
            "auth_role",
            "experience",
            "availability",
            "location",
            "languages",
        }

        result = lawyer_recommendation_routes._rank_task_aware_lawyers(
            [senior, junior],
            category="Property Law",
            task="rental_agreement_drafting",
            complexity="simple",
            question="Draft a rental agreement",
            language=None,
            location=None,
            consultation_budget=None,
            available_fields=fields,
        )

        self.assertEqual(result[0]["name"], "Junior Property Lawyer")
        self.assertGreater(
            result[0]["score_breakdown"]["relevant_experience"]["score"],
            result[1]["score_breakdown"]["relevant_experience"]["score"],
        )
        self.assertNotEqual(
            result[0]["priority_score"],
            result[1]["priority_score"],
        )

    def test_supervised_junior_profiles_are_only_suggested_for_supported_simple_tasks(self):
        junior = eligible_lawyer(
            1,
            "Junior General Lawyer",
            "General",
            0,
        )
        junior["practice_level"] = "intern"
        junior["supervisor_name"] = "Supervising Lawyer"
        junior["consultation_fee"] = 400
        senior = eligible_lawyer(
            2,
            "General Lawyer",
            "General",
            12,
        )
        senior["consultation_fee"] = 450
        fields = {
            "is_active",
            "is_demo",
            "auth_is_active",
            "auth_role",
            "experience",
            "practice_level",
            "supervisor_name",
            "availability",
            "consultation_fee",
        }

        simple_result = lawyer_recommendation_routes._rank_task_aware_lawyers(
            [senior, junior],
            category="General",
            task="notary_registration_support",
            complexity="simple",
            question="I need help with a notary registration application.",
            language=None,
            location=None,
            consultation_budget=Decimal("500"),
            available_fields=fields,
        )
        self.assertEqual(simple_result[0]["name"], "Junior General Lawyer")
        self.assertNotIn(
            "Listed experience matches the selected budget band: 1–3 years",
            simple_result[0]["matching_reasons"],
        )
        self.assertIn(
            "Junior/intern profile is suggested for supervised simple-task support only",
            simple_result[0]["matching_reasons"],
        )

        complex_result = lawyer_recommendation_routes._rank_task_aware_lawyers(
            [senior, junior],
            category="General",
            task="notary_registration_support",
            complexity="complex",
            question="I need help with a notary registration application and a court appeal.",
            language=None,
            location=None,
            consultation_budget=None,
            available_fields=fields,
        )
        self.assertEqual([item["name"] for item in complex_result], ["General Lawyer"])

        junior_without_supervisor = {**junior, "supervisor_name": None}
        no_supervisor_result = lawyer_recommendation_routes._rank_task_aware_lawyers(
            [junior_without_supervisor],
            category="General",
            task="notary_registration_support",
            complexity="simple",
            question="I need help with a notary registration application.",
            language=None,
            location=None,
            consultation_budget=None,
            available_fields=fields,
        )
        self.assertEqual(no_supervisor_result, [])

    def test_task_extraction_uses_task_and_case_facts_for_complexity(self):
        supported_tasks = (
            ("I need help with notary registration paperwork.", "notary_registration_support"),
            ("Please draft a rental agreement.", "rental_agreement_drafting"),
            ("Please prepare an affidavit.", "affidavit_drafting"),
            ("Please draft a legal notice.", "legal_notice_drafting"),
            ("Please review this agreement document.", "document_review"),
            ("I have a property ownership dispute.", "property_dispute"),
            ("My employer withheld wages; I need an employment complaint.", "employment_complaint"),
            ("I need a consumer complaint for a defective product.", "consumer_complaint"),
        )
        for question, expected_task in supported_tasks:
            with self.subTest(question=question):
                task, _ = lawyer_recommendation_routes._extract_task(question)
                self.assertEqual(task, expected_task)

        task, expertise = lawyer_recommendation_routes._extract_task(
            "Please draft a rental agreement."
        )
        self.assertEqual(expertise, "Property Law")
        self.assertEqual(
            lawyer_recommendation_routes._classify_complexity(
                task,
                "Please draft a rental agreement.",
            ),
            "simple",
        )
        dispute_task, _ = lawyer_recommendation_routes._extract_task(
            "I have a property ownership dispute."
        )
        self.assertEqual(
            lawyer_recommendation_routes._classify_complexity(
                dispute_task,
                "I have a property ownership dispute.",
            ),
            "moderate",
        )
        self.assertEqual(
            lawyer_recommendation_routes._classify_complexity(
                dispute_task,
                "I have a property ownership dispute and a court hearing.",
            ),
            "complex",
        )
        self.assertEqual(
            lawyer_recommendation_routes._extract_budget(
                "My budget is up to Rs. 1,500."
            ),
            Decimal("1500"),
        )

    def test_notary_registration_support_is_distinguished_from_notarization(self):
        with patch.object(
            lawyer_recommendation_routes,
            "classify_question",
            return_value={
                "predicted_category": "General",
                "confidence": 0.9,
                "is_uncertain": False,
            },
        ):
            application = asyncio.run(
                lawyer_recommendation_routes._understand_query(
                    "I need help with notary registration paperwork.",
                    "English",
                )
            )
            notary_service = asyncio.run(
                lawyer_recommendation_routes._understand_query(
                    "I need a notary to notarize my document.",
                    "English",
                )
            )

        self.assertEqual(application["task"], "notary_registration_support")
        self.assertEqual(application["complexity"], "simple")
        self.assertFalse(application["notarization_requested"])
        self.assertTrue(notary_service["notarization_requested"])

    def test_uncertain_classifier_requests_clarification_before_lookup(self):
        data = lawyer_recommendation_routes.LawyerRecommendationRequest(
            category="Property Law",
            question="Please draft a rental agreement.",
        )
        database = FakeDatabase([])
        understanding = {
            "category_classification": {
                "predicted_category": "Property Law",
                "confidence": 0.31,
                "is_uncertain": True,
            },
            "task": "rental_agreement_drafting",
            "required_expertise": "Property Law",
            "complexity": "simple",
            "notarization_requested": False,
            "parsed_budget": None,
        }
        with patch.object(
            lawyer_recommendation_routes,
            "_understand_query",
            new=AsyncMock(return_value=understanding),
        ):
            result = asyncio.run(
                lawyer_recommendation_routes._build_recommendations(
                    data,
                    database,
                )
            )

        self.assertTrue(result["needs_clarification"])
        self.assertEqual(result["lawyers"], [])
        self.assertIsNone(database.statement)

    def test_notarization_is_not_treated_as_lawyer_authority(self):
        database = FakeDatabase([])
        data = lawyer_recommendation_routes.LawyerRecommendationRequest(
            category="General",
            question="Please draft an affidavit and notarize it.",
        )

        result = asyncio.run(
            lawyer_recommendation_routes._build_recommendations(
                data,
                database,
            )
        )

        self.assertTrue(result["needs_clarification"])
        self.assertIn("Notarization is a separate authorized service", result["message"])
        self.assertEqual(result["lawyers"], [])
        self.assertIsNone(database.statement)

    def test_real_profile_with_unknown_qualification_is_returnable_with_notice(self):
        candidate = eligible_lawyer(
            1,
            "Unverified Property Lawyer",
            "Property Law",
            3,
        )
        candidate["qualification_verified"] = None
        fields = {
            "is_active",
            "is_demo",
            "is_verified",
            "qualification_verified",
            "legal_authorization_verified",
            "auth_is_active",
            "auth_role",
        }

        self.assertTrue(
            lawyer_recommendation_routes._is_recommendation_eligible(
                candidate,
                fields,
            )
        )

    def test_multi_specialization_profile_matches_category(self):
        candidate = eligible_lawyer(
            1,
            "Property and Criminal Lawyer",
            "Property , Criminal",
            7,
        )
        fields = {
            "is_active",
            "is_demo",
            "is_verified",
            "auth_user_id",
            "auth_is_active",
            "auth_role",
            "experience",
        }

        result = lawyer_recommendation_routes._rank_task_aware_lawyers(
            [candidate],
            category="Property Law",
            task="family_property_rights",
            complexity="moderate",
            question="Is family property self-acquired or ancestral?",
            language=None,
            location=None,
            consultation_budget=None,
            available_fields=fields,
        )

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["name"], "Property and Criminal Lawyer")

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
                eligible_lawyer(
                    17,
                    "Property Profile",
                    "Property Law",
                    10,
                    location="Bengaluru",
                    languages="English, Kannada",
                )
            ]
        )
        app.dependency_overrides[lawyer_recommendation_routes.get_current_public_user_id] = (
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
                    {"name": column} for column in QUALIFIED_PROFILE_FIELDS
                ]
                response = client.post(
                    "/api/v1/lawyers/recommendations",
                    json={
                        "category": "Property Law",
                        "question": "Please draft a rental agreement for a tenant in Bengaluru.",
                        "language": "English",
                    },
                )
        finally:
            app.dependency_overrides.clear()

        self.assertEqual(response.status_code, 200)
        recommendation = response.json()["lawyers"][0]
        self.assertEqual(recommendation["name"], "Property Profile")
        self.assertEqual(recommendation["city"], "Bengaluru")
        self.assertEqual(recommendation["score_breakdown"]["specialization"]["score"], 100)

    def test_get_endpoint_returns_ranked_actual_database_fields(self):
        database = FakeDatabase(
            [
                eligible_lawyer(
                    18,
                    "Bengaluru Property Lawyer",
                    "Property Law",
                    10,
                    location="Bengaluru",
                    languages="English, Kannada",
                )
            ]
        )
        app.dependency_overrides[lawyer_recommendation_routes.get_current_public_user_id] = (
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
                    {"name": column} for column in QUALIFIED_PROFILE_FIELDS
                ]
                response = client.get(
                    "/api/v1/lawyers/recommendations",
                    params={
                        "category": "Property Law",
                        "language": "Kannada",
                        "location": "Bengaluru",
                        "question": "Please draft a rental agreement for a tenant.",
                    },
                )
        finally:
            app.dependency_overrides.clear()

        self.assertEqual(response.status_code, 200)
        body = response.json()
        recommendation = body["lawyers"][0]
        self.assertEqual(recommendation["name"], "Bengaluru Property Lawyer")
        self.assertEqual(recommendation["city"], "Bengaluru")
        self.assertEqual(body["task"], "rental_agreement_drafting")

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
        database.rows[0]["is_active"] = True
        database.rows[0]["is_demo"] = True
        database.rows[0]["source_lawyer_id"] = "L001"
        columns = {
            "id", "name", "specialization", "experience", "location",
            "is_active", "is_demo", "source_lawyer_id",
        }

        response = self.recommendations(
            "Family Law",
            database,
            columns,
        )

        self.assertEqual(
            [lawyer["name"] for lawyer in response["lawyers"]],
            ["Ananya Sharma"],
        )
        self.assertTrue(response["lawyers"][0]["is_sample_data"])
        self.assertIn("source_lawyer_id IS NOT NULL", database.statement)
        self.assertIn(
            "cannot independently verify professional qualifications",
            response["eligibility_notice"],
        )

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

    def test_recommendation_endpoint_rejects_non_public_roles(self):
        credentials = HTTPAuthorizationCredentials(
            scheme="Bearer",
            credentials="test-token",
        )
        with patch.object(
            lawyer_recommendation_routes,
            "_decode_user_identity",
            return_value=(17, "users", "lawyer"),
        ):
            with self.assertRaises(HTTPException) as error:
                lawyer_recommendation_routes.get_current_public_user_id(
                    credentials,
                    FakeDatabase([]),
                )

        self.assertEqual(error.exception.status_code, 403)

    def test_public_user_must_still_be_active(self):
        credentials = HTTPAuthorizationCredentials(
            scheme="Bearer",
            credentials="test-token",
        )
        with patch.object(
            lawyer_recommendation_routes,
            "_decode_user_identity",
            return_value=(17, "users", "public_user"),
        ):
            with self.assertRaises(HTTPException) as error:
                lawyer_recommendation_routes.get_current_public_user_id(
                    credentials,
                    FakeDatabase([]),
                )

        self.assertEqual(error.exception.status_code, 401)


if __name__ == "__main__":
    unittest.main()
