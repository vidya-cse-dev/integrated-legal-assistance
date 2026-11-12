from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
from defusedxml import ElementTree
from openpyxl.utils.exceptions import InvalidFileException
from pdfminer.pdfexceptions import PDFException
from xlrd.biffh import XLRDError

MAX_RECORDS = 200_000
MAX_XLSX_EXPANDED_BYTES = 100 * 1024 * 1024
MAX_PDF_PAGES = 2_000
MAX_TEXT_CHARACTERS = 20_000_000

DOMAIN_REQUIRED_FIELDS = {
    "court_cases": ("case_number", "title", "case_type", "court_name", "filing_date"),
    "historical_cases": ("case_number", "title", "case_type", "court_name", "filing_date"),
    "lawyer_profiles": ("lawyer_name", "specialization", "city"),
    "public_user_queries": ("query_text",),
    "legal_documents": ("document_text",),
}

FIELD_ALIASES = {
    "case_number": ("case_no", "case_number", "case_id", "case_num", "casenumber"),
    "court_name": ("court_name", "court", "court_id", "name_of_court"),
    "case_type": ("case_type", "case_category", "category", "case_category_name"),
    "filing_date": ("filing_date", "date_filed", "registration_date", "date_of_filing"),
    "decision_date": ("decision_date", "disposal_date", "judgment_date", "date_of_disposal"),
    "next_hearing_date": ("next_hearing_date", "hearing_date", "next_date"),
    "title": ("title", "case_title", "case_name", "subject"),
    "status": ("status", "case_status", "disposal_status"),
    "description": ("description", "case_description", "summary", "facts"),
    "case_complexity": ("complexity", "case_complexity"),
    "adjournment_count": ("adjournment_count", "adjournments", "number_of_adjournments"),
    "case_duration_months": ("case_duration_months", "duration_months"),
    "case_duration_days": ("case_duration_days", "duration_days"),
    "court_id": ("court_id", "court_code", "court_identifier"),
    "hearing_dates": ("hearing_dates", "all_hearing_dates"),
    "lawyer_name": ("lawyer_name", "name", "advocate_name", "full_name"),
    "specialization": ("specialization", "specialisation", "practice_area", "expertise"),
    "city": ("city", "location", "office_city"),
    "query_text": ("query_text", "legal_query", "question", "query", "utterance"),
    "document_text": ("document_text", "text", "content", "body", "document", "extracted_text"),
    "source_uri": ("source_uri", "source_url", "url", "source"),
}

SUPPORTED_DOMAINS = tuple(DOMAIN_REQUIRED_FIELDS)
SUPPORTED_FORMATS = ("CSV", "XLS", "XLSX", "JSON", "XML", "TXT", "PDF")


@dataclass
class ParsedUpload:
    dataframe: pd.DataFrame
    detected_format: str
    duplicate_headers: list[str]
    parser_warnings: list[str]
    parser_metadata: dict[str, Any]


def _column_key(value: Any) -> str:
    text = str(value).strip().casefold()
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_")


def _decode_text(content: bytes) -> str:
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("Text data must use UTF-8 encoding.") from exc


def _check_table_size(dataframe: pd.DataFrame) -> pd.DataFrame:
    if len(dataframe.index) > MAX_RECORDS:
        raise ValueError(f"Dataset exceeds the {MAX_RECORDS:,} record limit.")
    if dataframe.shape[1] > 250:
        raise ValueError("Dataset exceeds the 250-column limit.")
    return dataframe


def _table_from_records(records: list[dict[str, Any]]) -> pd.DataFrame:
    if not all(isinstance(record, dict) for record in records):
        raise ValueError("Structured tabular data must contain an array of records.")
    return _check_table_size(pd.DataFrame.from_records(records))


def _read_csv(content: bytes) -> tuple[pd.DataFrame, list[str]]:
    with io.TextIOWrapper(
        io.BytesIO(content),
        encoding="utf-8-sig",
        newline="",
    ) as stream:
        reader = csv.reader(stream, strict=True)
        raw_headers = next(reader, [])
    if not raw_headers:
        raise ValueError("CSV file has no header row.")
    normalized = [_column_key(value) for value in raw_headers]
    duplicate_headers = sorted({name for name in normalized if normalized.count(name) > 1})
    seen: dict[str, int] = {}
    headers: list[str] = []
    for name in normalized:
        seen[name] = seen.get(name, 0) + 1
        headers.append(name if seen[name] == 1 else f"{name}__duplicate_{seen[name]}")
    dataframe = pd.read_csv(
        io.BytesIO(content),
        dtype=object,
        header=0,
        nrows=MAX_RECORDS + 1,
    )
    if len(dataframe.columns) != len(headers):
        raise ValueError("CSV records do not match the header column count.")
    dataframe.columns = headers
    return _check_table_size(dataframe), duplicate_headers


def _read_excel(content: bytes, detected_format: str) -> ParsedUpload:
    if detected_format == "XLSX":
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            if sum(item.file_size for item in archive.infolist()) > MAX_XLSX_EXPANDED_BYTES:
                raise ValueError("Excel workbook expands beyond the safe processing limit.")
        engine = "openpyxl"
    else:
        engine = "xlrd"
    try:
        raw = pd.read_excel(
            io.BytesIO(content),
            dtype=object,
            engine=engine,
            header=None,
        )
    except (XLRDError, InvalidFileException) as exc:
        raise ValueError("Excel workbook is corrupted or unsupported.") from exc
    if raw.empty:
        return ParsedUpload(raw, detected_format, [], [], {"worksheet": "first worksheet"})
    raw_headers = [_column_key(value) for value in raw.iloc[0].tolist()]
    duplicate_headers = sorted(
        {name for name in raw_headers if raw_headers.count(name) > 1}
    )
    seen: dict[str, int] = {}
    headers: list[str] = []
    for name in raw_headers:
        seen[name] = seen.get(name, 0) + 1
        headers.append(name if seen[name] == 1 else f"{name}__duplicate_{seen[name]}")
    dataframe = raw.iloc[1:].reset_index(drop=True).copy()
    dataframe.columns = headers
    return ParsedUpload(
        dataframe=_check_table_size(dataframe),
        detected_format=detected_format,
        duplicate_headers=duplicate_headers,
        parser_warnings=[],
        parser_metadata={"worksheet": "first worksheet"},
    )


def _read_json(content: bytes) -> pd.DataFrame:
    def reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("JSON object contains duplicate field names.")
            result[key] = value
        return result

    value = json.loads(
        _decode_text(content),
        object_pairs_hook=reject_duplicate_keys,
    )
    if isinstance(value, dict):
        for key in ("records", "data", "items"):
            if isinstance(value.get(key), list):
                value = value[key]
                break
        else:
            value = [value]
    if not isinstance(value, list):
        raise ValueError("JSON datasets must contain an object or an array of records.")
    return _table_from_records(value)


def _xml_record(element: Any) -> tuple[dict[str, Any], list[str]]:
    result: dict[str, Any] = {}
    seen: dict[str, int] = {}
    duplicates: list[str] = []
    for child in list(element):
        descendants = list(child)
        values = (
            [(f"{child.tag}_{descendant.tag}", descendant.text) for descendant in descendants]
            if descendants
            else [(child.tag, child.text)]
        )
        for name, value in values:
            seen[name] = seen.get(name, 0) + 1
            if seen[name] > 1:
                duplicates.append(name)
                name = f"{name}__duplicate_{seen[name]}"
            result[name] = value
    return result, duplicates


def _read_xml(content: bytes) -> tuple[pd.DataFrame, list[str]]:
    root = ElementTree.fromstring(content)
    rows = list(root)
    if not rows or not any(list(row) for row in rows):
        record, duplicates = _xml_record(root)
        return _table_from_records([record]), duplicates
    if all(list(row) for row in rows):
        parsed_rows = [_xml_record(row) for row in rows]
        duplicates = sorted({_column_key(name) for _, names in parsed_rows for name in names})
        return _table_from_records([record for record, _ in parsed_rows]), duplicates
    for container in rows:
        candidates = list(container)
        if candidates and all(list(row) for row in candidates):
            parsed_rows = [_xml_record(row) for row in candidates]
            duplicates = sorted({_column_key(name) for _, names in parsed_rows for name in names})
            return _table_from_records([record for record, _ in parsed_rows]), duplicates
    raise ValueError("XML must contain a repeated row/record element with child fields.")


def _read_pdf(content: bytes) -> tuple[pd.DataFrame, list[str], list[str]]:
    import pdfplumber

    records: list[dict[str, Any]] = []
    warnings: list[str] = []
    duplicate_headers: set[str] = set()
    with pdfplumber.open(io.BytesIO(content)) as pdf:
        if len(pdf.pages) > MAX_PDF_PAGES:
            raise ValueError(f"PDF exceeds the {MAX_PDF_PAGES:,} page processing limit.")
        for page_number, page in enumerate(pdf.pages, start=1):
            tables = page.extract_tables() or []
            if tables:
                for table in tables:
                    if len(table) < 2:
                        continue
                    raw_headers = [_column_key(value or "") for value in table[0]]
                    duplicate_headers.update(
                        name for name in raw_headers if raw_headers.count(name) > 1
                    )
                    seen: dict[str, int] = {}
                    headers: list[str] = []
                    for name in raw_headers:
                        seen[name] = seen.get(name, 0) + 1
                        headers.append(
                            name if seen[name] == 1 else f"{name}__duplicate_{seen[name]}"
                        )
                    if not any(headers):
                        continue
                    for row in table[1:]:
                        padded = (row + [None] * len(headers))[:len(headers)]
                        records.append(dict(zip(headers, padded)))
            else:
                text = page.extract_text() or ""
                if text.strip():
                    records.append({"document_text": text, "page_number": page_number})
    if not records:
        raise ValueError("PDF contains no extractable text or tables.")
    dataframe = _table_from_records(records)
    if "document_text" in dataframe.columns:
        warnings.append("PDF text was extracted by page; no table structure was detected.")
    return dataframe, warnings, sorted(duplicate_headers)


def parse_upload(content: bytes, filename: str) -> ParsedUpload:
    if not content:
        raise ValueError("The file is empty.")
    if content.startswith(b"%PDF-"):
        try:
            dataframe, warnings, duplicate_headers = _read_pdf(content)
        except PDFException as exc:
            raise ValueError("PDF is corrupted, encrypted, or cannot be parsed.") from exc
        detected_format = "PDF"
        metadata: dict[str, Any] = {}
    elif content.startswith(b"PK"):
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as archive:
                names = set(archive.namelist())
                if "[Content_Types].xml" not in names or "xl/workbook.xml" not in names:
                    raise ValueError("ZIP content is not a valid XLSX workbook.")
        except zipfile.BadZipFile as exc:
            raise ValueError("Uploaded ZIP workbook is corrupted.") from exc
        parsed = _read_excel(content, "XLSX")
        dataframe, detected_format = parsed.dataframe, "XLSX"
        duplicate_headers, warnings, metadata = parsed.duplicate_headers, [], parsed.parser_metadata
    elif content.startswith(bytes.fromhex("D0CF11E0A1B11AE1")):
        try:
            parsed = _read_excel(content, "XLS")
        except ImportError as exc:
            raise ValueError("Legacy XLS support is unavailable; install the xlrd dependency.") from exc
        dataframe, detected_format = parsed.dataframe, "XLS"
        duplicate_headers, warnings, metadata = parsed.duplicate_headers, [], parsed.parser_metadata
    elif (
        Path(filename or "").suffix.casefold() == ".csv"
        and not content[:65_536]
        .lstrip(b"\xef\xbb\xbf \t\r\n")
        .startswith((b"{", b"[", b"<"))
    ):
        dataframe, duplicate_headers = _read_csv(content)
        detected_format, warnings, metadata = "CSV", [], {}
    else:
        text = _decode_text(content)
        stripped = text.lstrip()
        if stripped.startswith(("{", "[")):
            dataframe = _read_json(content)
            detected_format, duplicate_headers, warnings, metadata = "JSON", [], [], {}
        elif stripped.startswith("<"):
            dataframe, duplicate_headers = _read_xml(content)
            detected_format, warnings, metadata = "XML", [], {}
        else:
            extension = Path(filename or "").suffix.casefold()
            looks_delimited = any(delimiter in text for delimiter in (",", "\t", ";", "|"))
            if extension == ".txt" and not looks_delimited:
                paragraphs = [part.strip() for part in re.split(r"\n\s*\n", text) if part.strip()]
                dataframe = pd.DataFrame({"document_text": paragraphs or [text.strip()]})
                detected_format, duplicate_headers, warnings, metadata = "TXT", [], [], {}
            else:
                looks_like_csv = looks_delimited or extension == ".csv"
                if not looks_like_csv:
                    dataframe = pd.DataFrame({"document_text": [text.strip()]})
                    detected_format, duplicate_headers, warnings, metadata = "TXT", [], [], {}
                else:
                    try:
                        dataframe, duplicate_headers = _read_csv(content)
                        detected_format, warnings, metadata = "CSV", [], {}
                    except (csv.Error, pd.errors.ParserError, UnicodeDecodeError, ValueError):
                        if extension in {".csv", ".xls", ".xlsx"}:
                            raise
                        dataframe = pd.DataFrame({"document_text": [text.strip()]})
                        detected_format, duplicate_headers, warnings, metadata = "TXT", [], [], {}
    if "document_text" in dataframe.columns and int(dataframe["document_text"].astype(str).str.len().sum()) > MAX_TEXT_CHARACTERS:
        raise ValueError("Extracted text exceeds the safe processing limit.")
    extension = Path(filename or "").suffix.casefold().lstrip(".")
    expected_format = {"xls": "XLS", "xlsx": "XLSX", "txt": "TXT"}.get(extension, extension.upper())
    if expected_format in SUPPORTED_FORMATS and expected_format != detected_format:
        warnings.append(
            f"File extension indicates {expected_format}; content was detected as {detected_format}."
        )
    return ParsedUpload(
        dataframe=dataframe,
        detected_format=detected_format,
        duplicate_headers=duplicate_headers,
        parser_warnings=warnings,
        parser_metadata=metadata,
    )


def _field_candidates(columns: list[str], domain: str) -> dict[str, list[str]]:
    fields = list(FIELD_ALIASES)
    if domain == "court_cases" or domain == "historical_cases":
        fields = [
            "case_number", "title", "case_type", "court_name", "filing_date",
            "decision_date", "next_hearing_date", "status", "description",
            "case_complexity", "adjournment_count", "case_duration_months",
            "case_duration_days", "court_id", "hearing_dates",
        ]
    elif domain == "lawyer_profiles":
        fields = ["lawyer_name", "specialization", "city"]
    elif domain == "public_user_queries":
        fields = ["query_text"]
    elif domain == "legal_documents":
        fields = ["document_text", "title", "source_uri"]
    return {
        field: [
            column for column in columns
            if _column_key(column) in set(FIELD_ALIASES[field])
            or _column_key(column) == field
        ]
        for field in fields
    }


def suggest_mappings(columns: list[str], domain: str) -> tuple[dict[str, str], dict[str, list[str]]]:
    candidates = _field_candidates(columns, domain)
    mappings = {
        field: values[0]
        for field, values in candidates.items()
        if len(values) == 1
    }
    used = list(mappings.values())
    for field in list(mappings):
        if used.count(mappings[field]) > 1:
            del mappings[field]
    return mappings, candidates


def _apply_mappings(
    dataframe: pd.DataFrame,
    mappings: dict[str, str],
) -> pd.DataFrame:
    available = {str(column) for column in dataframe.columns}
    invalid = {
        target: source
        for target, source in mappings.items()
        if target not in FIELD_ALIASES or source not in available
    }
    if invalid:
        raise ValueError("Field mapping refers to an unknown field or source column.")
    mapped_sources = [source for source in mappings.values()]
    if len(mapped_sources) != len(set(mapped_sources)):
        raise ValueError("A source column cannot map to multiple standardized fields.")
    source_to_target = {source: target for target, source in mappings.items()}
    targets = set(source_to_target.values())
    rename_columns = {}
    for column in dataframe.columns:
        normalized = _column_key(column)
        if column in source_to_target:
            rename_columns[column] = source_to_target[column]
        elif normalized in targets:
            rename_columns[column] = f"source_{normalized}"
    renamed = dataframe.rename(columns=rename_columns).copy()
    renamed.columns = [_column_key(column) for column in renamed.columns]
    if len(renamed.columns) != len(set(renamed.columns)):
        raise ValueError("Field mappings create duplicate standardized column names.")
    return renamed


def _infer_field_types(dataframe: pd.DataFrame) -> dict[str, str]:
    result: dict[str, str] = {}
    for column in dataframe.columns:
        values = dataframe[column].dropna()
        sample = next((value for value in values if str(value).strip()), None)
        if sample is None:
            result[column] = "unknown"
        elif isinstance(sample, (int, float)):
            result[column] = "number"
        elif column.endswith("_date") or column == "filing_date":
            result[column] = "date"
        else:
            result[column] = "text"
    return result


def _case_status(value: Any, *, domain: str, decision_date: Any) -> str:
    has_decision_date = not pd.isna(
        pd.to_datetime(decision_date, errors="coerce")
    )
    if value is None or pd.isna(value) or not str(value).strip():
        if has_decision_date:
            return "closed"
        return "pending" if domain == "court_cases" else "unverified"

    normalized = str(value).strip().casefold().replace(" ", "_")
    if normalized in {"pending", "ongoing", "in_progress", "active"}:
        return "ongoing" if normalized in {"ongoing", "in_progress", "active"} else "pending"
    if normalized in {"closed", "disposed", "complete", "completed"}:
        return "closed"
    return "closed" if has_decision_date else "unverified"


def _case_status_source(value: Any, *, domain: str, decision_date: Any) -> str:
    has_decision_date = not pd.isna(
        pd.to_datetime(decision_date, errors="coerce")
    )
    normalized = (
        str(value).strip().casefold().replace(" ", "_")
        if value is not None and not pd.isna(value)
        else ""
    )
    if normalized in {
        "pending",
        "ongoing",
        "in_progress",
        "active",
        "closed",
        "disposed",
        "complete",
        "completed",
    }:
        return "source_provided"
    if has_decision_date:
        return "inferred_disposal_date"
    if not normalized and domain == "court_cases":
        return "defaulted_pending"
    return "unverified"


def prepare_ingestion(
    content: bytes,
    filename: str,
    domain: str,
    field_mappings: dict[str, str] | None = None,
) -> tuple[pd.DataFrame, dict[str, Any], ParsedUpload]:
    if domain not in SUPPORTED_DOMAINS:
        raise ValueError("Unsupported dataset domain.")
    parsed = parse_upload(content, filename)
    source_dataframe = parsed.dataframe.copy()
    columns = [str(column) for column in source_dataframe.columns]
    suggested, candidates = suggest_mappings(columns, domain)
    mappings = field_mappings if field_mappings is not None else suggested
    dataframe = _apply_mappings(source_dataframe, mappings)
    unverified_status_rows = 0
    status_source_counts = {}
    if domain in {"court_cases", "historical_cases"}:
        if "status" not in dataframe.columns:
            dataframe["status"] = ""
        decision_dates = dataframe.get(
            "decision_date",
            pd.Series([None] * len(dataframe.index), index=dataframe.index),
        )
        source_statuses = dataframe["status"].copy()
        dataframe["status"] = [
            _case_status(value, domain=domain, decision_date=decision_dates.loc[index])
            for index, value in source_statuses.items()
        ]
        dataframe["status_source"] = [
            _case_status_source(
                source_statuses.loc[index],
                domain=domain,
                decision_date=decision_dates.loc[index],
            )
            for index in dataframe.index
        ]
        status_source_counts = {
            str(name): int(count)
            for name, count in dataframe["status_source"].value_counts().items()
        }
        unverified_status_rows = status_source_counts.get("unverified", 0)
    required = set(DOMAIN_REQUIRED_FIELDS[domain])
    missing_values = {
        str(column): int(dataframe[column].isna().sum() + dataframe[column].astype(str).str.strip().eq("").sum())
        for column in dataframe.columns
    }
    warnings = list(parsed.parser_warnings)
    if unverified_status_rows:
        warnings.append(
            f"{unverified_status_rows} case status value(s) are unverified because "
            "the source does not establish a reliable classification."
        )
    errors: list[str] = []
    row_errors: list[dict[str, Any]] = []
    duplicate_records = 0

    if domain in {"court_cases", "historical_cases"}:
        from app.admin.dataset_validation import validate_dataset

        validation = validate_dataset(dataframe, parsed.duplicate_headers)
        errors.extend(validation["errors"])
        row_errors.extend(validation["row_errors"])
        warnings.extend(validation["warnings"])
        invalid_row_numbers = set(validation.get("invalid_row_numbers", []))
        duplicate_row_numbers = set(validation.get("duplicate_row_numbers", []))
        duplicate_records = len(duplicate_row_numbers)
        for column in ("adjournment_count", "case_duration_months", "case_duration_days"):
            if column not in dataframe.columns:
                continue
            numeric = pd.to_numeric(dataframe[column], errors="coerce")
            invalid_mask = dataframe[column].notna() & dataframe[column].astype(str).str.strip().ne("") & numeric.isna()
            invalid_indices = dataframe.index[invalid_mask].tolist()
            if invalid_indices:
                for index in invalid_indices:
                    row_number = int(index) + 2
                    invalid_row_numbers.add(row_number)
                    row_errors.append({
                        "row": row_number,
                        "errors": [f"{column} must contain a valid number."],
                    })
                errors.append(f"{len(invalid_indices)} rows contain invalid numeric values in '{column}'.")
            dataframe[column] = numeric.where(numeric.notna(), dataframe[column])
        total_rows = int(len(dataframe.index))
        invalid_count = len(invalid_row_numbers)
        valid_count = max(0, total_rows - invalid_count)
        for field in ("filing_date", "decision_date", "next_hearing_date"):
            if field in dataframe:
                parsed_dates = pd.to_datetime(dataframe[field], format="mixed", errors="coerce")
                dataframe[field] = parsed_dates.dt.strftime("%Y-%m-%d").where(parsed_dates.notna(), dataframe[field])
        for column in dataframe.columns:
            dataframe[column] = dataframe[column].map(
                lambda value: value.strip() if isinstance(value, str) else value
            )
        if {"filing_date", "decision_date"} <= set(dataframe.columns):
            filing = pd.to_datetime(dataframe["filing_date"], errors="coerce")
            decision = pd.to_datetime(dataframe["decision_date"], errors="coerce")
            durations = (decision - filing).dt.days
            if "case_duration_days" not in dataframe:
                dataframe["case_duration_days"] = durations
        for column in dataframe.select_dtypes(include="number").columns:
            numeric = dataframe[column].dropna()
            if len(numeric) >= 4:
                q1, q3 = numeric.quantile([0.25, 0.75])
                if q3 > q1:
                    outliers = int(((numeric < q1 - 1.5 * (q3 - q1)) | (numeric > q3 + 1.5 * (q3 - q1))).sum())
                    if outliers:
                        warnings.append(f"'{column}' contains {outliers} potential statistical outlier(s); values were retained.")
        missing_required_columns = sorted(required - set(dataframe.columns))
        report = {
            "total_rows": total_rows,
            "row_count": total_rows,
            "valid_rows": valid_count,
            "invalid_rows": invalid_count,
            "columns": list(dataframe.columns),
            "errors": errors,
            "row_errors": row_errors[:100],
            "warnings": list(dict.fromkeys(warnings)),
            "unverified_status_rows": unverified_status_rows,
            "status_source_counts": status_source_counts,
            "missing_columns": missing_required_columns,
            "validation_status": "valid" if not errors and invalid_count == 0 else "invalid",
        }
    else:
        total_rows = len(dataframe.index)
        missing_required_columns = sorted(required - set(dataframe.columns))
        invalid_indices: set[int] = set()
        for field in sorted(required & set(dataframe.columns)):
            empty_mask = dataframe[field].isna() | dataframe[field].astype(str).str.strip().eq("")
            invalid_indices.update(int(index) for index in dataframe.index[empty_mask])
        normalized_json = dataframe.fillna("").astype(str).apply(lambda row: json.dumps(row.to_dict(), sort_keys=True), axis=1)
        duplicate_mask = normalized_json.duplicated(keep=False)
        duplicate_records = int(duplicate_mask.sum())
        invalid_indices.update(int(index) for index in dataframe.index[duplicate_mask])
        if parsed.duplicate_headers:
            invalid_indices.update(range(total_rows))
            warnings.append(
                "Duplicate source headers: " + ", ".join(parsed.duplicate_headers[:25])
            )
        ordered_invalid_indices = sorted(invalid_indices)
        row_errors = [
            {
                "row": index + 2,
                "errors": [
                    f"Required field '{field}' is empty."
                    for field in sorted(required & set(dataframe.columns))
                    if pd.isna(dataframe.at[index, field])
                    or not str(dataframe.at[index, field]).strip()
                ] + (
                    ["Duplicate record detected."]
                    if bool(duplicate_mask.iloc[index])
                    else ["Duplicate source headers make this record ambiguous."]
                    if parsed.duplicate_headers
                    else []
                ),
            }
            for index in ordered_invalid_indices[:100]
        ]
        invalid_count = max(len(ordered_invalid_indices), total_rows if missing_required_columns else 0)
        valid_count = max(0, total_rows - invalid_count)
        errors = [f"{invalid_count} of {total_rows} records contain empty or duplicate content."] if invalid_count else []
        if missing_required_columns:
            errors.append("Missing required columns: " + ", ".join(missing_required_columns))
        report = {
            "total_rows": total_rows,
            "row_count": total_rows,
            "valid_rows": valid_count,
            "invalid_rows": invalid_count,
            "columns": list(dataframe.columns),
            "errors": errors,
            "row_errors": row_errors,
            "warnings": warnings,
            "missing_columns": sorted(required - set(dataframe.columns)),
            "validation_status": "valid" if total_rows and not invalid_count and not missing_required_columns else "invalid",
        }

    report.update({
        "dataset_type": domain,
        "detected_format": parsed.detected_format,
        "field_mappings": mappings,
        "mapping_candidates": candidates,
        "detected_schema": _infer_field_types(source_dataframe),
        "missing_values": missing_values,
        "duplicate_records": duplicate_records,
        "rejected_records": report["invalid_rows"],
        "total_records": report["total_rows"],
        "valid_records": report["valid_rows"],
        "invalid_records": report["invalid_rows"],
        "transformations": [
            "Column names normalized to snake_case.",
            "Mapped fields converted to the selected domain schema.",
            "Blank values counted; source values retained in the standardized representation.",
            "Date fields normalized to ISO format where parseable.",
            "Numeric fields normalized where valid; invalid values are reported and retained for review.",
        ],
        "final_standardized_schema": _infer_field_types(dataframe),
        "processing_status": "validated" if report["validation_status"] == "valid" else "validation_failed",
        "algorithm_adapters": _algorithm_adapters(domain),
        "parser_metadata": parsed.parser_metadata,
        "source_metadata": {
            "filename": Path(filename or "").name,
            "sha256": hashlib.sha256(content).hexdigest(),
            "uploaded_format": parsed.detected_format,
        },
    })
    return dataframe, report, parsed


def _algorithm_adapters(domain: str) -> dict[str, str]:
    if domain in {"court_cases", "historical_cases"}:
        return {
            "time_series": "date fields standardized; aggregation and trend selection remain pipeline-specific",
            "random_forest_regression": "candidate only; requires target, feature review, train/test split, and model evaluation",
            "k_means": "candidate only; requires feature selection and scaling",
            "correlation": "candidate only; numeric fields and missingness require review",
        }
    if domain == "lawyer_profiles":
        return {"lawyer_ranking": "standardized profile fields; production recommendation scoring is rule-based"}
    if domain == "public_user_queries":
        return {"tfidf_logistic_regression": "query text standardized; existing classifier retains its trained preprocessing"}
    return {"rag": "document text and source metadata extracted; chunking, retrieval, and answer generation remain separate"}


def build_ingestion_report(
    *,
    filename: str,
    file_size_bytes: int,
    report: dict[str, Any],
    created_at: datetime | None = None,
) -> dict[str, Any]:
    is_legacy_report = "detected_format" not in report
    missing_values = report.get("missing_values")
    duplicate_records = report.get("duplicate_records")
    errors = report.get("errors", [])
    warnings = report.get("warnings", [])
    row_errors = report.get("row_errors", [])
    return {
        "dataset_name": filename,
        "original_format": report.get("detected_format", "UNKNOWN"),
        "upload_timestamp": (
            created_at.isoformat() + "Z"
            if created_at
            else datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        ),
        "file_size_bytes": file_size_bytes,
        "detected_schema": report.get("detected_schema", report.get("columns", [])),
        "field_mappings": report.get("field_mappings"),
        "total_records": report.get("total_records", report.get("total_rows", report.get("row_count"))),
        "valid_records": report.get("valid_records", report.get("valid_rows")),
        "rejected_records": report.get("rejected_records", report.get("invalid_rows")),
        "duplicate_records": duplicate_records,
        "missing_values": missing_values,
        "quality_summary": {
            "status": report.get("validation_status", "unknown"),
            "errors": errors,
            "warnings": warnings,
            "row_errors": row_errors,
            "missing_values": missing_values,
            "duplicate_records": duplicate_records,
        },
        "source_metadata": report.get("source_metadata", {}),
        "transformations": report.get("transformations", []),
        "final_standardized_schema": report.get("final_standardized_schema", report.get("columns", [])),
        "processing_status": report.get(
            "processing_status",
            "legacy_report_without_ingestion_metadata" if is_legacy_report else "unknown",
        ),
        "dataset_type": report.get("dataset_type", "court_cases"),
        "algorithm_adapters": report.get("algorithm_adapters", {}),
    }
