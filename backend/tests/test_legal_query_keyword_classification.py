import unittest
from unittest.mock import patch

from app.user.legal_query_classifier import (
    _match_legal_keyword,
    classify_question,
)


class LegalQueryKeywordClassificationTests(unittest.TestCase):
    def test_single_high_signal_keywords_map_to_their_legal_categories(self):
        examples = {
            "murder": "Criminal Law",
            "I was murdered": "Criminal Law",
            "divorce": "Family Law",
            "landlord": "Property Law",
            "salary": "Employment Law",
            "refund": "Consumer Rights",
            "phishing": "Cyber Law",
        }

        for keyword, category in examples.items():
            with self.subTest(keyword=keyword):
                self.assertEqual(_match_legal_keyword(keyword)[0], category)

    def test_flat_and_apartment_owner_phrases_map_to_property_law(self):
        examples = (
            "I want to case on my flat owner.",
            "What legal action can I take against my flat owner?",
            "The owner of my apartment is refusing to return the deposit.",
            "My house owner changed the locks without notice.",
        )

        for question in examples:
            with self.subTest(question=question):
                matched = _match_legal_keyword(question)
                self.assertIsNotNone(matched)
                self.assertEqual(matched[0], "Property Law")

    def test_specific_phrase_wins_over_a_generic_keyword(self):
        self.assertEqual(
            _match_legal_keyword("I was targeted by online fraud."),
            ("Cyber Law", "online fraud"),
        )
        self.assertEqual(
            _match_legal_keyword("This person stole my identity."),
            ("Cyber Law", "stole my identity"),
        )

    def test_keyword_matching_uses_word_boundaries(self):
        self.assertIsNone(_match_legal_keyword("murderous behavior"))

    def test_kannada_legal_terms_map_to_their_categories(self):
        examples = {
            "ನನ್ನ ಸಹೋದರಿಯ ವಿಚ್ಛೇದನಕ್ಕೆ ಸಹಾಯ ಬೇಕು": "Family Law",
            "ನನ್ನ ತಂದೆಯ ಜಮೀನು ವಿವಾದ": "Property Law",
            "ನನ್ನ ಸಂಬಳ ಪಾವತಿಸಿಲ್ಲ": "Employment Law",
            "ಕಂಪನಿಯು ಯಾವುದೇ ಕಾರಣವಿಲ್ಲದೆ ನನ್ನನ್ನು ಕೆಲಸದಿಂದ ತೆಗೆದುಹಾಕಬಹುದೇ?": "Employment Law",
            "ದೋಷಪೂರಿತ ಉತ್ಪನ್ನಕ್ಕೆ ಮರುಪಾವತಿ ಕೊಡಲಿಲ್ಲ": "Consumer Rights",
            "ಯುಪಿಐ ವಂಚನೆ ಬಗ್ಗೆ ದೂರು": "Cyber Law",
            "ಕೊಲೆ ಬೆದರಿಕೆ ಬಂದಿದೆ": "Criminal Law",
        }

        for question, expected_category in examples.items():
            with self.subTest(question=question):
                matched = _match_legal_keyword(question)
                self.assertIsNotNone(matched)
                self.assertEqual(matched[0], expected_category)

    def test_kannada_keyword_match_preserves_the_original_keyword(self):
        result = classify_question("ನನ್ನ ಸಹೋದರಿಯ ವಿಚ್ಛೇದನಕ್ಕೆ ಸಹಾಯ ಬೇಕು")

        self.assertEqual(result["predicted_category"], "Family Law")
        self.assertEqual(result["classification_method"], "keyword_match")
        self.assertEqual(result["matched_keyword"], "ವಿಚ್ಛೇದನ")
        self.assertIsNone(result["confidence"])

    def test_kannada_firing_question_maps_to_employment_law(self):
        question = "ಕಂಪನಿಯು ಯಾವುದೇ ಕಾರಣವಿಲ್ಲದೆ ನನ್ನನ್ನು ಕೆಲಸದಿಂದ ತೆಗೆದುಹಾಕಬಹುದೇ?"
        result = classify_question(question)

        self.assertEqual(result["predicted_category"], "Employment Law")
        self.assertEqual(result["classification_method"], "keyword_match")
        self.assertEqual(result["matched_keyword"], "ಕೆಲಸದಿಂದ ತೆಗೆದುಹಾಕ")

    def test_supported_indic_languages_match_common_employment_terms(self):
        examples = (
            ("मेरी तनख्वाह नहीं मिली", "Hindi"),
            ("माझा पगार मिळाला नाही", "Marathi"),
            ("எனக்கு சம்பளம் தரவில்லை", "Tamil"),
            ("జీతం చెల్లించలేదు", "Telugu"),
            ("ശമ്പളം നൽകിയില്ല", "Malayalam"),
            ("বেতন দেয়নি", "Bengali"),
        )

        for question, language in examples:
            with self.subTest(language=language):
                matched = _match_legal_keyword(question)
                self.assertIsNotNone(matched)
                self.assertEqual(matched[0], "Employment Law")

    def test_cybercrime_is_not_mislabeled_as_general_criminal_law(self):
        examples = (
            "ಸೈಬರ್ ಅಪರಾಧದ ಬಗ್ಗೆ ದೂರು",
            "साइबर अपराध की शिकायत",
            "सायबर गुन्ह्याची तक्रार",
            "சைபர் குற்றம் பற்றி புகார்",
            "సైబర్ నేరం గురించి ఫిర్యాదు",
            "സൈബർ കുറ്റത്തെക്കുറിച്ച് പരാതി",
            "সাইবার অপরাধের অভিযোগ",
        )

        for question in examples:
            with self.subTest(question=question):
                matched = _match_legal_keyword(question)
                self.assertIsNotNone(matched)
                self.assertEqual(matched[0], "Cyber Law")

    def test_keyword_classification_does_not_depend_on_the_trained_model(self):
        with patch(
            "app.user.legal_query_classifier.load_classifier",
            side_effect=AssertionError("keyword match should bypass model fallback"),
        ):
            result = classify_question("murder")

        self.assertEqual(result["predicted_category"], "Criminal Law")
        self.assertEqual(result["classification_method"], "keyword_match")
        self.assertEqual(result["matched_keyword"], "murder")
        self.assertIsNone(result["confidence"])
        self.assertFalse(result["is_uncertain"])


if __name__ == "__main__":
    unittest.main()
