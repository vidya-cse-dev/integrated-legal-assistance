from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import pandas as pd

from app.lawyer.analytics import (
    get_case_categories,
    get_case_trends,
    get_hearing_trends,
    get_overview,
)


class LawyerAnalyticsTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.dataset_path = Path(self.directory.name) / "historical_cases.csv"
        pd.DataFrame(
            [
                {
                    "case_id": "C1",
                    "case_category": "Family",
                    "case_status": "Disposed",
                    "filing_date": "2025-01-01",
                    "disposal_date": "2025-02-01",
                    "last_hearing_date": "2025-01-15",
                    "number_of_hearings": 3,
                    "court_type": "Family Court",
                    "court_level": "District Court",
                    "lawyer_id": None,
                },
                {
                    "case_id": "C2",
                    "case_category": "Criminal",
                    "case_status": "Pending",
                    "filing_date": "2025-01-31",
                    "disposal_date": None,
                    "last_hearing_date": "2025-02-10",
                    "number_of_hearings": 2,
                    "court_type": "Criminal Court",
                    "court_level": "District Court",
                    "lawyer_id": None,
                },
                {
                    "case_id": "C3",
                    "case_category": "Family",
                    "case_status": "Active",
                    "filing_date": "2025-02-01",
                    "disposal_date": None,
                    "last_hearing_date": "2025-02-20",
                    "number_of_hearings": 1,
                    "court_type": "Family Court",
                    "court_level": "High Court",
                    "lawyer_id": None,
                },
                {
                    "case_id": "C4",
                    "case_category": "Family",
                    "case_status": "Settled",
                    "filing_date": "2025-02-15",
                    "disposal_date": "2027-01-01",
                    "last_hearing_date": "2027-01-01",
                    "number_of_hearings": 4,
                    "court_type": "Family Court",
                    "court_level": "Tribunal",
                    "lawyer_id": None,
                },
            ]
        ).to_csv(self.dataset_path, index=False)
        self.as_of_date = date(2026, 11, 10)

    def test_overview_uses_source_rows_and_excludes_future_duration(self):
        report = get_overview(self.dataset_path, self.as_of_date)
        self.assertEqual(report["total_cases"], 4)
        self.assertEqual(report["pending_cases"], 1)
        self.assertEqual(report["ongoing_cases"], 1)
        self.assertEqual(report["completed_cases"], 2)
        self.assertEqual(report["average_duration_days"], 31)
        self.assertEqual(report["duration_case_count"], 1)
        self.assertEqual(report["source"]["rows_with_lawyer_attribution"], 0)
        self.assertEqual(report["court_type_distribution"][0]["label"], "Family Court")

    def test_trends_are_derived_from_valid_dates(self):
        report = get_case_trends(self.dataset_path, self.as_of_date)
        self.assertEqual(
            report["trends"],
            [
                {"month": "2025-01", "filed": 2, "disposed": 0},
                {"month": "2025-02", "filed": 2, "disposed": 1},
            ],
        )
        self.assertEqual(report["future_disposal_dates_excluded"], 1)
        self.assertEqual(report["future_filing_dates_excluded"], 0)

    def test_categories_and_hearing_trends_use_available_columns_only(self):
        categories = get_case_categories(self.dataset_path)
        self.assertEqual(
            categories["categories"],
            [
                {"label": "Family", "count": 3},
                {"label": "Criminal", "count": 1},
            ],
        )
        hearings = get_hearing_trends(self.dataset_path, self.as_of_date)
        self.assertEqual(hearings["total_reported_hearings"], 6)
        self.assertEqual(hearings["cases_with_hearing_date"], 3)
        self.assertEqual(hearings["future_last_hearing_dates_excluded"], 1)
        self.assertIn("not an event-level", hearings["note"])


if __name__ == "__main__":
    unittest.main()
