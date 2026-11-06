import asyncio
import csv
import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

os.environ.update(
    {
        "JWT_SECRET": "legal-query-classifier-test-secret-at-least-32-bytes",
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

from app.user import legal_query_classification_routes, legalchat_route
from app.user import consultation_routes
from app.user import legal_language_support
from app.user.legal_language_support import SUPPORTED_LANGUAGES
from app.user.legal_query_classifier import (
    MODEL_TYPE,
    MODEL_PATH,
    SUPPORTED_CATEGORIES,
    classify_question,
    clear_classifier_cache,
    load_classifier,
)
from scripts.train_legal_query_classifier import load_dataset

app = FastAPI()
app.include_router(legal_query_classification_routes.router)
app.include_router(legalchat_route.router)
app.include_router(consultation_routes.router)


class FakeDatabase:
    def __init__(self):
        self.inserts = []
        self.commits = 0
        self.rollbacks = 0

    def execute(self, statement, parameters=None):
        sql = str(statement)
        if sql.lstrip().startswith("SELECT"):
            return SimpleNamespace(first=lambda: (1,))
        if sql.lstrip().startswith("INSERT"):
            self.inserts.append(parameters)
            return SimpleNamespace(lastrowid=len(self.inserts))
        raise AssertionError(f"Unexpected database statement: {sql}")

    def get_bind(self):
        return None

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1


class LegalQueryClassifierTests(unittest.TestCase):
    def setUp(self):
        clear_classifier_cache()

    def tearDown(self):
        clear_classifier_cache()

    def test_classifier_predicts_each_supported_category(self):
        examples = {
            "Property Law": "My landlord refuses to return my rental deposit.",
            "Family Law": "My former partner is refusing to follow our child custody order.",
            "Criminal Law": "Someone assaulted me and I want to report it to police.",
            "Employment Law": "My employer has not paid my salary for two months.",
            "Consumer Rights": "The shop refuses to refund a broken product under warranty.",
            "Cyber Law": "Someone is using my bank details without permission.",
            "General": "Can you explain how a civil court case usually works?",
        }

        for expected_category, question in examples.items():
            with self.subTest(category=expected_category):
                prediction = classify_question(question)
                self.assertEqual(prediction["predicted_category"], expected_category)
                if prediction["classification_method"] == "keyword_match":
                    self.assertIsNone(prediction["confidence"])
                    self.assertEqual(prediction["model_type"], "Legal keyword match")
                else:
                    self.assertGreaterEqual(prediction["confidence"], 0)
                    self.assertLessEqual(prediction["confidence"], 1)
                    self.assertEqual(
                        prediction["model_type"],
                        MODEL_TYPE,
                    )

    def test_empty_and_excessively_long_questions_are_rejected(self):
        from fastapi import HTTPException

        with self.assertRaises(HTTPException) as empty_error:
            classify_question("   ")
        self.assertEqual(empty_error.exception.status_code, 422)

        with self.assertRaises(HTTPException) as long_error:
            classify_question("q" * 5001)
        self.assertEqual(long_error.exception.status_code, 422)

    def test_ambiguous_question_is_flagged_and_probability_is_a_model_output(self):
        prediction = classify_question(
            "My case involves a landlord and an employer."
        )
        self.assertIn(prediction["predicted_category"], SUPPORTED_CATEGORIES)
        self.assertIsInstance(prediction["is_uncertain"], bool)
        self.assertTrue(prediction["is_uncertain"])
        self.assertTrue(0 <= prediction["confidence"] <= 1)

    def test_model_is_cached_and_missing_artifact_has_clear_error(self):
        from fastapi import HTTPException

        first_model = load_classifier()
        self.assertIs(first_model, load_classifier())

        clear_classifier_cache()
        with patch(
            "app.user.legal_query_classifier.MODEL_PATH",
            Path(tempfile.gettempdir()) / "missing-legal-query-model.joblib",
        ):
            with self.assertRaises(HTTPException) as missing_error:
                load_classifier()
        self.assertEqual(missing_error.exception.status_code, 503)
        self.assertIn("not trained", missing_error.exception.detail)

    def test_classifier_reloads_when_model_file_changes(self):
        first_model = load_classifier()
        original_model_path = MODEL_PATH
        original_bytes = original_model_path.read_bytes()

        with tempfile.TemporaryDirectory() as directory:
            replacement_path = Path(directory) / "replacement-model.joblib"
            replacement_path.write_bytes(original_bytes + b"\n")
            with patch(
                "app.user.legal_query_classifier.MODEL_PATH",
                replacement_path,
            ):
                loaded_model = load_classifier()

        self.assertIsNot(loaded_model, first_model)

    def test_training_data_rejects_unsupported_category(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "questions.csv"
            with path.open("w", encoding="utf-8", newline="") as output:
                writer = csv.writer(output)
                writer.writerow(["question", "category"])
                writer.writerows(
                    [
                        (f"sample question {index}", "Unlisted Category")
                        for index in range(5)
                    ]
                )

            with self.assertRaisesRegex(ValueError, "unsupported categories"):
                load_dataset(path)

    def test_training_data_rejects_insufficient_examples(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "questions.csv"
            with path.open("w", encoding="utf-8", newline="") as output:
                writer = csv.writer(output)
                writer.writerow(["question", "category"])
                writer.writerow(["A landlord kept my deposit.", "Property Law"])
                writer.writerow(["My landlord changed the lock.", "Property Law"])
                writer.writerow(["A third property question.", "Property Law"])
            with self.assertRaisesRegex(ValueError, "at least 4"):
                load_dataset(path)

    def test_public_api_classifies_keywords_without_authentication(self):
        with TestClient(app) as client:
            response = client.post(
                "/api/v1/legal-query/classify",
                json={"question": "murder"},
                headers={"Authorization": "Bearer expired-token"},
            )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["predicted_category"], "Criminal Law")
        self.assertEqual(payload["model_type"], "Legal keyword match")
        self.assertEqual(payload["classification_method"], "keyword_match")
        self.assertEqual(payload["matched_keyword"], "murder")
        self.assertIsNone(payload["confidence"])
    def test_api_classifies_hindi_terms_without_translation(self):
        request = legal_query_classification_routes.LegalQuestionClassificationRequest(
            question="मेरी नौकरी से निकाल दिया",
            language="Hindi",
        )
        with patch.object(
            legal_query_classification_routes,
            "classify_question",
            wraps=legal_query_classification_routes.classify_question,
        ):
            response = legal_query_classification_routes.classify_legal_question(
                request,
            )

        self.assertEqual(response["predicted_category"], "Employment Law")
        self.assertEqual(response["classification_method"], "keyword_match")
        self.assertEqual(response["matched_keyword"], "नौकरी से निकाल")

    def test_api_classifies_kannada_terms_without_relying_on_ollama_translation(self):
        request = legal_query_classification_routes.LegalQuestionClassificationRequest(
            question="ನನ್ನ ಸಹೋದರಿಯ ವಿಚ್ಛೇದನಕ್ಕೆ ಸಹಾಯ ಬೇಕು",
            language="Kannada",
        )
        response = legal_query_classification_routes.classify_legal_question(
            request,
        )

        self.assertEqual(response["predicted_category"], "Family Law")
        self.assertEqual(response["classification_method"], "keyword_match")

    def test_unknown_native_language_text_returns_uncertain_instead_of_ollama_error(self):
        request = legal_query_classification_routes.LegalQuestionClassificationRequest(
            question="ಈ ಪದಗಳಿಗೆ ವರ್ಗ ತಿಳಿದಿಲ್ಲ",
            language="Kannada",
        )
        response = legal_query_classification_routes.classify_legal_question(request)

        self.assertEqual(response["predicted_category"], "General")
        self.assertTrue(response["is_uncertain"])
        self.assertEqual(
            response["classification_method"],
            "multilingual_keyword_fallback",
        )
        self.assertIsNone(response["confidence"])

    def test_legal_chat_accepts_each_language_in_the_public_user_picker(self):
        for language in SUPPORTED_LANGUAGES:
            with self.subTest(language=language):
                request = legalchat_route.LegalChatRequest(
                    question="A legal question",
                    language=language,
                )
                self.assertEqual(request.language, language)

    def test_incomplete_kannada_translation_is_rejected_instead_of_misclassified(self):
        class FakeResponse:
            def raise_for_status(self):
                return None

            def json(self):
                return {"message": {"content": "ನನ್ನ ಸಹೋದರಿಯ ವಿಚ್ಛೇದನ"}}

        class FakeAsyncClient:
            def __init__(self, timeout):
                self.timeout = timeout

            async def __aenter__(self):
                return self

            async def __aexit__(self, *_):
                return False

            async def post(self, *_args, **_kwargs):
                return FakeResponse()

        with patch.object(
            legal_language_support.httpx,
            "AsyncClient",
            FakeAsyncClient,
        ):
            with self.assertRaises(HTTPException) as translation_error:
                asyncio.run(
                    legal_language_support.translate_legal_question_to_english(
                        "ನನ್ನ ಸಹೋದರಿಯ ವಿಚ್ಛೇದನ",
                        "Kannada",
                    )
                )

        self.assertEqual(translation_error.exception.status_code, 502)
        self.assertIn("could not be reliably translated", translation_error.exception.detail)

    def test_api_rejects_empty_and_overlong_questions(self):
        with TestClient(app) as client:
            empty = client.post(
                "/api/v1/legal-query/classify",
                json={"question": "   "},
            )
            overlong = client.post(
                "/api/v1/legal-query/classify",
                json={"question": "x" * 5001},
            )

        self.assertEqual(empty.status_code, 422)
        self.assertEqual(overlong.status_code, 422)

    def test_legal_chat_saves_the_confirmed_category_once_for_token_user(self):
        database = FakeDatabase()
        request = legalchat_route.LegalChatRequest(
            question="My landlord kept the rental deposit.",
            category="Property Law",
        )
        credentials = HTTPAuthorizationCredentials(
            scheme="Bearer",
            credentials="test-token",
        )

        class FakeResponse:
            def raise_for_status(self):
                return None

            def json(self):
                return {"message": {"content": "Review your rental agreement."}}

        class FakeAsyncClient:
            def __init__(self, timeout):
                self.timeout = timeout
                self.payload = None

            async def __aenter__(self):
                return self

            async def __aexit__(self, *_):
                return False

            async def post(self, *_args, **kwargs):
                self.payload = kwargs["json"]
                return FakeResponse()

        fake_client = FakeAsyncClient(timeout=120.0)
        with (
            patch.object(
                legalchat_route.jwt,
                "decode",
                return_value={"sub": "73"},
            ),
            patch.object(
                legalchat_route,
                "retrieve_legal_documents",
                return_value=[
                    {
                        "document_id": "doc-1",
                        "document_title": "Dataset document",
                        "excerpt": "A retrieved excerpt.",
                        "source_verified": False,
                    }
                ],
            ),
            patch.object(
                legalchat_route.httpx,
                "AsyncClient",
                return_value=fake_client,
            ),
        ):
            response = asyncio.run(
                legalchat_route.legal_chat(request, credentials, database)
            )

        self.assertEqual(response["answer"], "Review your rental agreement.")
        prompt = fake_client.payload["messages"][1]["content"]
        self.assertIn("A retrieved excerpt.", prompt)
        self.assertIn("Dataset document: Dataset document", prompt)
        self.assertEqual(response["retrieval_status"], "documents_retrieved")
        self.assertEqual(
            response["retrieved_documents"][0]["document_id"],
            "doc-1",
        )
        self.assertEqual(database.commits, 1)
        self.assertEqual(len(database.inserts), 1)
        self.assertEqual(database.inserts[0]["user_id"], 73)
        self.assertEqual(database.inserts[0]["category"], "Property Law")

    def test_legal_chat_translates_for_retrieval_and_answers_in_selected_language(self):
        database = FakeDatabase()
        request = legalchat_route.LegalChatRequest(
            question="मेरा किराया वापस नहीं मिला",
            language="Hindi",
            category="Property Law",
        )
        ollama_responses = [
            {"message": {"content": "My rent was not returned."}},
            {"message": {"content": "अपने किराये के समझौते की जाँच करें।"}},
        ]
        ollama_payloads = []
        retrieval_questions = []

        class FakeResponse:
            def __init__(self, content):
                self.content = content

            def raise_for_status(self):
                return None

            def json(self):
                return {"message": {"content": self.content}}

        class FakeAsyncClient:
            def __init__(self, timeout):
                self.timeout = timeout

            async def __aenter__(self):
                return self

            async def __aexit__(self, *_):
                return False

            async def post(self, *_args, **kwargs):
                ollama_payloads.append(kwargs["json"])
                response = ollama_responses.pop(0)
                return FakeResponse(response["message"]["content"])

        def fake_retrieve(question):
            retrieval_questions.append(question)
            return [
                {
                    "document_id": "doc-1",
                    "document_title": "Rental document",
                    "excerpt": "A verified test excerpt.",
                    "source_verified": False,
                }
            ]

        with (
            patch.object(
                legalchat_route,
                "retrieve_legal_documents",
                side_effect=fake_retrieve,
            ),
            patch.object(
                legalchat_route.httpx,
                "AsyncClient",
                FakeAsyncClient,
            ),
        ):
            response = asyncio.run(
                legalchat_route.legal_chat(request, None, database)
            )

        self.assertEqual(retrieval_questions, ["My rent was not returned."])
        self.assertEqual(
            response["answer"],
            "अपने किराये के समझौते की जाँच करें।",
        )
        self.assertIn("Reply only in Hindi", ollama_payloads[1]["messages"][0]["content"])
        self.assertIn("A verified test excerpt.", ollama_payloads[1]["messages"][1]["content"])

    def test_consultation_submission_still_saves_for_token_user(self):
        database = FakeDatabase()
        request = consultation_routes.ConsultationRequest(
            lawyer_id=1,
            subject="Family Law",
            description="I need help understanding the agreement.",
            contact_name="Test User",
            contact_email="test@example.com",
            contact_phone="+1 555 010 0000",
            requested_date=datetime(2026, 11, 1),
        )
        credentials = HTTPAuthorizationCredentials(
            scheme="Bearer",
            credentials="test-token",
        )

        with patch.object(
            consultation_routes.jwt,
            "decode",
            return_value={"sub": "73"},
        ):
            with patch.object(consultation_routes, "inspect") as inspector:
                inspector.return_value.get_columns.return_value = [
                    {"name": "is_active"}
                ]
                response = consultation_routes.create_consultation(
                    request,
                    credentials,
                    database,
                )

        self.assertEqual(response["status"], "Pending")
        self.assertEqual(database.commits, 1)
        self.assertEqual(len(database.inserts), 1)
        self.assertEqual(database.inserts[0]["user_id"], 73)
        self.assertEqual(database.inserts[0]["lawyer_id"], 1)

    def test_consultation_submission_requires_authentication(self):
        with TestClient(app) as client:
            response = client.post(
                "/api/v1/consultations",
                json={
                    "lawyer_id": 1,
                    "subject": "Property Law: consultation",
                    "description": "I need help with a rental issue.",
                    "contact_name": "Test User",
                    "contact_email": "test@example.com",
                    "contact_phone": "+1 555 010 0000",
                    "requested_date": "2026-11-01T00:00:00",
                },
            )

        self.assertIn(response.status_code, (401, 403))


if __name__ == "__main__":
    unittest.main()
