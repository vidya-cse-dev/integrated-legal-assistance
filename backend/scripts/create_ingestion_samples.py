import csv
import json
from io import BytesIO, StringIO
from pathlib import Path
from xml.etree.ElementTree import Element, SubElement, tostring

import xlwt
from openpyxl import Workbook
from reportlab.pdfgen import canvas

OUTPUT_DIR = Path(__file__).resolve().parents[2] / "datasets" / "ingestion_samples"
CASE_FIELDS = (
    "case_no",
    "title",
    "case_type",
    "court_name",
    "date_filed",
    "decision_date",
    "status",
    "adjournments",
)
CASE_ROWS = (
    {
        "case_no": "DEMO-CASE-001",
        "title": "DEMO DATA - Sample property matter",
        "case_type": "Civil",
        "court_name": "DEMO COURT",
        "date_filed": "2026-01-02",
        "decision_date": "",
        "status": "pending",
        "adjournments": "1",
    },
    {
        "case_no": "DEMO-CASE-002",
        "title": "DEMO DATA - Sample consumer matter",
        "case_type": "Consumer",
        "court_name": "DEMO COURT",
        "date_filed": "2025-11-10",
        "decision_date": "2026-02-15",
        "status": "disposed",
        "adjournments": "2",
    },
)
DOCUMENT_TEXT = (
    "DEMO DATA - Sample legal document for ingestion testing only. "
    "This text is synthetic and is not legal advice or an official court record."
)


def _csv_bytes() -> bytes:
    output = StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=CASE_FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(CASE_ROWS)
    return output.getvalue().encode("utf-8")


def _xlsx_bytes() -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Demo Cases"
    sheet.append(CASE_FIELDS)
    for row in CASE_ROWS:
        sheet.append([row[field] for field in CASE_FIELDS])
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def _xls_bytes() -> bytes:
    workbook = xlwt.Workbook()
    sheet = workbook.add_sheet("Demo Cases")
    for column, field in enumerate(CASE_FIELDS):
        sheet.write(0, column, field)
    for row_index, row in enumerate(CASE_ROWS, start=1):
        for column, field in enumerate(CASE_FIELDS):
            sheet.write(row_index, column, row[field])
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def _xml_bytes() -> bytes:
    root = Element("cases")
    for record in CASE_ROWS:
        case = SubElement(root, "case")
        for field in CASE_FIELDS:
            SubElement(case, field).text = record[field]
    return b'<?xml version="1.0" encoding="utf-8"?>\n' + tostring(root, encoding="utf-8")


def _pdf_bytes() -> bytes:
    output = BytesIO()
    page = canvas.Canvas(output)
    page.drawString(72, 720, DOCUMENT_TEXT)
    page.save()
    return output.getvalue()


def build_samples() -> dict[str, bytes]:
    records = [dict(row) for row in CASE_ROWS]
    return {
        "demo_cases.csv": _csv_bytes(),
        "demo_cases.xls": _xls_bytes(),
        "demo_cases.xlsx": _xlsx_bytes(),
        "demo_cases.json": json.dumps(records, ensure_ascii=False, indent=2).encode("utf-8"),
        "demo_cases.xml": _xml_bytes(),
        "demo_legal_document.txt": (DOCUMENT_TEXT + "\n").encode("utf-8"),
        "demo_legal_document.pdf": _pdf_bytes(),
    }


def main() -> None:
    samples = build_samples()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    for filename, content in samples.items():
        destination = OUTPUT_DIR / filename
        if destination.exists():
            if destination.read_bytes() != content:
                raise FileExistsError(
                    f"Refusing to overwrite an existing, different sample: {destination}"
                )
            continue
        destination.write_bytes(content)
        print(f"Created {destination}")


if __name__ == "__main__":
    main()
