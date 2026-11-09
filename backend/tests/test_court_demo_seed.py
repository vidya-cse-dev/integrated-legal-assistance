import unittest

from app.admin.court_demo_seed import (
    CASE_FIELDS,
    DEMO_COURT,
    build_demo_cases,
    build_demo_dataset_cases,
)


class CourtDemoSeedTests(unittest.TestCase):
    def test_demo_records_are_synthetic_and_exercise_source_deduplication(self):
        manual_cases = build_demo_cases()
        uploaded_cases = build_demo_dataset_cases()
        manual_numbers = {case["case_number"] for case in manual_cases}
        uploaded_numbers = {case["case_number"] for case in uploaded_cases}

        self.assertEqual(len(manual_cases), 6)
        self.assertEqual(len(uploaded_cases), 6)
        self.assertEqual(len(manual_numbers), len(manual_cases))
        self.assertEqual(len(uploaded_numbers), len(uploaded_cases))
        self.assertEqual(len(manual_numbers & uploaded_numbers), 2)
        self.assertEqual(len(uploaded_numbers - manual_numbers), 4)
        self.assertTrue(all(case["case_number"].startswith("DEMO-") for case in manual_cases + uploaded_cases))
        self.assertTrue(all(case["court_name"] == DEMO_COURT for case in manual_cases + uploaded_cases))
        self.assertTrue(all(set(case) == set(CASE_FIELDS) for case in uploaded_cases))


if __name__ == "__main__":
    unittest.main()
