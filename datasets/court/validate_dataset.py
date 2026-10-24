
import csv
from collections import Counter
from datetime import date, datetime
from pathlib import Path

DATASET = Path(__file__).with_name("court_admin_historical_case_dataset.csv")

with DATASET.open("r", encoding="utf-8-sig", newline="") as file:
    rows = list(csv.DictReader(file))

print("TOTAL RECORDS:", len(rows))

print("\nMISSING VALUES")
for column in rows[0]:
    missing = sum(not (row.get(column) or "").strip() for row in rows)
    print(f"{column}: {missing}")

print("\nCASE STATUS COUNTS")
print(Counter(row["case_status"] for row in rows))

print("\nCASE COMPLEXITY COUNTS")
print(Counter(row["case_complexity"] for row in rows))

date_fields = [
    "filing_date",
    "last_hearing_date",
    "next_hearing_date",
    "disposal_date",
]

invalid_dates = Counter()
future_dates = Counter()
date_order_issues = Counter()
today = date.today()

def parse_date(value):
    if not value:
        return None
    return datetime.strptime(value, "%Y-%m-%d").date()

for row in rows:
    parsed = {}

    for field in date_fields:
        try:
            parsed[field] = parse_date(row[field])
        except (ValueError, TypeError):
            invalid_dates[field] += 1
            parsed[field] = None

        if parsed.get(field) and parsed[field] > today:
            future_dates[field] += 1

    filing = parsed["filing_date"]
    last_hearing = parsed["last_hearing_date"]
    next_hearing = parsed["next_hearing_date"]
    disposal = parsed["disposal_date"]

    if filing and last_hearing and last_hearing < filing:
        date_order_issues["last hearing before filing"] += 1

    if filing and disposal and disposal < filing:
        date_order_issues["disposal before filing"] += 1

    if last_hearing and disposal and disposal < last_hearing:
        date_order_issues["disposal before last hearing"] += 1

    if filing and next_hearing and next_hearing < filing:
        date_order_issues["next hearing before filing"] += 1

print("\nINVALID DATE COUNTS")
print(dict(invalid_dates))

print("\nDATES AFTER TODAY")
print(dict(future_dates))

print("\nDATE ORDER ISSUES")
print(dict(date_order_issues))

print("\nSTATUS vs DURATION/DISPOSAL")
for status in sorted({row["case_status"] for row in rows}):
    group = [row for row in rows if row["case_status"] == status]
    durations = [
        float(row["actual_case_duration_months"])
        for row in group
        if row["actual_case_duration_months"].strip()
    ]
    disposals = sum(bool(row["disposal_date"].strip()) for row in group)

    print(
        f"{status}: total={len(group)}, "
        f"duration_present={len(durations)}, "
        f"disposal_date_present={disposals}"
    )

print("\nDURATION VALUE CHECK")
durations = [
    float(row["actual_case_duration_months"])
    for row in rows
    if row["actual_case_duration_months"].strip()
]
print("Count:", len(durations))
print("Minimum:", min(durations))
print("Maximum:", max(durations))
print("Zero or negative:", sum(value <= 0 for value in durations))

print("\nDURATION vs DATE CHECK")

differences = []
for row in rows:
    if not row["actual_case_duration_months"].strip():
        continue

    filing = datetime.strptime(row["filing_date"], "%Y-%m-%d").date()
    disposal = datetime.strptime(row["disposal_date"], "%Y-%m-%d").date()
    recorded_duration = float(row["actual_case_duration_months"])

    date_duration = (disposal - filing).days / 30.4375
    differences.append(abs(recorded_duration - date_duration))

print("Records checked:", len(differences))
print("Average absolute difference (months):",
      round(sum(differences) / len(differences), 2))
print("Records differing by more than 2 months:",
      sum(value > 2 for value in differences))
print("Records differing by more than 6 months:",
      sum(value > 6 for value in differences))
