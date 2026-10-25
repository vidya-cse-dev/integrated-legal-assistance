
import pandas as pd
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
INPUT_FILE = BASE_DIR / "cleaned" / "justice_2018_duration_clean.csv"
OUTPUT_FILE = BASE_DIR / "cleaned" / "justice_2018_training_candidate.csv"
REPORT_FILE = BASE_DIR / "cleaned" / "duration_training_candidate_report.txt"

CUTOFF = pd.Timestamp("2026-10-24")

df = pd.read_csv(INPUT_FILE)

df["date_of_decision"] = pd.to_datetime(
    df["date_of_decision"], errors="coerce"
)
df["duration_days"] = pd.to_numeric(
    df["duration_days"], errors="coerce"
)

before = len(df)

# Exclude only decisions after the review cutoff.
# Keep zero-day and long-duration cases flagged for further review.
future_mask = df["date_of_decision"] > CUTOFF
candidate = df.loc[~future_mask].copy()

candidate.to_csv(OUTPUT_FILE, index=False)

zero_day_count = int((candidate["duration_days"] == 0).sum())
long_count = int(
    candidate["long_duration_review"]
    .astype(str).str.lower().eq("true").sum()
)

report = [
    "DURATION TRAINING CANDIDATE REPORT",
    f"Review cutoff: {CUTOFF.date()}",
    f"Input rows: {before:,}",
    f"Rows excluded for future decision dates: {int(future_mask.sum()):,}",
    f"Candidate rows: {len(candidate):,}",
    f"Zero-day durations retained: {zero_day_count:,}",
    f"Long-duration records retained for review: {long_count:,}",
    "",
    "Important:",
    "This is a candidate dataset, not final approval for model training.",
    "Zero-day and long-duration cases remain included pending validation.",
    "The source dataset's observation cutoff is not verified.",
]

REPORT_FILE.write_text("\n".join(report), encoding="utf-8")
print("\n".join(report))
print(f"\nCandidate CSV: {OUTPUT_FILE}")
print(f"Report: {REPORT_FILE}")
