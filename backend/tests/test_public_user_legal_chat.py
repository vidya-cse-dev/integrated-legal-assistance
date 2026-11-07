import asyncio
import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from sqlalchemy.exc import IntegrityError

os.environ.update(
    {
        "JWT_SECRET": "public-legal-chat-test-secret-at-least-32-bytes",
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

from app.user import legal_language_support, legalchat_route


class FakeDatabase:
    def rollback(self):
        pass


def create_client(database=None):
    app = FastAPI()
    app.include_router(legalchat_route.router)
    database = database or FakeDatabase()
    app.dependency_overrides[legalchat_route.get_db] = lambda: database
    return TestClient(app)


class PublicUserLegalChatTests(unittest.TestCase):
    def test_auth_user_chat_is_not_inserted_into_legacy_users_history(self):
        class AuthUserDatabase:
            def get(self, model, user_id):
                self.lookup = (model, user_id)
                return SimpleNamespace(is_active=True, role="public_user")

            def execute(self, *_args, **_kwargs):
                raise AssertionError("Auth-user history must not use legacy user IDs.")

            def rollback(self):
                pass

        database = AuthUserDatabase()
        with (
            patch.object(
                legalchat_route.jwt,
                "decode",
                return_value={
                    "sub": "42",
                    "account_source": "auth_users",
                    "role": "public_user",
                },
            ),
            patch.object(legalchat_route, "get_jwt_secret", return_value="secret"),
            patch.object(legalchat_route, "retrieve_legal_documents", return_value=[]),
            patch.object(
                legalchat_route,
                "generate_gemini_text",
                new=AsyncMock(return_value="Please consult an official source."),
            ),
            create_client(database) as client,
        ):
            response = client.post(
                "/api/v1/legal-chat",
                headers={"Authorization": "Bearer valid-token"},
                json={"question": "What should I do?", "language": "English"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["answer"], "Please consult an official source.")
        self.assertFalse(response.json()["history_saved"])
        self.assertIn("not available for this account type", response.json()["history_message"])

    def test_history_integrity_error_does_not_discard_legal_answer(self):
        class LegacyUserDatabase:
            def __init__(self):
                self.execute_count = 0
                self.rollback_count = 0

            def execute(self, *_args, **_kwargs):
                self.execute_count += 1
                if self.execute_count == 1:
                    return SimpleNamespace(first=lambda: (17,))
                raise IntegrityError("insert legal query", {}, Exception("foreign key"))

            def rollback(self):
                self.rollback_count += 1

            def commit(self):
                raise AssertionError("Commit must not run after an insert error.")

        database = LegacyUserDatabase()
        with (
            patch.object(
                legalchat_route.jwt,
                "decode",
                return_value={
                    "sub": "17",
                    "account_source": "users",
                    "role": "public_user",
                },
            ),
            patch.object(legalchat_route, "get_jwt_secret", return_value="secret"),
            patch.object(legalchat_route, "retrieve_legal_documents", return_value=[]),
            patch.object(
                legalchat_route,
                "generate_gemini_text",
                new=AsyncMock(return_value="Please consult an official source."),
            ),
            create_client(database) as client,
        ):
            response = client.post(
                "/api/v1/legal-chat",
                headers={"Authorization": "Bearer valid-token"},
                json={"question": "What should I do?", "language": "English"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["answer"], "Please consult an official source.")
        self.assertFalse(response.json()["history_saved"])
        self.assertIn("could not be saved", response.json()["history_message"])
        self.assertEqual(database.rollback_count, 1)

    def test_chat_generates_grounded_answer_with_sources_and_history(self):
        documents = [
            {
                "document_id": "doc-1",
                "document_title": "Rental Deposit Rules",
                "document_type": "Dataset record",
                "document_jurisdiction": "India",
                "dataset_url": "https://example.test/legal-dataset",
                "excerpt": "Review the terms in the rental agreement.",
                "source_verified": False,
            }
        ]
        generate = AsyncMock(return_value="Review the rental agreement.")
        with (
            patch.object(
                legalchat_route,
                "retrieve_legal_documents",
                return_value=documents,
            ) as retrieve,
            patch.object(legalchat_route, "generate_gemini_text", generate),
            create_client() as client,
        ):
            response = client.post(
                "/api/v1/legal-chat",
                json={
                    "question": "What if the landlord still refuses?",
                    "language": "English",
                    "category": "Property Law",
                    "history": [
                        {"role": "user", "content": "My landlord kept my deposit."},
                        {"role": "assistant", "content": "Check the rental agreement."},
                    ],
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["answer"], "Review the rental agreement.")
        self.assertEqual(response.json()["answer_language"], "English")
        self.assertEqual(
            response.json()["original_question"],
            "What if the landlord still refuses?",
        )
        self.assertEqual(response.json()["retrieved_documents"], documents)
        self.assertEqual(response.json()["retrieval_status"], "documents_retrieved")
        self.assertIn("My landlord kept my deposit.", retrieve.call_args.args[0])
        self.assertIn("latest question", generate.call_args.args[1])
        self.assertIn("What if the landlord still refuses?", generate.call_args.args[1])
        self.assertIn("Review the terms in the rental agreement.", generate.call_args.args[1])
        self.assertIn("Source URL verification: unverified", generate.call_args.args[1])
        self.assertIn("https://example.test/legal-dataset", generate.call_args.args[1])
        self.assertIn("Review the rental agreement.", response.json()["answer"])

    def test_chat_limits_generation_context_without_dropping_returned_sources(self):
        documents = [
            {
                "document_id": f"doc-{index}",
                "document_title": f"Document {index}",
                "excerpt": f"Excerpt {index}",
            }
            for index in range(5)
        ]
        generate = AsyncMock(return_value="Please share your state and details.")
        with (
            patch.object(
                legalchat_route,
                "retrieve_legal_documents",
                return_value=documents,
            ),
            patch.object(legalchat_route, "generate_gemini_text", generate),
            create_client() as client,
        ):
            response = client.post(
                "/api/v1/legal-chat",
                json={
                    "question": "I want to file a case against my flat owner.",
                    "language": "English",
                    "category": "Property Law",
                },
            )

        prompt = generate.call_args.args[1]
        self.assertIn("Document 0", prompt)
        self.assertIn("Document 1", prompt)
        self.assertIn("Document 2", prompt)
        self.assertNotIn("Document 3", prompt)
        self.assertNotIn("Document 4", prompt)
        self.assertEqual(generate.call_args.kwargs["max_output_tokens"], 256)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["retrieved_documents"], documents)

    def test_chat_keeps_concise_grounding_guidance_across_supported_languages(self):
        scenarios = (
            (
                "English",
                "How can I check my next hearing date?",
                "How can I check my next hearing date?",
                "Check your case status using its case number.",
            ),
            (
                "English",
                "My landlord says I owe rent, gave me an eviction notice, and a hearing is next week. What should I do?",
                "My landlord says I owe rent, gave me an eviction notice, and a hearing is next week. What should I do?",
                "Keep the notice and payment records, and get local legal help promptly.",
            ),
            (
                "Kannada",
                "ನನ್ನ ಮುಂದಿನ ವಿಚಾರಣೆಯ ದಿನಾಂಕವನ್ನು ಹೇಗೆ ತಿಳಿಯಬಹುದು?",
                "How can I check my next hearing date?",
                "ಪ್ರಕರಣದ ಸಂಖ್ಯೆಯನ್ನು ಬಳಸಿ ನಿಮ್ಮ ಪ್ರಕರಣದ ಸ್ಥಿತಿಯನ್ನು ಪರಿಶೀಲಿಸಿ.",
            ),
            (
                "Kannada",
                "ಮನೆಮಾಲೀಕರು ಬಾಡಿಗೆ ಬಾಕಿ ಇದೆ ಎಂದು ಹೇಳಿ ಮನೆ ಖಾಲಿ ಮಾಡುವ ನೋಟಿಸ್ ನೀಡಿದ್ದಾರೆ. ಮುಂದಿನ ವಾರ ವಿಚಾರಣೆ ಇದೆ. ನಾನು ಏನು ಮಾಡಬೇಕು?",
                "My landlord says I owe rent, gave me an eviction notice, and a hearing is next week. What should I do?",
                "ನೋಟಿಸ್ ಮತ್ತು ಪಾವತಿ ದಾಖಲೆಗಳನ್ನು ಉಳಿಸಿ, ತಕ್ಷಣ ಸ್ಥಳೀಯ ಕಾನೂನು ಸಹಾಯ ಪಡೆಯಿರಿ.",
            ),
            (
                "Hindi",
                "मैं अपनी अगली सुनवाई की तारीख कैसे देखूँ?",
                "How can I check my next hearing date?",
                "मामले की संख्या से अपने मुकदमे की स्थिति देखें।",
            ),
            (
                "Hindi",
                "मकान मालिक किराया बकाया बताकर बेदखली का नोटिस दे रहा है और अगले हफ्ते सुनवाई है। मुझे क्या करना चाहिए?",
                "My landlord says I owe rent, gave me an eviction notice, and a hearing is next week. What should I do?",
                "नोटिस और भुगतान के रिकॉर्ड रखें और तुरंत स्थानीय कानूनी मदद लें।",
            ),
        )
        retrieved_documents = [
            {
                "document_id": "doc-1",
                "document_title": "Case Status Guidance",
                "issuing_authority": "Not specified",
                "dataset_url": "https://example.test/dataset",
                "source_verified": False,
                "excerpt": "Use the case number to check the case status.",
            }
        ]
        english_answer = (
            "Use the case number to check the case status. "
            "Keep notices and payment records."
        )
        for language, question, english_question, translated_answer in scenarios:
            with self.subTest(language=language, question=question):
                generate = AsyncMock(return_value=english_answer)
                with (
                    patch.object(
                        legalchat_route,
                        "retrieve_legal_documents",
                        return_value=retrieved_documents,
                    ),
                    patch.object(
                        legalchat_route,
                        "translate_legal_question_to_english",
                        new=AsyncMock(return_value=english_question),
                    ),
                    patch.object(legalchat_route, "generate_gemini_text", generate),
                    patch.object(
                        legalchat_route,
                        "translate_legal_answer_to_language",
                        new=AsyncMock(return_value=translated_answer),
                    ),
                    create_client() as client,
                ):
                    response = client.post(
                        "/api/v1/legal-chat",
                        json={"question": question, "language": language},
                    )

                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["answer"], translated_answer)
                self.assertEqual(response.json()["answer_language"], language)
                system_instruction, prompt = generate.call_args.args
                self.assertIn("100-150 words", system_instruction)
                self.assertIn("2-3 brief practical steps", system_instruction)
                self.assertIn("exact reference and relevance are supported", system_instruction)
                self.assertIn("exact URL is provided and marked verified", system_instruction)
                self.assertIn("at most one focused question", system_instruction)
                self.assertIn("original question in the selected language defines", system_instruction)
                self.assertIn("directly address the original question", system_instruction)
                self.assertIn(english_question, prompt)
                self.assertIn("Source URL verification: unverified", prompt)
                self.assertEqual(generate.call_args.kwargs["max_output_tokens"], 256)

    def test_question_translation_prompt_preserves_the_original_question(self):
        with patch.object(
            legal_language_support,
            "generate_gemini_text",
            new=AsyncMock(return_value="How can I check my next hearing date?"),
        ) as generate:
            translated = asyncio.run(
                legal_language_support.translate_legal_question_to_english(
                    "ನನ್ನ ಮುಂದಿನ ವಿಚಾರಣೆಯ ದಿನಾಂಕವನ್ನು ಹೇಗೆ ತಿಳಿಯಬಹುದು?",
                    "Kannada",
                )
            )

        self.assertEqual(translated, "How can I check my next hearing date?")
        system_instruction = generate.call_args.args[0]
        self.assertIn("translate the question as a question", system_instruction)
        self.assertIn("do not answer it", system_instruction)
        self.assertIn("rather than replacing it with a different legal issue", system_instruction)

    def test_selected_language_translates_question_and_answer_and_preserves_sources(self):
        documents = [{"document_id": "doc-2", "document_title": "Rental Act"}]
        generate = AsyncMock(return_value="Review the rental agreement.")
        with (
            patch.object(
                legalchat_route,
                "retrieve_legal_documents",
                return_value=documents,
            ) as retrieve,
            patch.object(
                legalchat_route,
                "translate_legal_question_to_english",
                new=AsyncMock(return_value="My landlord kept the deposit."),
            ),
            patch.object(legalchat_route, "generate_gemini_text", generate),
            patch.object(
                legalchat_route,
                "translate_legal_answer_to_language",
                new=AsyncMock(return_value="ಕಿರಾಯಿಯ ಒಪ್ಪಂದವನ್ನು ಪರಿಶೀಲಿಸಿ."),
            ),
            create_client() as client,
        ):
            response = client.post(
                "/api/v1/legal-chat",
                json={
                    "question": "ನನ್ನ ಮನೆ ಮಾಲೀಕರು ಠೇವಣಿ ಹಿಂತಿರುಗಿಸಲಿಲ್ಲ",
                    "language": "Kannada",
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["answer"], "ಕಿರಾಯಿಯ ಒಪ್ಪಂದವನ್ನು ಪರಿಶೀಲಿಸಿ.")
        self.assertEqual(response.json()["answer_language"], "Kannada")
        self.assertEqual(response.json()["retrieved_documents"], documents)
        self.assertEqual(retrieve.call_args.args[0], "My landlord kept the deposit.")
        self.assertIn("Never use outside knowledge", generate.call_args.args[0])
        self.assertIn("Rental Act", generate.call_args.args[1])

    def test_gemini_errors_are_sanitized_for_the_user(self):
        generate = AsyncMock(
            side_effect=HTTPException(
                status_code=503,
                detail="Cannot connect to Gemini. Check the backend network connection and try again.",
            )
        )
        with (
            patch.object(
                legalchat_route,
                "retrieve_legal_documents",
                return_value=[],
            ),
            patch.object(legalchat_route, "generate_gemini_text", generate),
            create_client() as client,
        ):
            response = client.post(
                "/api/v1/legal-chat",
                json={"question": "What can I do?", "language": "English"},
            )

        self.assertEqual(response.status_code, 503)
        self.assertNotIn("private connection details", response.text)

    def test_unusable_selected_language_translation_returns_an_error(self):
        with (
            patch.object(legalchat_route, "retrieve_legal_documents", return_value=[]),
            patch.object(
                legalchat_route,
                "generate_gemini_text",
                new=AsyncMock(return_value="Review the rental agreement."),
            ),
            patch.object(
                legalchat_route,
                "translate_legal_question_to_english",
                new=AsyncMock(return_value="My landlord refused to return my deposit."),
            ),
            patch.object(
                legalchat_route,
                "translate_legal_answer_to_language",
                new=AsyncMock(
                    side_effect=HTTPException(
                        status_code=502,
                        detail="Gemini did not return a reliable Kannada translation.",
                    )
                ),
            ),
            create_client() as client,
        ):
            response = client.post(
                "/api/v1/legal-chat",
                json={
                    "question": "ನನ್ನ ಮನೆ ಮಾಲೀಕರು ಠೇವಣಿ ಹಿಂತಿರುಗಿಸಲಿಲ್ಲ",
                    "language": "Kannada",
                },
            )

        self.assertEqual(response.status_code, 502)
        self.assertIn("reliable Kannada translation", response.json()["detail"])

    def test_health_check_reports_configured_model_access(self):
        with (
            patch.object(
                legalchat_route,
                "check_gemini_health",
                new=AsyncMock(
                    return_value={
                        "status": "healthy",
                        "model": "gemini-3.5-flash-lite",
                        "model_available": True,
                        "message": "Gemini API is reachable.",
                    }
                ),
            ),
            create_client() as client,
        ):
            response = client.get("/api/v1/legal-chat/health")

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["model_available"])

    def test_health_check_returns_unavailable_without_api_access(self):
        with (
            patch.object(
                legalchat_route,
                "check_gemini_health",
                new=AsyncMock(
                    return_value={
                        "status": "unavailable",
                        "model": "gemini-3.5-flash-lite",
                        "model_available": False,
                        "message": "Gemini API key is not configured.",
                    }
                ),
            ),
            create_client() as client,
        ):
            response = client.get("/api/v1/legal-chat/health")

        self.assertEqual(response.status_code, 503)
        self.assertFalse(response.json()["model_available"])


if __name__ == "__main__":
    unittest.main()
