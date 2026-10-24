
import pandas as pd
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
INPUT_FILE = BASE_DIR / "cleaned" / "justice_2018_duration_clean.csv"
OUTPUT_DIR = BASE_DIR / "cleaned"

df = pd.read_csv(INPUT_FILE)

# Convert date columns and numeric duration safely.
df["date_of_filing"] = pd.to_datetime(
    df["date_of_filing"], errors="coerce"
)
df["date_of_decision"] = pd.to_datetime(
    df["date_of_decision"], errors="coerce"
)
df["duration_days"] = pd.to_numeric(
    df["duration_days"], errors="coerce"
)

future = df[df["future_decision_review"].astype(str).str.lower() == "true"]
long_duration = df[
    df["long_duration_review"].astype(str).str.lower() == "true"
]

columns = [
    "ddl_case_id",
    "disp_name_description",
    "date_of_filing",
    "date_of_decision",
    "duration_days",
    "future_decision_review",
    "long_duration_review",
]

print("\n=== FUTURE-DATED DECISIONS ===")
print(f"Count: {len(future)}")
if not future.empty:
    print(future[columns].to_string(index=False))

print("\n=== DURATIONS OVER 50 YEARS ===")
print(f"Count: {len(long_duration)}")
if not long_duration.empty:
    print(long_duration[columns].to_string(index=False))

print("\n=== ZERO-DAY DURATION BREAKDOWN ===")
zero_day = df[df["duration_days"] == 0]
print(f"Total zero-day records: {len(zero_day):,}")
print(
    zero_day["disp_name_description"]
    .value_counts()
    .head(15)
    .to_string()
)

# Save review lists separately; do not modify the cleaned dataset.
future.to_csv(
    OUTPUT_DIR / "future_decision_review.csv", index=False
)
long_duration.to_csv(
    OUTPUT_DIR / "long_duration_review.csv", index=False
)

print("\nReview files saved. Original cleaned dataset was not modified.")
