
import csv
import io
import json
import tarfile
import zipfile
from collections import Counter
from datetime import date
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
ARCHIVE_PATH = BASE_DIR / "justice_data.zip"
OUTPUT_DIR = BASE_DIR / "cleaned"

OUTPUT_CSV = OUTPUT_DIR / "justice_2018_duration_clean.csv"
REPORT_JSON = OUTPUT_DIR / "justice_2018_cleaning_report.json"

CASE_ARCHIVE = "csv/cases/cases.tar.gz"
KEY_ARCHIVE = "csv/keys/keys.tar.gz"
CASE_FILE = "cases_2018.csv"
DISPOSITION_KEY_FILE = "disp_name_key.csv"

# Initial candidate outcomes for duration analysis.
# These are provisional modeling choices, not definitive legal classifications.
CANDIDATE_DISPOSITIONS = {
    "4", "5", "6", "7", "13", "15", "16", "18",
    "20", "21", "23", "24", "25", "26", "28",
    "31", "32", "36", "37", "38", "40", "42",
    "46", "50", "52",
}

# Dates after this point are flagged for review.
# This is a working cutoff, not a verified source observation cutoff.
REVIEW_CUTOFF = date(2026, 10, 24)

LONG_DURATION_DAYS = 365 * 50


def parse_date(value):
    if not value:
        return None

    value = value.strip()

    if value in ("", "-9999"):
        return None

    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def decoded_lines(binary_file):
    while True:
        raw_line = binary_file.readline()
        if not raw_line:
            break
        yield raw_line.decode("utf-8", errors="replace")


def load_dispositions(archive):
    mapping = {}

    with archive.open(KEY_ARCHIVE, "r") as compressed:
        with tarfile.open(fileobj=compressed, mode="r|gz") as tar:
            for member in tar:
                if Path(member.name).name != DISPOSITION_KEY_FILE:
                    continue

                file_obj = tar.extractfile(member)
                if file_obj is None:
                    raise RuntimeError(
                        "Could not read disposition lookup."
                    )

                with file_obj:
                    reader = csv.DictReader(decoded_lines(file_obj))
                    for row in reader:
                        if row.get("year") == "2018":
                            code = row.get("disp_name", "").strip()
                            mapping[code] = row.get(
                                "disp_name_s", "unknown"
                            ).strip()
                break

    if not mapping:
        raise RuntimeError(
            "No 2018 disposition mappings were found."
        )

    return mapping


def main():
    if not ARCHIVE_PATH.exists():
        raise FileNotFoundError(
            f"Dataset not found: {ARCHIVE_PATH}"
        )

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    report = {
        "source": str(ARCHIVE_PATH),
        "source_case_file": CASE_FILE,
        "year": 2018,
        "review_cutoff": REVIEW_CUTOFF.isoformat(),
        "cutoff_note": (
            "Working review cutoff only; the source observation cutoff "
            "has not been verified."
        ),
        "candidate_dispositions": sorted(CANDIDATE_DISPOSITIONS),
        "rows_scanned": 0,
        "included_rows": 0,
        "excluded_reasons": {},
        "disposition_counts": {},
        "future_decision_review_count": 0,
        "zero_day_count": 0,
        "long_duration_review_count": 0,
        "duration_days": {},
    }

    excluded = Counter()
    disposition_counts = Counter()
    duration_values = []
    included = 0
    future_review_count = 0
    zero_day_count = 0
    long_duration_count = 0
    case_found = False

    print("Loading disposition lookup...")

    with zipfile.ZipFile(ARCHIVE_PATH, "r") as archive:
        disposition_map = load_dispositions(archive)
        print(f"Loaded {len(disposition_map)} disposition codes.")

        with archive.open(CASE_ARCHIVE, "r") as compressed:
            with tarfile.open(fileobj=compressed, mode="r|gz") as tar:
                for member in tar:
                    if Path(member.name).name != CASE_FILE:
                        continue

                    case_found = True
                    file_obj = tar.extractfile(member)

                    if file_obj is None:
                        raise RuntimeError(
                            "Could not read cases_2018.csv."
                        )

                    with file_obj, OUTPUT_CSV.open(
                        "w", newline="", encoding="utf-8"
                    ) as output:
                        reader = csv.DictReader(decoded_lines(file_obj))

                        fields = [
                            "ddl_case_id",
                            "year",
                            "state_code",
                            "dist_code",
                            "court_no",
                            "cino",
                            "judge_position",
                            "female_defendant",
                            "female_petitioner",
                            "female_adv_def",
                            "female_adv_pet",
                            "type_name",
                            "purpose_name",
                            "disp_name",
                            "disp_name_description",
                            "date_of_filing",
                            "date_of_decision",
                            "duration_days",
                            "duration_months",
                            "future_decision_review",
                            "long_duration_review",
                        ]

                        writer = csv.DictWriter(
                            output, fieldnames=fields
                        )
                        writer.writeheader()

                        for row in reader:
                            report["rows_scanned"] += 1

                            if report["rows_scanned"] % 500000 == 0:
                                print(
                                    f"Processed "
                                    f"{report['rows_scanned']:,} rows..."
                                )

                            filing_date = parse_date(
                                row.get("date_of_filing", "")
                            )
                            decision_date = parse_date(
                                row.get("date_of_decision", "")
                            )
                            code = row.get("disp_name", "").strip()
                            description = disposition_map.get(
                                code, "unknown code"
                            )

                            disposition_counts[
                                f"{code}: {description}"
                            ] += 1

                            if filing_date is None:
                                excluded["invalid_filing_date"] += 1
                                continue

                            if decision_date is None:
                                excluded[
                                    "missing_or_invalid_decision_date"
                                ] += 1
                                continue

                            duration = (
                                decision_date - filing_date
                            ).days

                            if duration < 0:
                                excluded["decision_before_filing"] += 1
                                continue

                            if code not in CANDIDATE_DISPOSITIONS:
                                excluded[
                                    "disposition_not_in_candidate_set"
                                ] += 1
                                continue

                            future_flag = decision_date > REVIEW_CUTOFF
                            long_flag = duration > LONG_DURATION_DAYS

                            if future_flag:
                                future_review_count += 1

                            if duration == 0:
                                zero_day_count += 1

                            if long_flag:
                                long_duration_count += 1

                            writer.writerow({
                                "ddl_case_id": row.get(
                                    "ddl_case_id", ""
                                ),
                                "year": row.get("year", ""),
                                "state_code": row.get("state_code", ""),
                                "dist_code": row.get("dist_code", ""),
                                "court_no": row.get("court_no", ""),
                                "cino": row.get("cino", ""),
                                "judge_position": row.get(
                                    "judge_position", ""
                                ),
                                "female_defendant": row.get(
                                    "female_defendant", ""
                                ),
                                "female_petitioner": row.get(
                                    "female_petitioner", ""
                                ),
                                "female_adv_def": row.get(
                                    "female_adv_def", ""
                                ),
                                "female_adv_pet": row.get(
                                    "female_adv_pet", ""
                                ),
                                "type_name": row.get("type_name", ""),
                                "purpose_name": row.get("purpose_name", ""),
                                "disp_name": code,
                                "disp_name_description": description,
                                "date_of_filing": filing_date.isoformat(),
                                "date_of_decision": decision_date.isoformat(),
                                "duration_days": duration,
                                "duration_months": round(
                                    duration / 30.4375, 2
                                ),
                                "future_decision_review": future_flag,
                                "long_duration_review": long_flag,
                            })

                            included += 1
                            duration_values.append(duration)

                    break

    if not case_found:
        raise FileNotFoundError(
            f"{CASE_FILE} was not found in {CASE_ARCHIVE}"
        )

    report["included_rows"] = included
    report["excluded_reasons"] = dict(excluded)
    report["disposition_counts"] = dict(disposition_counts)
    report["future_decision_review_count"] = future_review_count
    report["zero_day_count"] = zero_day_count
    report["long_duration_review_count"] = long_duration_count

    if duration_values:
        duration_values.sort()
        n = len(duration_values)

        if n % 2:
            median = duration_values[n // 2]
        else:
            median = (
                duration_values[n // 2 - 1]
                + duration_values[n // 2]
            ) / 2

        report["duration_days"] = {
            "minimum": min(duration_values),
            "median": median,
            "maximum": max(duration_values),
            "mean": round(sum(duration_values) / n, 2),
            "zero_day_count": zero_day_count,
            "long_duration_review_count": long_duration_count,
        }

    with REPORT_JSON.open("w", encoding="utf-8") as file:
        json.dump(report, file, indent=2, ensure_ascii=False)

    print("\n========== CLEANING SUMMARY ==========")
    print(f"Rows scanned: {report['rows_scanned']:,}")
    print(f"Rows included: {included:,}")
    print(f"Zero-day durations retained: {zero_day_count:,}")
    print(
        "Future decision dates flagged: "
        f"{future_review_count:,}"
    )
    print(
        "Durations over 50 years flagged: "
        f"{long_duration_count:,}"
    )

    print("\nExcluded records:")
    for reason, count in excluded.items():
        print(f"{reason}: {count:,}")

    print("\nDuration statistics (days):")
    for key, value in report["duration_days"].items():
        print(f"{key}: {value}")

    print("\nOutput files:")
    print(OUTPUT_CSV)
    print(REPORT_JSON)
    print("\nCleaning completed.")


if __name__ == "__main__":
    main()
