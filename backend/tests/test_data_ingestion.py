import json
from io import BytesIO
from pathlib import Path

import pandas as pd
import pytest
import xlwt
from openpyxl import Workbook
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle

from app.services.data_ingestion import parse_upload, prepare_ingestion, suggest_mappings


def _case_csv() -> bytes:
    return (
        b"case_no,title,case_type,court_name,date_filed,adjournments\n"
        b"CR-1,Property matter,Civil,North Court,2026-01-02,2\n"
    )


def _xlsx() -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["case_no", "title", "case_type", "court_name", "date_filed"])
    sheet.append(["XL-1", "Property matter", "Civil", "North Court", "2026-01-02"])
    content = BytesIO()
    workbook.save(content)
    return content.getvalue()


def _xls() -> bytes:
    workbook = xlwt.Workbook()
    sheet = workbook.add_sheet("Cases")
    for column, value in enumerate(
        ["case_no", "title", "case_type", "court_name", "date_filed"]
    ):
        sheet.write(0, column, value)
    for column, value in enumerate(
        ["XL-2", "Property matter", "Civil", "North Court", "2026-01-02"]
    ):
        sheet.write(1, column, value)
    content = BytesIO()
    workbook.save(content)
    return content.getvalue()


def _pdf(text: str) -> bytes:
    content = BytesIO()
    page = canvas.Canvas(content)
    page.drawString(72, 720, text)
    page.save()
    return content.getvalue()


def _pdf_table() -> bytes:
    content = BytesIO()
    document = SimpleDocTemplate(content, pagesize=letter)
    table = Table([
            ["case_no", "title", "case_type", "court_name", "filing_date"],
            ["PDF-1", "Property matter", "Civil", "North Court", "2026-01-02"],
        ])
    table.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, (0, 0, 0))]))
    document.build([table])
    return content.getvalue()


@pytest.mark.parametrize(
    ("filename", "content", "detected"),
    [
        ("cases.csv", _case_csv(), "CSV"),
        ("cases.xlsx", _xlsx(), "XLSX"),
        ("cases.xls", _xls(), "XLS"),
        ("cases.json", json.dumps([{
            "case_no": "JS-1", "title": "Property matter", "case_type": "Civil",
            "court_name": "North Court", "date_filed": "2026-01-02",
        }]).encode(), "JSON"),
        ("cases.xml", b"<cases><case><case_no>XM-1</case_no><title>Property matter</title><case_type>Civil</case_type><court_name>North Court</court_name><date_filed>2026-01-02</date_filed></case></cases>", "XML"),
    ],
    ids=("csv", "xlsx", "xls", "json", "xml"),
)
def test_supported_tabular_formats_are_detected_and_standardized(
    filename: str,
    content: bytes,
    detected: str,
):
    dataframe, report, parsed = prepare_ingestion(content, filename, "court_cases")

    assert parsed.detected_format == detected
    assert report["validation_status"] == "valid"
    assert report["valid_records"] == 1
    assert report["field_mappings"]["case_number"] == "case_no"
    assert dataframe.loc[0, "case_number"] in {"CR-1", "XL-1", "XL-2", "JS-1", "XM-1"}
    assert dataframe.loc[0, "filing_date"] == "2026-01-02"


def test_csv_upload_skips_full_file_text_decode(monkeypatch):
    def fail_full_decode(_content: bytes) -> str:
        raise AssertionError("CSV parsing should not decode a second full-file copy.")

    monkeypatch.setattr("app.services.data_ingestion._decode_text", fail_full_decode)

    parsed = parse_upload(_case_csv(), "cases.csv")

    assert parsed.detected_format == "CSV"
    assert parsed.dataframe.loc[0, "case_no"] == "CR-1"


def test_jsonl_like_wrapped_json_and_text_documents_are_supported():
    wrapped = b'{"records":[{"text":"The agreement was signed."}]}'
    dataframe, report, parsed = prepare_ingestion(
        wrapped, "knowledge.json", "legal_documents"
    )
    assert parsed.detected_format == "JSON"
    assert report["validation_status"] == "valid"
    assert dataframe.loc[0, "document_text"] == "The agreement was signed."

    text = b"First legal document.\n\nSecond legal document."
    text_frame, text_report, text_parsed = prepare_ingestion(
        text, "knowledge.txt", "legal_documents"
    )
    assert text_parsed.detected_format == "TXT"
    assert text_report["total_records"] == 2
    assert text_frame.loc[1, "document_text"] == "Second legal document."


def test_pdf_extracts_text_with_provenance_fields():
    dataframe, report, parsed = prepare_ingestion(
        _pdf("An extracted legal document."),
        "knowledge.pdf",
        "legal_documents",
    )

    assert parsed.detected_format == "PDF"
    assert report["validation_status"] == "valid"
    assert dataframe.loc[0, "page_number"] == 1
    assert "An extracted legal document." in dataframe.loc[0, "document_text"]
    assert report["algorithm_adapters"]["rag"].startswith("document text")


def test_pdf_table_is_available_to_case_schema_mapping():
    dataframe, report, parsed = prepare_ingestion(
        _pdf_table(),
        "court-table.pdf",
        "court_cases",
    )
    assert parsed.detected_format == "PDF"
    assert report["validation_status"] == "valid"
    assert dataframe.loc[0, "case_number"] == "PDF-1"


def test_case_status_defaults_and_historical_statuses_use_available_evidence():
    upload, upload_report, _ = prepare_ingestion(
        _case_csv(),
        "new-cases.csv",
        "court_cases",
    )
    assert upload_report["validation_status"] == "valid"
    assert upload.loc[0, "status"] == "pending"
    assert upload.loc[0, "status_source"] == "defaulted_pending"

    historical, historical_report, _ = prepare_ingestion(
        b"case_no,title,case_type,court_name,date_filed\n"
        b"H-1,Historical matter,Civil,North Court,2018-01-02\n",
        "historical.csv",
        "historical_cases",
    )
    assert historical_report["validation_status"] == "valid"
    assert historical.loc[0, "status"] == "unverified"
    assert historical.loc[0, "status_source"] == "unverified"

    disposed, disposed_report, _ = prepare_ingestion(
        b"case_no,title,case_type,court_name,date_filed,decision_date\n"
        b"H-2,Disposed matter,Civil,North Court,2018-01-02,2018-03-04\n",
        "historical-disposed.csv",
        "historical_cases",
    )
    assert disposed_report["validation_status"] == "valid"
    assert disposed.loc[0, "status"] == "closed"
    assert disposed.loc[0, "status_source"] == "inferred_disposal_date"


def test_generated_demo_fixtures_are_labeled_and_ingestible():
    sample_dir = Path(__file__).resolve().parents[2] / "datasets" / "ingestion_samples"
    case_files = ("demo_cases.csv", "demo_cases.xls", "demo_cases.xlsx", "demo_cases.json", "demo_cases.xml")
    for filename in case_files:
        content = (sample_dir / filename).read_bytes()
        dataframe, report, _ = prepare_ingestion(content, filename, "court_cases")
        assert report["validation_status"] == "valid"
        assert len(dataframe.index) == 2
        assert dataframe["title"].str.startswith("DEMO DATA").all()

    for filename in ("demo_legal_document.txt", "demo_legal_document.pdf"):
        content = (sample_dir / filename).read_bytes()
        dataframe, report, _ = prepare_ingestion(content, filename, "legal_documents")
        assert report["validation_status"] == "valid"
        assert dataframe["document_text"].str.contains("DEMO DATA").all()


def test_content_signature_overrides_misleading_extension():
    parsed = parse_upload(_case_csv(), "misnamed.txt")
    assert parsed.detected_format == "CSV"
    assert any("extension indicates TXT" in warning for warning in parsed.parser_warnings)


def test_ambiguous_mappings_are_not_guessed_and_can_be_explicitly_resolved():
    mappings, candidates = suggest_mappings(
        ["case_no", "case_number", "title", "case_type", "court_name", "filing_date"],
        "court_cases",
    )
    assert "case_number" not in mappings
    assert candidates["case_number"] == ["case_no", "case_number"]

    dataframe, report, _ = prepare_ingestion(
        b"case_no,case_number,title,case_type,court_name,filing_date\n"
        b"A-1,A-1,Title,Civil,Court,2026-01-01\n",
        "ambiguous.csv",
        "court_cases",
        {
            "case_number": "case_no",
            "title": "title",
            "case_type": "case_type",
            "court_name": "court_name",
            "filing_date": "filing_date",
        },
    )
    assert report["validation_status"] == "valid"
    assert dataframe.loc[0, "case_number"] == "A-1"


def test_quality_report_counts_duplicates_missing_values_and_bad_numbers():
    content = (
        b"case_no,title,case_type,court_name,date_filed,adjournments\n"
        b"D-1,Title,Civil,Court,2026-01-01,not-a-number\n"
        b"D-1,,Civil,Court,not-a-date,2\n"
    )
    _, report, _ = prepare_ingestion(content, "quality.csv", "court_cases")
    assert report["validation_status"] == "invalid"
    assert report["duplicate_records"] == 2
    assert report["invalid_records"] == 2
    assert report["missing_values"]["title"] == 1
    assert any("invalid numeric values" in error for error in report["errors"])
    assert report["rejected_records"] == report["invalid_records"]


@pytest.mark.parametrize(
    ("content", "filename"),
    [
        (b"", "empty.csv"),
        (b"\x00\xffnot-text", "binary.csv"),
        (b"PKbroken", "corrupted.xlsx"),
        (b'{"records": [', "malformed.json"),
        (b"<!DOCTYPE x [<!ENTITY a SYSTEM 'file:///etc/passwd'>]><x>&a;</x>", "unsafe.xml"),
    ],
)
def test_empty_corrupted_or_unsafe_files_are_rejected(content: bytes, filename: str):
    with pytest.raises((ValueError, OSError)):
        parse_upload(content, filename)


def test_invalid_mapping_and_record_limit_are_rejected():
    with pytest.raises(ValueError, match="unknown field or source"):
        prepare_ingestion(
            _case_csv(),
            "cases.csv",
            "court_cases",
            {"case_number": "missing-column"},
        )
    with pytest.raises(ValueError, match="record limit"):
        from app.services.data_ingestion import MAX_RECORDS, _check_table_size

        _check_table_size(pd.DataFrame({"value": range(MAX_RECORDS + 1)}))
