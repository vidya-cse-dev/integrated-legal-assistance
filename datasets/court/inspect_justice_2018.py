
import csv
import io
import tarfile
import zipfile
from collections import Counter
from datetime import date
from pathlib import Path

# Locate the ZIP file inside the project directory.
ARCHIVE_PATH = Path(__file__).resolve().parent / "justice_data.zip"

CASE_ARCHIVE = "csv/cases/cases.tar.gz"
TARGET_FILE = "cases_2018.csv"

counts = Counter()
dispositions = Counter()
durations_days = []
rows_scanned = 0


def parse_date(value):
    """Parse an ISO date, returning None for missing or invalid values."""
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
    """Decode CSV lines incrementally without loading the entire file."""
    while True:
        raw_line = binary_file.readline()

        if not raw_line:
            break

        yield raw_line.decode("utf-8", errors="replace")


def main():
    global rows_scanned

    if not ARCHIVE_PATH.exists():
        raise FileNotFoundError(
            f"Dataset ZIP not found: {ARCHIVE_PATH}\n"
            "Place justice_data.zip in the same directory as this script."
        )

    print("Opening justice data archive...")
    print(f"Archive: {ARCHIVE_PATH}")
    print("Scanning the 2018 cases dataset. Please wait...")

    with zipfile.ZipFile(ARCHIVE_PATH, "r") as archive:
        with archive.open(CASE_ARCHIVE, "r") as compressed:
            with tarfile.open(fileobj=compressed, mode="r|gz") as tar:
                target_found = False

                for member in tar:
                    if Path(member.name).name != TARGET_FILE:
                        continue

                    target_found = True
                    print(f"\nFound dataset: {member.name}")

                    file_obj = tar.extractfile(member)

                    if file_obj is None:
                        raise RuntimeError(
                            "Could not read the 2018 CSV file."
                        )

                    with file_obj:
                        reader = csv.DictReader(decoded_lines(file_obj))

                        for row in reader:
                            rows_scanned += 1

                            filing_raw = row.get("date_of_filing", "")
                            decision_raw = row.get("date_of_decision", "")
                            disposition = row.get("disp_name", "").strip()

                            dispositions[disposition] += 1

                            filing_date = parse_date(filing_raw)
                            decision_date = parse_date(decision_raw)

                            if filing_date is None:
                                counts[
                                    "missing_or_invalid_filing_date"
                                ] += 1
                                continue

                            counts["valid_filing_date"] += 1

                            if decision_date is None:
                                counts[
                                    "missing_or_invalid_decision_date"
                                ] += 1
                                continue

                            counts["valid_decision_date"] += 1

                            duration = (
                                decision_date - filing_date
                            ).days

                            if duration < 0:
                                counts["decision_before_filing"] += 1
                            else:
                                counts["nonnegative_duration"] += 1
                                durations_days.append(duration)

                            if rows_scanned % 500000 == 0:
                                print(
                                    f"Processed {rows_scanned:,} rows..."
                                )

                    break

                if not target_found:
                    raise FileNotFoundError(
                        f"{TARGET_FILE} was not found inside "
                        f"{CASE_ARCHIVE}"
                    )

    print("\n========== DATA QUALITY REPORT ==========")
    print(f"Rows scanned: {rows_scanned:,}")

    print("\nDate quality:")
    for key, value in sorted(counts.items()):
        print(f"{key}: {value:,}")

    if durations_days:
        durations_days.sort()
        n = len(durations_days)

        if n % 2:
            median = durations_days[n // 2]
        else:
            median = (
                durations_days[n // 2 - 1]
                + durations_days[n // 2]
            ) / 2

        print("\nDuration statistics (days):")
        print(f"Minimum: {min(durations_days):,}")
        print(f"Median: {median:,.1f}")
        print(f"Maximum: {max(durations_days):,}")
        print(
            f"Mean: {sum(durations_days) / n:,.2f}"
        )

    print("\nMost common disposition codes:")
    for code, count in dispositions.most_common(15):
        print(f"{code or '(blank)'}: {count:,}")

    print("\nInspection completed.")


if __name__ == "__main__":
    main()
