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

from app.user import gemini_service, legal_language_support, legalchat_route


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
    def test_application_navigation_uses_the_existing_lawyer_search_route(self):
        with (
            patch.object(legalchat_route, "retrieve_legal_documents") as retrieve,
            patch.object(
                legalchat_route,
                "generate_gemini_text",
                new=AsyncMock(),
            ) as generate,
            create_client() as client,
        ):
            response = client.post(
                "/api/v1/legal-chat",
                json={
                    "question": "How can I find a lawyer in NyayaMarga?",
                    "language": "English",
                    "application_assistant": True,
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertIn("[Find a Lawyer](/lawyers.html)", response.json()["answer"])
        self.assertEqual(
            response.json()["retrieval_status"],
            "not_applicable",
        )
        retrieve.assert_not_called()
        generate.assert_not_awaited()

    def test_guest_consultation_guidance_offers_login_and_signup(self):
        with (
            patch.object(legalchat_route, "retrieve_legal_documents") as retrieve,
            patch.object(
                legalchat_route,
                "generate_gemini_text",
                new=AsyncMock(),
            ) as generate,
            create_client() as client,
        ):
            response = client.post(
                "/api/v1/legal-chat",
                json={
                    "question": "How can I book a consultation in NyayaMarga?",
                    "language": "English",
                    "application_assistant": True,
                },
            )

        self.assertEqual(response.status_code, 200)
        answer = response.json()["answer"]
        self.assertIn("[Log in](/auth.html?next=%2Fconsultation.html)", answer)
        self.assertIn(
            "[Sign up](/auth.html?mode=signup&next=%2Fconsultation.html)",
            answer,
        )
        retrieve.assert_not_called()
        generate.assert_not_awaited()

    def test_lawyer_recommendation_returns_category_for_directory_lookup(self):
        with (
            patch.object(legalchat_route, "retrieve_legal_documents") as retrieve,
            patch.object(
                legalchat_route,
                "generate_gemini_text",
                new=AsyncMock(),
            ) as generate,
            create_client() as client,
        ):
            response = client.post(
                "/api/v1/legal-chat",
                json={
                    "question": "Can you recommend a family law lawyer in NyayaMarga?",
                    "language": "English",
                    "application_assistant": True,
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["application_action"],
            {"type": "lawyer_recommendation", "category": "Family Law"},
        )
        self.assertIn("Family Law profiles", response.json()["answer"])
        self.assertIn("[Browse all lawyers](/lawyers.html)", response.json()["answer"])
        retrieve.assert_not_called()
        generate.assert_not_awaited()

    def test_application_navigation_mode_does_not_change_main_legal_chat(self):
        generate = AsyncMock(return_value="Please share more details about your legal issue.")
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
                json={
                    "question": "How can I find a lawyer for my case?",
                    "language": "English",
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["answer"],
            "Please share more details about your legal issue.",
        )
        self.assertNotIn("application_action", response.json())
        generate.assert_awaited_once()

    def test_application_faqs_use_the_existing_model_with_verified_context(self):
        questions = [
            "What is NyayaMarga?",
            "How does NyayaMarga work?",
            "What services are available?",
            "How do I create an account?",
            "How can I check my legal rights?",
            "Is my personal information secure?",
            "Can I use NyayaMarga for free?",
        ]
        for question in questions:
            with self.subTest(question=question):
                generate = AsyncMock(
                    return_value="NyayaMarga provides general legal information."
                )
                with (
                    patch.object(
                        legalchat_route,
                        "retrieve_legal_documents",
                        return_value=[],
                    ),
                    patch.object(
                        legalchat_route,
                        "generate_gemini_text",
                        generate,
                    ),
                    create_client() as client,
                ):
                    response = client.post(
                        "/api/v1/legal-chat",
                        json={
                            "question": question,
                            "language": "English",
                            "application_assistant": True,
                        },
                    )

                self.assertEqual(response.status_code, 200)
                self.assertIn(
                    "NyayaMarga provides general legal information.",
                    response.json()["answer"],
                )
                generate.assert_awaited_once()
                system_prompt = generate.await_args.args[0]
                self.assertIn("Lawyers may set consultation fees", system_prompt)
                self.assertIn(
                    "NyayaMarga does not specify a platform usage price",
                    system_prompt,
                )
                self.assertIn("Passwords are stored as hashes", system_prompt)
                self.assertIn(
                    "say you cannot confirm it",
                    system_prompt,
                )

    def test_application_intents_link_only_to_existing_user_pages(self):
        expected = {
            "lawyer_search": "/lawyers.html",
            "consultation_booking": "/consultation.html",
            "legal_query_submission": "/legal-query.html",
            "legal_query_results": "/dashboard.html",
            "profile_access": "/profile.html",
            "consultation_tracking": "/dashboard.html",
            "unsupported_platform_feature": "/legal-query.html",
        }
        questions = {
            "lawyer_search": "How can I find a lawyer?",
            "consultation_booking": "How do I book a consultation?",
            "legal_query_submission": "How can I ask a legal question?",
            "legal_query_results": "How can I view my submitted legal queries?",
            "profile_access": "Where can I access my profile?",
            "consultation_tracking": "How can I track consultation requests?",
            "unsupported_platform_feature": (
                "Can I track court case status in NyayaMarga?"
            ),
        }

        for intent, question in questions.items():
            with self.subTest(intent=intent):
                detected = legalchat_route._detect_application_intent(question)
                self.assertEqual(detected, intent)
                _, link = legalchat_route._application_navigation_response(intent)
                self.assertIn(expected[intent], link)

        self.assertEqual(
            legalchat_route._detect_application_intent(
                "Does NyayaMarga have video consultations?"
            ),
            "unsupported_platform_feature",
        )

    def test_auth_user_chat_saves_answer_to_auth_user_history(self):
        class AuthUserDatabase:
            def __init__(self):
                self.insert = None
                self.committed = False

            def get(self, model, user_id):
                self.lookup = (model, user_id)
                return SimpleNamespace(is_active=True, role="public_user")

            def execute(self, statement, params):
                self.insert = (str(statement), params)

            def commit(self):
                self.committed = True

            def rollback(self):
                pass

        database = AuthUserDatabase()
        answer = "Please consult an official source."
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
                new=AsyncMock(return_value=answer),
            ),
            create_client(database) as client,
        ):
            response = client.post(
                "/api/v1/legal-chat",
                headers={"Authorization": "Bearer valid-token"},
                json={"question": "What should I do?", "language": "English"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["answer"], answer)
        self.assertTrue(response.json()["history_saved"])
        self.assertTrue(database.committed)
        self.assertIn("auth_user_id", database.insert[0])
        self.assertEqual(database.insert[1]["user_id"], 42)
        self.assertEqual(database.insert[1]["answer"], answer)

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
        self.assertEqual(generate.call_args.kwargs["max_output_tokens"], 700)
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
                        json={
                            "question": question,
                            "language": language,
                            "application_assistant": True,
                        },
                    )

                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["answer"], translated_answer)
                self.assertEqual(response.json()["answer_language"], language)
                system_instruction, prompt = generate.call_args.args
                self.assertIn("Lawyer Search (/lawyers.html)", system_instruction)
                self.assertIn("never invent profiles", system_instruction)
                self.assertIn("180-300 word response", system_instruction)
                self.assertIn("What this means", system_instruction)
                self.assertIn("Important points", system_instruction)
                self.assertIn("What to do next", system_instruction)
                self.assertIn("2-4 numbered practical steps", system_instruction)
                self.assertIn("exact reference and relevance are supported", system_instruction)
                self.assertIn("exact URL is provided and marked verified", system_instruction)
                self.assertIn("at most one focused question", system_instruction)
                self.assertIn("original question in the selected language defines", system_instruction)
                self.assertIn("directly address the original question", system_instruction)
                self.assertIn(english_question, prompt)
                self.assertIn("Source URL verification: unverified", prompt)
                self.assertEqual(generate.call_args.kwargs["max_output_tokens"], 700)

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

    def test_unexpected_chat_errors_log_safe_diagnostics(self):
        question = "my private legal question"
        api_key = "private-api-key"
        identity_header = "private-identity-header"
        access_token = "ya29.private-access-token"
        credential = "private-credential"

        class BadRequestError(Exception):
            pass

        generate = AsyncMock(
            side_effect=BadRequestError(
                f"Bad request for {question}; key={api_key}; "
                f"Authorization: Bearer {access_token}; "
                f"X-IDENTITY-HEADER: {identity_header}; "
                f"credentials={credential}"
            )
        )
        with (
            patch.object(legalchat_route, "retrieve_legal_documents", return_value=[]),
            patch.object(
                legalchat_route,
                "translate_legal_question_to_english",
                new=AsyncMock(side_effect=lambda text, _language: text),
            ),
            patch.object(legalchat_route, "generate_gemini_text", generate),
            patch.object(gemini_service, "GEMINI_API_KEY", api_key),
            patch.object(gemini_service, "IDENTITY_HEADER", identity_header),
            self.assertLogs(legalchat_route.logger, level="ERROR") as captured,
            create_client() as client,
        ):
            response = client.post(
                "/api/v1/legal-chat",
                json={"question": question, "language": "English"},
            )

        self.assertEqual(response.status_code, 500)
        self.assertEqual(
            response.json()["detail"],
            "The legal assistance service could not complete this request.",
        )
        diagnostic = "\n".join(captured.output)
        self.assertIn("BadRequestError", diagnostic)
        self.assertIn("Bad request for [REDACTED]", diagnostic)
        for secret in (question, api_key, identity_header, access_token, credential):
            self.assertNotIn(secret, diagnostic)
        self.assertNotIn("Authorization: Bearer", diagnostic)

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
