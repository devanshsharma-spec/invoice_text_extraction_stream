import os
import json
import re
import tempfile
from typing import Generator, List, Tuple
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel
from dotenv import load_dotenv
from google.cloud import storage
from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload
import fitz
from PIL import Image, ImageOps

from extractor import extract_structured_with_docai, structure_with_openai, extract_ledes_invoice

load_dotenv()

# Load config
with open("config.json", "r") as config_file:
    config = json.load(config_file)

SUPPORTED_FORMATS = config.get("supported_formats", ["pdf", "png", "jpg", "jpeg"])
LEDES_FORMATS = ["pdf", "ledes"]
STREAM_AUDIT_DIR = os.path.join(os.path.dirname(__file__), "stream_rule_audits")

# Load GCS service account for invoice storage
GCS_BUCKET_NAME = "invoice_compliance_invoices_pdf"
with open("invoicecompliance-2f6986f6c2b9.json", "r") as sa_file:
    GCS_SERVICE_ACCOUNT = json.load(sa_file)


# ── request bodies ────────────────────────────────────────────────────────────

class GDriveExtractRequest(BaseModel):
    file_id: str  # Single Drive file ID
    service_account_key: dict  # User's service account JSON key

class GDriveListRequest(BaseModel):
    folder_url: str  # Google Drive folder URL (e.g., https://drive.google.com/drive/folders/...)
    service_account_key: dict  # User's service account JSON key

class GCSListRequest(BaseModel):
    bucket: str  # GCS bucket name
    prefix: str  # Folder path prefix (e.g., "Invoices/" or "folder/path/")
    service_account_key: dict  # User's service account JSON key

class GCSExtractRequest(BaseModel):
    bucket: str  # GCS bucket name
    file_path: str  # Full blob path (e.g., "Invoices/invoice_1.pdf")
    service_account_key: dict  # User's service account JSON key

class LedesGDriveExtractRequest(BaseModel):
    folder_url: str  # Google Drive folder URL containing PDF and LEDES files
    service_account_key: dict  # User's service account JSON key

class LedesGDriveListRequest(BaseModel):
    folder_url: str  # Google Drive folder URL
    service_account_key: dict  # User's service account JSON key

class LedesGCSListRequest(BaseModel):
    bucket: str  # GCS bucket name
    prefix: str = ""  # Folder path prefix (optional, defaults to root)
    service_account_key: dict  # User's service account JSON key

class LedesGCSExtractRequest(BaseModel):
    bucket: str  # GCS bucket name
    folder_path: str  # Folder path containing PDF and LEDES files
    service_account_key: dict  # User's service account JSON key


# ── helpers ───────────────────────────────────────────────────────────────────

def _gcs_credentials_from_dict(service_account_key: dict):
    """Create GCS credentials from a service account key dictionary."""
    return service_account.Credentials.from_service_account_info(
        service_account_key,
        scopes=["https://www.googleapis.com/auth/cloud-platform"],
    )

def _drive_credentials_from_dict(service_account_key: dict):
    """Create Drive credentials from a service account key dictionary."""
    return service_account.Credentials.from_service_account_info(
        service_account_key,
        scopes=["https://www.googleapis.com/auth/drive.readonly"],
    )

def _extract_folder_id_from_url(folder_url: str) -> str:
    """Extract folder ID from Google Drive folder URL."""
    import re
    # Match pattern: /folders/{folder_id}
    match = re.search(r'/folders/([a-zA-Z0-9_-]+)', folder_url)
    if match:
        return match.group(1)
    raise ValueError("Invalid Google Drive folder URL. Expected format: https://drive.google.com/drive/folders/{folder_id}")

def _upload_to_gcs_and_get_url(file_path: str, filename: str) -> str:
    """
    Upload file to GCS bucket and return signed URL (valid for 7 days).
    Uses the service account from invoicecompliance-2f6986f6c2b9.json
    """
    try:
        from datetime import timedelta
        
        credentials = _gcs_credentials_from_dict(GCS_SERVICE_ACCOUNT)
        project_id = GCS_SERVICE_ACCOUNT.get("project_id")
        client = storage.Client(credentials=credentials, project=project_id)
        
        bucket = client.bucket(GCS_BUCKET_NAME)
        
        # Generate unique blob name with timestamp
        from datetime import datetime
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        blob_name = f"{timestamp}_{filename}"
        
        blob = bucket.blob(blob_name)
        blob.upload_from_filename(file_path)
        
        # Generate a signed URL (valid for 7 days)
        # This works with uniform bucket-level access
        signed_url = blob.generate_signed_url(
            version="v4",
            expiration=timedelta(days=7),
            method="GET"
        )
        
        return signed_url
    except Exception as e:
        # If upload fails, return None but don't block extraction
        print(f"Warning: Failed to upload to GCS: {str(e)}")
        return None

def _download_and_extract(tmp_path: str) -> dict:
    structured_data = extract_structured_with_docai(tmp_path)
    return structure_with_openai(structured_data)


def _create_stream_audit_path(prefix: str = "stream_audit") -> str:
    os.makedirs(STREAM_AUDIT_DIR, exist_ok=True)
    from datetime import datetime

    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S_%f")
    return os.path.join(STREAM_AUDIT_DIR, f"{prefix}_{timestamp}.jsonl")


def _clean_str(value: Any) -> Optional[str]:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _format_period_label(invoice_data: dict) -> Optional[str]:
    def _format_single_date(raw_date: Optional[str]) -> Optional[str]:
        if not raw_date:
            return None
        try:
            from datetime import datetime

            parsed = datetime.strptime(raw_date, "%Y-%m-%d")
            return parsed.strftime("%b %d, %Y").replace(" 0", " ")
        except ValueError:
            return raw_date

    invoice_label = _format_single_date(_clean_str(invoice_data.get("invoice_date")))
    due_label = _format_single_date(_clean_str(invoice_data.get("due_date")))
    if invoice_label and due_label:
        return f"{invoice_label} – {due_label}"
    if invoice_label:
        return invoice_label
    return due_label


def _format_currency_amount(value: Any) -> Optional[str]:
    if value is None:
        return None

    try:
        return f"${float(value):,.2f}"
    except (TypeError, ValueError):
        return _clean_str(value)


def _summarize_timekeepers(line_items: List[dict]) -> Tuple[int, List[str]]:
    seen: List[str] = []
    for line_item in line_items or []:
        candidate = _clean_str(line_item.get("person")) or _clean_str(line_item.get("abbreviation"))
        if candidate and candidate not in seen:
            seen.append(candidate)
    return len(seen), seen


def _extract_matter_display(invoice_data: dict, raw_text: str = "") -> Optional[str]:
    project = invoice_data.get("project") or {}
    for candidate in (project.get("name"), project.get("description")):
        cleaned = _clean_str(candidate)
        if cleaned:
            return cleaned

    lines = [line.strip() for line in (raw_text or "").splitlines()]
    stop_tokens = {"ADDRESS", "CLIENT", "BILLING", "SYSTEM", "ATTN.", "ATTN", "REF.", "REF"}
    for index, line in enumerate(lines):
        if line.upper() != "MATTER":
            continue
        collected: List[str] = []
        for candidate in lines[index + 1 : index + 5]:
            if not candidate:
                continue
            if candidate.upper() in stop_tokens:
                break
            collected.append(candidate)
        matter_name = _clean_str(" ".join(collected))
        if matter_name and matter_name.upper() not in stop_tokens and any(ch.isalpha() for ch in matter_name):
            return matter_name

    return _clean_str(project.get("number"))


def _derive_invoice_amount(invoice_data: dict) -> Any:
    amounts = invoice_data.get("amounts") or {}
    if amounts.get("total") is not None:
        return amounts.get("total")

    subtotal = amounts.get("subtotal")
    if subtotal is not None:
        return subtotal

    timekeeper_amounts: List[float] = []
    for line_item in invoice_data.get("line_items", []) or []:
        amount = line_item.get("amount")
        timekeeper = _clean_str(line_item.get("person")) or _clean_str(line_item.get("abbreviation"))
        if amount is None or not timekeeper:
            continue
        try:
            timekeeper_amounts.append(float(amount))
        except (TypeError, ValueError):
            continue

    if timekeeper_amounts:
        return round(sum(timekeeper_amounts), 2)

    return None


def _derive_invoice_status(invoice_data: dict, matter_value: Optional[str], amount_value: Any, timekeeper_count: int) -> str:
    has_core_fields = all(
        [
            _clean_str(invoice_data.get("invoice_id")),
            _clean_str((invoice_data.get("supplier") or {}).get("name")),
            matter_value,
            amount_value is not None,
        ]
    )
    if has_core_fields and timekeeper_count > 0:
        return "Processed"
    if has_core_fields:
        return "Processed"
    return "Needs Review"


def _build_invoice_table_row(
    invoice_data: dict,
    *,
    filename: str,
    file_index: Optional[int],
    page_number: int,
    invoice_index_on_page: int,
    raw_text: str = "",
) -> dict:
    supplier = invoice_data.get("supplier") or {}
    line_items = invoice_data.get("line_items", []) or []
    timekeeper_count, timekeepers = _summarize_timekeepers(line_items)
    confidence_value = round(float(invoice_data.get("extraction_confidence", 0) or 0) * 100, 2)
    matter_value = _extract_matter_display(invoice_data, raw_text)
    amount_value = _derive_invoice_amount(invoice_data)

    return {
        "entry_type": "invoice_table_row",
        "filename": filename,
        "file_index": file_index,
        "page_number": page_number,
        "invoice_index_on_page": invoice_index_on_page,
        "invoice_number": _clean_str(invoice_data.get("invoice_id")),
        "vendor": _clean_str(supplier.get("name")),
        "matter": matter_value,
        "period": _format_period_label(invoice_data),
        "amount": _format_currency_amount(amount_value),
        "timekeepers": timekeeper_count,
        "timekeeper_names": timekeepers,
        "confidence": confidence_value,
        "confidence_label": f"{confidence_value:.2f}%",
        "status": _derive_invoice_status(invoice_data, matter_value, amount_value, timekeeper_count),
        "actions": ["View"],
    }


def _load_rule_index() -> dict:
    rules_path = os.path.normpath(
        os.path.join(os.path.dirname(__file__), "..", "guideline_rules", "rules_output.json")
    )
    if not os.path.exists(rules_path):
        return {}

    with open(rules_path, "r", encoding="utf-8") as rules_file:
        data = json.load(rules_file)

    return {rule.get("rule_id"): rule for rule in data.get("rules", []) if rule.get("rule_id")}


def _append_stream_rule_audit(
    audit_path: str,
    validation_report: dict,
    rule_index: dict,
    *,
    filename: str,
    file_index: int | None,
    page_number: int,
    invoice_index_on_page: int,
    invoice_data: dict,
    raw_text: str = "",
) -> None:
    if not audit_path or not validation_report:
        return

    summary = validation_report.get("summary", {})
    records = validation_report.get("records", [])
    line_items = invoice_data.get("line_items", []) or []
    supplier = invoice_data.get("supplier") or {}
    invoice_table_row = _build_invoice_table_row(
        invoice_data,
        filename=filename,
        file_index=file_index,
        page_number=page_number,
        invoice_index_on_page=invoice_index_on_page,
        raw_text=raw_text,
    )
    confidence_value = invoice_table_row.get("confidence")
    matter_value = invoice_table_row.get("matter")
    status_value = invoice_table_row.get("status")

    with open(audit_path, "a", encoding="utf-8") as audit_file:
        audit_file.write(json.dumps(invoice_table_row, ensure_ascii=False) + "\n")
        audit_file.write(
            json.dumps(
                {
                    "entry_type": "invoice_summary",
                    "filename": filename,
                    "file_index": file_index,
                    "page_number": page_number,
                    "invoice_index_on_page": invoice_index_on_page,
                    "invoice_id": invoice_data.get("invoice_id"),
                    "summary": summary,
                },
                ensure_ascii=False,
            )
            + "\n"
        )

        for line_index, line_item in enumerate(line_items, start=1):
            facts = line_item.get("facts", {}) or {}
            hours = line_item.get("hours") if line_item.get("hours") is not None else line_item.get("quantity")
            rate = line_item.get("rate") if line_item.get("rate") is not None else line_item.get("unit_price")
            amount = line_item.get("amount")

            audit_file.write(
                json.dumps(
                    {
                        "entry_type": "timekeeper_table_row",
                        "filename": filename,
                        "file_index": file_index,
                        "page_number": page_number,
                        "invoice_index_on_page": invoice_index_on_page,
                        "invoice_number": _clean_str(invoice_data.get("invoice_id")),
                        "vendor": _clean_str(supplier.get("name")),
                        "matter": matter_value,
                        "period": _format_period_label(invoice_data),
                        "timekeeper": _clean_str(line_item.get("person")) or _clean_str(line_item.get("abbreviation")),
                        "role": _clean_str(facts.get("FACT_TIMEKEEPER_ROLE")),
                        "hours": hours,
                        "rate": rate,
                        "amount": amount,
                        "amount_label": _format_currency_amount(amount),
                        "confidence": confidence_value,
                        "status": status_value,
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
            audit_file.write(
                json.dumps(
                    {
                        "entry_type": "line_item_summary",
                        "filename": filename,
                        "file_index": file_index,
                        "page_number": page_number,
                        "invoice_index_on_page": invoice_index_on_page,
                        "invoice_id": invoice_data.get("invoice_id"),
                        "line_item_index": line_index,
                        "timekeeper": line_item.get("person") or line_item.get("description"),
                        "role": facts.get("FACT_TIMEKEEPER_ROLE"),
                        "hours": hours,
                        "rate": rate,
                        "amount": amount,
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )

        for record in records:
            for result in record.get("results", []):
                rule_meta = rule_index.get(result.get("rule_id"), {})
                source = rule_meta.get("source") or {}
                audit_entry = {
                    "entry_type": "rule_result",
                    "filename": filename,
                    "file_index": file_index,
                    "page_number": page_number,
                    "invoice_index_on_page": invoice_index_on_page,
                    "invoice_id": invoice_data.get("invoice_id"),
                    "record_type": record.get("record_type"),
                    "record_index": record.get("record_index"),
                    "record_label": record.get("record_label"),
                    "rule_id": result.get("rule_id"),
                    "clause": source.get("section"),
                    "category": rule_meta.get("category"),
                    "tags": rule_meta.get("tags"),
                    "type": rule_meta.get("type"),
                    "fact_id": result.get("fact_id"),
                    "operator": result.get("operator"),
                    "expected": result.get("expected"),
                    "actual": result.get("actual"),
                    "status": result.get("status"),
                    "failure_message": result.get("failure_message"),
                    "source": {
                        "page": source.get("page"),
                        "section": source.get("section"),
                        "excerpt": source.get("excerpt"),
                    },
                }
                audit_file.write(json.dumps(audit_entry, ensure_ascii=False) + "\n")


def _normalize_block_text(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip().lower()


def _dedupe_vertical_positions(positions: List[float], min_gap: float = 72.0) -> List[float]:
    deduped: List[float] = []
    for position in sorted(positions):
        if not deduped or abs(position - deduped[-1]) >= min_gap:
            deduped.append(position)
    return deduped


def _has_strong_invoice_signals(text: str) -> bool:
    """
    Accept a detected region only when it looks like a real invoice body
    rather than a summary / payment / timekeeper section.
    """
    normalized = _normalize_block_text(text)
    if not normalized:
        return False

    strong_markers = [
        "invoice #",
        "invoice number",
        "invoice no",
        "tax invoice",
    ]
    header_markers = [
        "due on",
        "date:",
        "bill to",
        "invoice submitted to",
        "current invoice",
        "amount due",
    ]
    line_item_markers = [
        "professional services",
        "for professional services rendered",
        "type",
        "notes",
        "quantity",
        "rate",
        "service",
        "expense",
        "additional charges",
        "total",
    ]
    summary_only_markers = [
        "timekeeper summary",
        "previous balance",
        "accounts receivable transactions",
        "payment - thank you",
        "total payments and adjustments",
        "balance due",
        "outstanding balance",
        "detailed statement of account",
        "page 2 of 2",
        "page 1 of 2",
    ]

    has_strong = any(marker in normalized for marker in strong_markers)
    header_count = sum(1 for marker in header_markers if marker in normalized)
    line_item_count = sum(1 for marker in line_item_markers if marker in normalized)
    summary_count = sum(1 for marker in summary_only_markers if marker in normalized)

    if summary_count >= 2 and line_item_count == 0:
        return False
    if has_strong and line_item_count >= 2:
        return True
    if has_strong and header_count >= 2 and line_item_count >= 1 and summary_count == 0:
        return True

    return False


def _find_image_invoice_bands(image: Image.Image) -> List[Tuple[int, int]]:
    """
    Detect vertically stacked invoice bands in an image using whitespace gaps.
    Falls back to the full image if no reliable split is found.
    """
    grayscale = ImageOps.grayscale(image)
    width, height = grayscale.size
    if height < 200:
        return [(0, height)]

    binary = grayscale.point(lambda px: 255 if px > 235 else 0)
    active_rows: List[bool] = []

    for y in range(height):
        dark_pixels = 0
        for x in range(width):
            if binary.getpixel((x, y)) == 0:
                dark_pixels += 1
        active_rows.append((dark_pixels / max(width, 1)) > 0.01)

    min_band_height = max(180, height // 8)
    gap_threshold = max(30, height // 40)
    margins = max(18, height // 100)

    bands: List[Tuple[int, int]] = []
    start = None
    y = 0

    while y < height:
        if active_rows[y]:
            if start is None:
                start = y
            y += 1
            continue

        gap_start = y
        while y < height and not active_rows[y]:
            y += 1
        gap_size = y - gap_start

        if start is not None and gap_size >= gap_threshold:
            end = gap_start
            if (end - start) >= min_band_height:
                bands.append((max(0, start - margins), min(height, end + margins)))
            start = None

    if start is not None and (height - start) >= min_band_height:
        bands.append((max(0, start - margins), height))

    if len(bands) < 2:
        return [(0, height)]

    merged: List[Tuple[int, int]] = []
    for band_start, band_end in bands:
        if not merged or (band_start - merged[-1][1]) > gap_threshold:
            merged.append((band_start, band_end))
        else:
            merged[-1] = (merged[-1][0], band_end)

    return merged or [(0, height)]


def _detect_invoice_regions_on_page(page: fitz.Page) -> List[fitz.Rect]:
    """
    Detect vertically stacked invoice regions on a single PDF page.
    Falls back to the full page when multiple invoice headers cannot be detected.
    """
    blocks = page.get_text("blocks")
    if not blocks:
        return [page.rect]

    header_pattern = re.compile(
        r"\b(invoice|tax invoice|invoice number|invoice no\.?|invoice #|bill to|sold to|statement)\b",
        re.IGNORECASE,
    )
    strong_invoice_pattern = re.compile(
        r"\b(invoice number|invoice no\.?|invoice #|tax invoice)\b",
        re.IGNORECASE,
    )

    candidate_starts: List[float] = []
    for block in blocks:
        x0, y0, x1, y1, text = block[:5]
        normalized = _normalize_block_text(text)
        if not normalized:
            continue
        if strong_invoice_pattern.search(normalized):
            candidate_starts.append(max(page.rect.y0, y0 - 12))
        elif header_pattern.search(normalized) and (y1 - y0) <= 140:
            candidate_starts.append(max(page.rect.y0, y0 - 8))

    candidate_starts = _dedupe_vertical_positions(candidate_starts, min_gap=90.0)
    if len(candidate_starts) < 2:
        return [page.rect]

    boundaries = [page.rect.y0]
    for idx in range(1, len(candidate_starts)):
        midpoint = (candidate_starts[idx - 1] + candidate_starts[idx]) / 2
        boundaries.append(midpoint)
    boundaries.append(page.rect.y1)

    regions: List[fitz.Rect] = []
    for start, end in zip(boundaries, boundaries[1:]):
        if (end - start) < 120:
            continue
        regions.append(
            fitz.Rect(
                page.rect.x0,
                max(page.rect.y0, start),
                page.rect.x1,
                min(page.rect.y1, end),
            )
        )

    return regions or [page.rect]


def _write_page_region_to_pdf(source_document: fitz.Document, page_number: int, clip_rect: fitz.Rect) -> str:
    with tempfile.NamedTemporaryFile(delete=False, suffix=f"_page_{page_number + 1}_invoice.pdf") as tmp:
        region_path = tmp.name

    region_pdf = fitz.open()
    try:
        output_page = region_pdf.new_page(width=clip_rect.width, height=clip_rect.height)
        output_page.show_pdf_page(output_page.rect, source_document, page_number, clip=clip_rect)
        region_pdf.save(region_path)
    finally:
        region_pdf.close()

    return region_path


def _extract_pdf_region_text_with_ocr(source_document: fitz.Document, page_number: int, clip_rect: fitz.Rect) -> str:
    """
    OCR fallback for scanned/image PDFs that do not expose a useful text layer.
    """
    region_path = _write_page_region_to_pdf(source_document, page_number, clip_rect)
    try:
        structured_data = extract_structured_with_docai(region_path)
        return structured_data.get("raw_text", "") or ""
    except Exception:
        return ""
    finally:
        if os.path.exists(region_path):
            os.remove(region_path)


def _write_image_region_to_file(image: Image.Image, region_index: int, band: Tuple[int, int]) -> str:
    band_start, band_end = band
    with tempfile.NamedTemporaryFile(delete=False, suffix=f"_invoice_{region_index}.png") as tmp:
        region_path = tmp.name

    cropped = image.crop((0, band_start, image.width, band_end))
    cropped.save(region_path, format="PNG")
    return region_path


def _split_pdf_into_invoice_files(pdf_path: str) -> List[Tuple[int, int, str]]:
    """
    Split a PDF into one temporary PDF per detected invoice region.
    Region detection supports multiple vertically stacked invoices on the same page.
    """
    invoice_files: List[Tuple[int, int, str]] = []
    document = fitz.open(pdf_path)

    try:
        if document.page_count == 0:
            raise ValueError("Uploaded PDF has no pages")

        for page_index in range(document.page_count):
            page = document.load_page(page_index)
            invoice_regions = _detect_invoice_regions_on_page(page)
            accepted_regions: List[fitz.Rect] = []

            for region in invoice_regions:
                region_text = page.get_text(clip=region)
                if not _has_strong_invoice_signals(region_text):
                    region_text = _extract_pdf_region_text_with_ocr(document, page_index, region)
                if _has_strong_invoice_signals(region_text):
                    accepted_regions.append(region)

            page_text = page.get_text()
            if not _has_strong_invoice_signals(page_text):
                page_text = _extract_pdf_region_text_with_ocr(document, page_index, page.rect)
            if accepted_regions:
                regions_to_use = accepted_regions
            elif _has_strong_invoice_signals(page_text):
                regions_to_use = [page.rect]
            else:
                regions_to_use = []

            for region_index, region in enumerate(regions_to_use, start=1):
                region_path = _write_page_region_to_pdf(document, page_index, region)
                invoice_files.append((page_index + 1, region_index, region_path))
    finally:
        document.close()

    return invoice_files


def _split_image_into_invoice_files(image_path: str) -> List[Tuple[int, int, str]]:
    """
    Split an image into one temporary image per detected invoice band.
    Supports multiple vertically stacked invoices in a single image.
    """
    invoice_files: List[Tuple[int, int, str]] = []
    with Image.open(image_path) as image:
        normalized_image = image.convert("RGB")
        invoice_bands = _find_image_invoice_bands(normalized_image)
        accepted_bands: List[Tuple[int, int]] = []

        for band in invoice_bands:
            band_start, band_end = band
            cropped = normalized_image.crop((0, band_start, normalized_image.width, band_end))
            temp_band_path = None
            try:
                with tempfile.NamedTemporaryFile(delete=False, suffix=".png") as tmp:
                    temp_band_path = tmp.name
                cropped.save(temp_band_path, format="PNG")
                structured_data = extract_structured_with_docai(temp_band_path)
                band_text = structured_data.get("raw_text", "")
                if _has_strong_invoice_signals(band_text):
                    accepted_bands.append(band)
            except Exception:
                pass
            finally:
                if temp_band_path and os.path.exists(temp_band_path):
                    os.remove(temp_band_path)

        if accepted_bands:
            bands_to_use = accepted_bands
        else:
            full_image_temp = None
            full_image_text = ""
            try:
                with tempfile.NamedTemporaryFile(delete=False, suffix=".png") as tmp:
                    full_image_temp = tmp.name
                normalized_image.save(full_image_temp, format="PNG")
                structured_data = extract_structured_with_docai(full_image_temp)
                full_image_text = structured_data.get("raw_text", "")
            except Exception:
                full_image_text = ""
            finally:
                if full_image_temp and os.path.exists(full_image_temp):
                    os.remove(full_image_temp)

            bands_to_use = [(0, normalized_image.height)] if _has_strong_invoice_signals(full_image_text) else []

        for band_index, band in enumerate(bands_to_use, start=1):
            region_path = _write_image_region_to_file(normalized_image, band_index, band)
            invoice_files.append((1, band_index, region_path))

    return invoice_files


def _split_document_into_invoice_files(file_path: str, ext: str) -> List[Tuple[int, int, str]]:
    if ext == "pdf":
        return _split_pdf_into_invoice_files(file_path)
    if ext in {"png", "jpg", "jpeg"}:
        return _split_image_into_invoice_files(file_path)
    raise ValueError(f"Streaming extraction does not support .{ext} files")


def _stream_document_invoice_results(
    file_path: str,
    original_filename: str,
    ext: str,
    *,
    audit_path: str | None = None,
    file_index: int | None = None,
) -> Generator[str, None, None]:
    """
    Stream one extracted invoice JSON per detected invoice region as NDJSON.
    """
    invoice_files: List[Tuple[int, int, str]] = []
    rule_index = _load_rule_index() if audit_path else {}

    try:
        invoice_files = _split_document_into_invoice_files(file_path, ext)
        total_invoices = len(invoice_files)
        filename_root, _ = os.path.splitext(original_filename)

        yield json.dumps(
            {
                "type": "start",
                "filename": original_filename,
                "total_invoices_expected": total_invoices,
                "audit_jsonl_path": audit_path,
                "assumption": (
                    "PDFs are split using repeated invoice-header text blocks; images are split using vertical whitespace bands."
                ),
            }
        ) + "\n"

        for page_number, invoice_index, invoice_path in invoice_files:
            try:
                structured_data = extract_structured_with_docai(invoice_path)
                final_data = structure_with_openai(structured_data)
                output_ext = ".pdf" if ext == "pdf" else ".png"
                segmented_filename = f"{filename_root}_page_{page_number}_invoice_{invoice_index}{output_ext}"
                public_url = _upload_to_gcs_and_get_url(invoice_path, segmented_filename)
                invoice_table_row = _build_invoice_table_row(
                    final_data,
                    filename=original_filename,
                    file_index=file_index,
                    page_number=page_number,
                    invoice_index_on_page=invoice_index,
                    raw_text=structured_data.get("raw_text", ""),
                )

                yield json.dumps(
                    {
                        "type": "invoice",
                        "filename": original_filename,
                        "page_number": page_number,
                        "invoice_index_on_page": invoice_index,
                        "invoice_url": public_url,
                        "invoice_table_row": invoice_table_row,
                        **final_data,
                    }
                ) + "\n"

                validation_report = {"summary": {"rules_loaded": 0, "records_checked": 0, "matches": 0, "failures": 0, "no_match": 0}, "records": []}
                try:
                    from api import _validate_invoice_against_rules
                    validation_report = _validate_invoice_against_rules(final_data, filename=segmented_filename)
                except Exception:
                    pass
                _append_stream_rule_audit(
                    audit_path,
                    validation_report,
                    rule_index,
                    filename=original_filename,
                    file_index=file_index,
                    page_number=page_number,
                    invoice_index_on_page=invoice_index,
                    invoice_data=final_data,
                    raw_text=structured_data.get("raw_text", ""),
                )
            except Exception as exc:
                yield json.dumps(
                    {
                        "type": "error",
                        "filename": original_filename,
                        "page_number": page_number,
                        "invoice_index_on_page": invoice_index,
                        "error": str(exc),
                    }
                ) + "\n"

        yield json.dumps(
            {
                "type": "complete",
                "filename": original_filename,
                "total_invoices_streamed": total_invoices,
            }
        ) + "\n"
    finally:
        for _, _, invoice_path in invoice_files:
            if os.path.exists(invoice_path):
                os.remove(invoice_path)
        if os.path.exists(file_path):
            os.remove(file_path)


def _stream_batch_invoice_results(batch_files: List[Tuple[str, str, str]]) -> Generator[str, None, None]:
    """
    Stream invoice extraction results for multiple uploaded documents as NDJSON.
    Each document is processed independently and emitted incrementally.
    """
    audit_path = _create_stream_audit_path("batch_stream_audit")

    yield json.dumps(
        {
            "type": "batch_start",
            "total_files_received": len(batch_files),
            "audit_jsonl_path": audit_path,
        }
    ) + "\n"

    for file_index, (original_filename, tmp_path, ext) in enumerate(batch_files, start=1):
        if ext not in SUPPORTED_FORMATS:
            yield json.dumps(
                {
                    "type": "file_error",
                    "file_index": file_index,
                    "filename": original_filename,
                    "error": f"Unsupported file format '.{ext}'. Supported: {SUPPORTED_FORMATS}",
                }
            ) + "\n"
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
            continue

        yield json.dumps(
            {
                "type": "file_start",
                "file_index": file_index,
                "filename": original_filename,
            }
        ) + "\n"

        try:
            for event_line in _stream_document_invoice_results(
                tmp_path,
                original_filename,
                ext,
                audit_path=audit_path,
                file_index=file_index,
            ):
                event = json.loads(event_line)
                event["file_index"] = file_index
                yield json.dumps(event) + "\n"
        except Exception as exc:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
            yield json.dumps(
                {
                    "type": "file_error",
                    "file_index": file_index,
                    "filename": original_filename,
                    "error": str(exc),
                }
            ) + "\n"

        yield json.dumps(
            {
                "type": "file_complete",
                "file_index": file_index,
                "filename": original_filename,
            }
        ) + "\n"

    yield json.dumps(
        {
            "type": "batch_complete",
            "total_files_received": len(batch_files),
        }
    ) + "\n"

app = FastAPI(
    title="Invoice Text Extraction API",
    description="Upload invoices and get structured data extracted using Document AI + OpenAI",
    version="1.0.0",
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allow all origins - restrict this in production
    allow_credentials=True,
    allow_methods=["*"],  # Allow all methods (GET, POST, etc.)
    allow_headers=["*"],  # Allow all headers
)


@app.post("/extract-invoice-single")
async def extract_invoice(file: UploadFile = File(...)):
    """
    Upload an invoice image/PDF and get structured JSON data back.
    Supported formats: pdf, png, jpg, jpeg
    """

    # Validate file extension
    ext = file.filename.split(".")[-1].lower()
    if ext not in SUPPORTED_FORMATS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file format '.{ext}'. Supported: {SUPPORTED_FORMATS}",
        )

    tmp_path = None
    try:
        # Save uploaded file to a temp location
        with tempfile.NamedTemporaryFile(delete=False, suffix=f".{ext}") as tmp:
            content = await file.read()
            tmp.write(content)
            tmp_path = tmp.name

        # Upload to GCS and get public URL
        public_url = _upload_to_gcs_and_get_url(tmp_path, file.filename)

        # Step 1: Extract structured data with confidence from Document AI
        structured_data = extract_structured_with_docai(tmp_path)

        # Step 2: Structure with OpenAI
        final_data = structure_with_openai(structured_data)

        return JSONResponse(
            content={
                "filename": file.filename,
                "invoice_url": public_url,
                **final_data,
            }
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    finally:
        # Clean up temp file
        if tmp_path and os.path.exists(tmp_path):
            os.remove(tmp_path)


@app.post("/extract-invoice-stream")
async def extract_invoice_stream(file: UploadFile = File(...)):
    """
    Upload a PDF or image containing one or more invoices and stream one JSON result per detected invoice.
    Stream format is NDJSON: one JSON object per line.
    """
    ext = file.filename.split(".")[-1].lower()
    if ext not in SUPPORTED_FORMATS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file format '.{ext}'. Supported: {SUPPORTED_FORMATS}",
        )

    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=f".{ext}") as tmp:
            content = await file.read()
            tmp.write(content)
            tmp_path = tmp.name
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    audit_path = _create_stream_audit_path("single_stream_audit")

    return StreamingResponse(
        _stream_document_invoice_results(tmp_path, file.filename, ext, audit_path=audit_path),
        media_type="application/x-ndjson",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/extract-invoice-batch-stream")
async def extract_invoice_batch_stream(files: List[UploadFile] = File(...)):
    """
    Upload multiple PDFs/images and stream invoice JSON results incrementally for the whole batch.
    Stream format is NDJSON: one JSON object per line.
    """
    if not files:
        raise HTTPException(status_code=400, detail="No files provided")

    batch_files: List[Tuple[str, str, str]] = []

    try:
        for file in files:
            ext = file.filename.split(".")[-1].lower()
            with tempfile.NamedTemporaryFile(delete=False, suffix=f".{ext}") as tmp:
                content = await file.read()
                tmp.write(content)
                batch_files.append((file.filename, tmp.name, ext))
    except Exception as e:
        for _, tmp_path, _ in batch_files:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        raise HTTPException(status_code=500, detail=str(e))

    return StreamingResponse(
        _stream_batch_invoice_results(batch_files),
        media_type="application/x-ndjson",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/extract-invoice-batch")
async def extract_batch(files: List[UploadFile] = File(...)):
    """
    Upload multiple invoice files at once and get structured JSON for each.
    Supported formats: pdf, png, jpg, jpeg
    Returns results and errors separately — failed files don't block the rest.
    """
    if not files:
        raise HTTPException(status_code=400, detail="No files provided")

    results = []
    errors = []

    for file in files:
        tmp_path = None
        try:
            ext = file.filename.split(".")[-1].lower()
            if ext not in SUPPORTED_FORMATS:
                errors.append({
                    "filename": file.filename,
                    "error": f"Unsupported file format '.{ext}'. Supported: {SUPPORTED_FORMATS}",
                })
                continue

            with tempfile.NamedTemporaryFile(delete=False, suffix=f".{ext}") as tmp:
                content = await file.read()
                tmp.write(content)
                tmp_path = tmp.name

            # Upload to GCS and get public URL
            public_url = _upload_to_gcs_and_get_url(tmp_path, file.filename)

            structured_data = extract_structured_with_docai(tmp_path)
            final_data = structure_with_openai(structured_data)
            results.append({"filename": file.filename, "invoice_url": public_url, **final_data})

        except Exception as e:
            errors.append({"filename": file.filename, "error": str(e)})
        finally:
            if tmp_path and os.path.exists(tmp_path):
                os.remove(tmp_path)

    return JSONResponse(content={"count": len(results), "invoices": results, "errors": errors})


# ── Google Drive ──────────────────────────────────────────────────────────────

@app.post("/invoices-gdrive-list")
async def list_gdrive_invoices(body: GDriveListRequest):
    """
    List all supported invoice files in a Google Drive folder using user-provided credentials.
    User provides their folder_url and service_account_key.
    Returns file_id, name, and size for each file.
    """
    if not body.folder_url:
        raise HTTPException(status_code=400, detail="folder_url is required")
    if not body.service_account_key:
        raise HTTPException(status_code=400, detail="service_account_key is required")

    try:
        # Extract folder ID from URL
        folder_id = _extract_folder_id_from_url(body.folder_url)
        
        # Build Drive service with user's credentials
        credentials = _drive_credentials_from_dict(body.service_account_key)
        drive_service = build("drive", "v3", credentials=credentials)

        # List files in the folder
        query = f"'{folder_id}' in parents and trashed=false"
        results = drive_service.files().list(
            q=query,
            fields="files(id, name, size)",
            pageSize=1000
        ).execute()
        
        files = results.get("files", [])
        
        # Filter by supported formats
        invoices = [
            {"file_id": f["id"], "name": f["name"], "size": int(f.get("size", 0))}
            for f in files
            if f["name"].split(".")[-1].lower() in SUPPORTED_FORMATS
        ]
        
        return JSONResponse(content={"count": len(invoices), "invoices": invoices})
        
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to list Drive folder: {str(e)}")


@app.post("/extract-invoice-gdrive")
async def extract_gdrive_invoice(body: GDriveExtractRequest):
    """
    Extract text from a single Google Drive file using user-provided credentials.
    User provides their file_id and service_account_key to access files in their own Drive.
    """
    if not body.file_id:
        raise HTTPException(status_code=400, detail="file_id is required")
    if not body.service_account_key:
        raise HTTPException(status_code=400, detail="service_account_key is required")

    tmp_path = None
    try:
        # Build Drive service with user's credentials
        credentials = _drive_credentials_from_dict(body.service_account_key)
        drive_service = build("drive", "v3", credentials=credentials)

        # Get file metadata
        meta = drive_service.files().get(fileId=body.file_id, fields="name").execute()
        filename = meta["name"]
        ext = filename.split(".")[-1].lower()
        
        if ext not in SUPPORTED_FORMATS:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported format '.{ext}'. Supported: {SUPPORTED_FORMATS}"
            )

        # Download file to temp location
        with tempfile.NamedTemporaryFile(delete=False, suffix=f".{ext}") as tmp:
            tmp_path = tmp.name

        request = drive_service.files().get_media(fileId=body.file_id)
        with open(tmp_path, "wb") as fh:
            downloader = MediaIoBaseDownload(fh, request)
            done = False
            while not done:
                _, done = downloader.next_chunk()

        # Upload to GCS and get public URL
        public_url = _upload_to_gcs_and_get_url(tmp_path, filename)

        # Extract and structure data
        extracted = _download_and_extract(tmp_path)
        return JSONResponse(content={
            "file_id": body.file_id,
            "filename": filename,
            "invoice_url": public_url,
            **extracted
        })

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to extract from Drive: {str(e)}")
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.remove(tmp_path)


# ── Google Cloud Storage ──────────────────────────────────────────────────────

@app.post("/invoice-gcs-list")
async def list_gcs_invoices(body: GCSListRequest):
    """
    List all supported invoice files in user's GCS bucket under specified prefix.
    User provides their bucket name, folder prefix, and service_account_key.
    Returns blob_name and size for each file.
    """
    if not body.bucket:
        raise HTTPException(status_code=400, detail="bucket is required")
    if not body.service_account_key:
        raise HTTPException(status_code=400, detail="service_account_key is required")

    try:
        # Create client with user's credentials
        credentials = _gcs_credentials_from_dict(body.service_account_key)
        project_id = body.service_account_key.get("project_id")
        client = storage.Client(credentials=credentials, project=project_id)
        
        # List blobs with user's prefix
        prefix = body.prefix if body.prefix else ""
        blobs = client.bucket(body.bucket).list_blobs(prefix=prefix)
        
        files = [
            {"blob_name": b.name, "size": b.size}
            for b in blobs
            if not b.name.endswith("/")
            and b.name.split(".")[-1].lower() in SUPPORTED_FORMATS
        ]
        
        return JSONResponse(content={"count": len(files), "invoices": files})
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to list GCS bucket: {str(e)}")


@app.post("/extract-invoice-gcs")
async def extract_gcs_invoice(body: GCSExtractRequest):
    """
    Extract text from a single GCS file using user-provided credentials.
    User provides their bucket name, file_path, and service_account_key.
    """
    if not body.bucket:
        raise HTTPException(status_code=400, detail="bucket is required")
    if not body.file_path:
        raise HTTPException(status_code=400, detail="file_path is required")
    if not body.service_account_key:
        raise HTTPException(status_code=400, detail="service_account_key is required")

    tmp_path = None
    try:
        # Validate file format
        ext = body.file_path.split(".")[-1].lower()
        if ext not in SUPPORTED_FORMATS:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported format '.{ext}'. Supported: {SUPPORTED_FORMATS}"
            )

        # Create client with user's credentials
        credentials = _gcs_credentials_from_dict(body.service_account_key)
        project_id = body.service_account_key.get("project_id")
        client = storage.Client(credentials=credentials, project=project_id)
        
        # Download file
        bucket = client.bucket(body.bucket)
        blob = bucket.blob(body.file_path)
        
        with tempfile.NamedTemporaryFile(delete=False, suffix=f".{ext}") as tmp:
            tmp_path = tmp.name

        blob.download_to_filename(tmp_path)
        
        # Upload to our GCS bucket and get public URL
        filename = os.path.basename(body.file_path)
        public_url = _upload_to_gcs_and_get_url(tmp_path, filename)
        
        # Extract and structure data
        extracted = _download_and_extract(tmp_path)
        return JSONResponse(content={
            "blob_name": body.file_path,
            "invoice_url": public_url,
            **extracted
        })

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to extract from GCS: {str(e)}")
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.remove(tmp_path)


# ── LEDES Invoices ────────────────────────────────────────────────────────────

@app.post("/extract-ledes-invoice-batch")
async def extract_ledes_batch(files: List[UploadFile] = File(...)):
    """
    Upload multiple folders containing LEDES invoice pairs (PDF + .ledes files) and get structured JSON for each.
    Each folder should contain a PDF and .ledes file with the same base name.
    Files are uploaded with paths like: folder1/invoice.pdf, folder1/invoice.ledes, folder2/invoice.pdf, etc.
    Returns results and errors separately — failed folders don't block the rest.
    """
    if not files:
        raise HTTPException(status_code=400, detail="No files provided")

    # Group files by folder path
    folder_groups = {}
    for file in files:
        # Extract folder path from filename (e.g., "folder1/invoice.pdf" -> "folder1")
        path_parts = file.filename.split("/")
        if len(path_parts) < 2:
            continue  # Skip files not in a folder
        
        folder_name = path_parts[0]
        file_name = path_parts[-1]
        ext = file_name.split(".")[-1].lower()
        
        if folder_name not in folder_groups:
            folder_groups[folder_name] = {}
        
        if ext == "pdf":
            folder_groups[folder_name]["pdf"] = file
        elif ext == "ledes":
            folder_groups[folder_name]["ledes"] = file

    results = []
    errors = []

    for folder_name, file_pair in folder_groups.items():
        pdf_tmp = None
        ledes_tmp = None
        
        try:
            # Check if we have both PDF and LEDES
            if "pdf" not in file_pair:
                errors.append({
                    "folder": folder_name,
                    "error": "Missing PDF file in this folder"
                })
                continue
            
            if "ledes" not in file_pair:
                errors.append({
                    "folder": folder_name,
                    "error": "Missing .ledes file in this folder"
                })
                continue

            # Save PDF to temp file
            with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
                pdf_content = await file_pair["pdf"].read()
                tmp.write(pdf_content)
                pdf_tmp = tmp.name

            # Save LEDES to temp file
            with tempfile.NamedTemporaryFile(delete=False, suffix=".ledes") as tmp:
                ledes_content = await file_pair["ledes"].read()
                tmp.write(ledes_content)
                ledes_tmp = tmp.name

            # Upload PDF to GCS and get public URL
            pdf_public_url = _upload_to_gcs_and_get_url(pdf_tmp, file_pair["pdf"].filename)
            
            # Upload LEDES to GCS and get public URL
            ledes_public_url = _upload_to_gcs_and_get_url(ledes_tmp, file_pair["ledes"].filename)

            # Extract and structure
            final_data = extract_ledes_invoice(pdf_tmp, ledes_tmp)
            results.append({
                "folder": folder_name,
                "pdf_url": pdf_public_url,
                "ledes_url": ledes_public_url,
                **final_data
            })

        except Exception as e:
            errors.append({"folder": folder_name, "error": str(e)})
        finally:
            if pdf_tmp and os.path.exists(pdf_tmp):
                os.remove(pdf_tmp)
            if ledes_tmp and os.path.exists(ledes_tmp):
                os.remove(ledes_tmp)

    return JSONResponse(content={"count": len(results), "invoices": results, "errors": errors})


@app.post("/ledes-invoice-gdrive-list")
async def list_ledes_gdrive_invoices(body: LedesGDriveListRequest):
    """
    List all folders recursively in a Google Drive folder, showing nesting structure.
    Returns folders that contain both PDF and .ledes files with matching base names.
    """
    if not body.folder_url:
        raise HTTPException(status_code=400, detail="folder_url is required")
    if not body.service_account_key:
        raise HTTPException(status_code=400, detail="service_account_key is required")

    try:
        folder_id = _extract_folder_id_from_url(body.folder_url)
        credentials = _drive_credentials_from_dict(body.service_account_key)
        drive_service = build("drive", "v3", credentials=credentials)

        def list_folder_recursive(folder_id, path=""):
            """Recursively list all folders and files with their paths."""
            query = f"'{folder_id}' in parents and trashed=false"
            results = drive_service.files().list(
                q=query,
                fields="files(id, name, mimeType, size)",
                pageSize=1000
            ).execute()
            
            files = results.get("files", [])
            folder_structure = []
            
            for f in files:
                current_path = f"{path}/{f['name']}" if path else f['name']
                
                if f['mimeType'] == 'application/vnd.google-apps.folder':
                    # Recursively list subfolders
                    subfolder_data = list_folder_recursive(f['id'], current_path)
                    folder_structure.append({
                        "type": "folder",
                        "folder_id": f['id'],
                        "name": f['name'],
                        "path": current_path,
                        "contents": subfolder_data
                    })
                else:
                    # Regular file
                    folder_structure.append({
                        "type": "file",
                        "file_id": f['id'],
                        "name": f['name'],
                        "path": current_path,
                        "size": int(f.get("size", 0))
                    })
            
            return folder_structure
        
        # Get full folder structure
        structure = list_folder_recursive(folder_id)
        
        # Find folders containing PDF + LEDES pairs
        def find_ledes_folders(items, parent_path=""):
            """Find folders that contain both PDF and LEDES files."""
            ledes_folders = []
            
            for item in items:
                if item['type'] == 'folder':
                    # Check if this folder contains PDF + LEDES pair
                    files_in_folder = [f for f in item.get('contents', []) if f['type'] == 'file']
                    
                    # Group by base name
                    file_map = {}
                    for f in files_in_folder:
                        base_name = os.path.splitext(f['name'])[0]
                        ext = f['name'].split(".")[-1].lower()
                        
                        if base_name not in file_map:
                            file_map[base_name] = {}
                        
                        if ext == "pdf":
                            file_map[base_name]["pdf"] = f
                        elif ext == "ledes":
                            file_map[base_name]["ledes"] = f
                    
                    # Check for complete pairs
                    pairs = []
                    for base_name, pair in file_map.items():
                        if "pdf" in pair and "ledes" in pair:
                            pairs.append({
                                "base_name": base_name,
                                "pdf": pair["pdf"],
                                "ledes": pair["ledes"]
                            })
                    
                    if pairs:
                        ledes_folders.append({
                            "folder_id": item['folder_id'],
                            "folder_name": item['name'],
                            "folder_path": item['path'],
                            "pairs": pairs
                        })
                    
                    # Recursively check subfolders
                    ledes_folders.extend(find_ledes_folders(item.get('contents', []), item['path']))
            
            return ledes_folders
        
        ledes_folders = find_ledes_folders(structure)
        
        return JSONResponse(content={
            "folder_structure": structure,
            "ledes_folders": ledes_folders,
            "count": len(ledes_folders)
        })
        
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to list Drive folder: {str(e)}")


@app.post("/extract-ledes-invoice-gdrive")
async def extract_ledes_gdrive_invoice(body: LedesGDriveExtractRequest):
    """
    Extract text from a LEDES invoice pair (PDF + .ledes) from a Google Drive folder.
    User provides folder URL containing both PDF and .ledes files with matching base names.
    """
    if not body.folder_url:
        raise HTTPException(status_code=400, detail="folder_url is required")
    if not body.service_account_key:
        raise HTTPException(status_code=400, detail="service_account_key is required")

    pdf_tmp = None
    ledes_tmp = None
    
    try:
        folder_id = _extract_folder_id_from_url(body.folder_url)
        credentials = _drive_credentials_from_dict(body.service_account_key)
        drive_service = build("drive", "v3", credentials=credentials)

        # List files in the folder
        query = f"'{folder_id}' in parents and trashed=false"
        results = drive_service.files().list(
            q=query,
            fields="files(id, name, size)",
            pageSize=1000
        ).execute()
        
        files = results.get("files", [])
        
        # Find PDF and LEDES files
        pdf_file = None
        ledes_file = None
        
        for f in files:
            ext = f["name"].split(".")[-1].lower()
            if ext == "pdf" and not pdf_file:
                pdf_file = f
            elif ext == "ledes" and not ledes_file:
                ledes_file = f
        
        if not pdf_file:
            raise HTTPException(status_code=404, detail="No PDF file found in the folder")
        if not ledes_file:
            raise HTTPException(status_code=404, detail="No .ledes file found in the folder")

        # Download PDF
        with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
            pdf_tmp = tmp.name

        request = drive_service.files().get_media(fileId=pdf_file["id"])
        with open(pdf_tmp, "wb") as fh:
            downloader = MediaIoBaseDownload(fh, request)
            done = False
            while not done:
                _, done = downloader.next_chunk()

        # Download LEDES
        with tempfile.NamedTemporaryFile(delete=False, suffix=".ledes") as tmp:
            ledes_tmp = tmp.name

        request = drive_service.files().get_media(fileId=ledes_file["id"])
        with open(ledes_tmp, "wb") as fh:
            downloader = MediaIoBaseDownload(fh, request)
            done = False
            while not done:
                _, done = downloader.next_chunk()

        # Upload to GCS and get public URLs
        pdf_public_url = _upload_to_gcs_and_get_url(pdf_tmp, pdf_file["name"])
        ledes_public_url = _upload_to_gcs_and_get_url(ledes_tmp, ledes_file["name"])

        # Extract and structure
        extracted = extract_ledes_invoice(pdf_tmp, ledes_tmp)
        return JSONResponse(content={
            "folder_url": body.folder_url,
            "pdf_filename": pdf_file["name"],
            "ledes_filename": ledes_file["name"],
            "pdf_url": pdf_public_url,
            "ledes_url": ledes_public_url,
            **extracted
        })

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to extract LEDES from Drive: {str(e)}")
    finally:
        if pdf_tmp and os.path.exists(pdf_tmp):
            os.remove(pdf_tmp)
        if ledes_tmp and os.path.exists(ledes_tmp):
            os.remove(ledes_tmp)


@app.post("/ledes-invoice-gcs-list")
async def list_ledes_gcs_invoices(body: LedesGCSListRequest):
    """
    List all folders and files recursively in a GCS bucket, showing complete nesting structure.
    Returns folders that contain both PDF and .ledes files with matching base names.
    """
    if not body.bucket:
        raise HTTPException(status_code=400, detail="bucket is required")
    if not body.service_account_key:
        raise HTTPException(status_code=400, detail="service_account_key is required")

    try:
        credentials = _gcs_credentials_from_dict(body.service_account_key)
        project_id = body.service_account_key.get("project_id")
        client = storage.Client(credentials=credentials, project=project_id)
        
        prefix = body.prefix if body.prefix else ""
        blobs = list(client.bucket(body.bucket).list_blobs(prefix=prefix))
        
        # Build nested folder structure
        def build_tree(blobs):
            """Build a nested tree structure from flat blob list."""
            tree = {}
            
            for blob in blobs:
                if blob.name.endswith("/"):
                    continue  # Skip folder markers
                
                parts = blob.name.split("/")
                current = tree
                
                # Build nested structure
                for i, part in enumerate(parts[:-1]):
                    if part not in current:
                        current[part] = {"_type": "folder", "_path": "/".join(parts[:i+1]), "_contents": {}}
                    current = current[part]["_contents"]
                
                # Add file
                file_name = parts[-1]
                current[file_name] = {
                    "_type": "file",
                    "_path": blob.name,
                    "_size": blob.size
                }
            
            return tree
        
        def tree_to_list(tree, parent_path=""):
            """Convert tree structure to list format."""
            result = []
            
            for name, data in tree.items():
                if data["_type"] == "folder":
                    contents = tree_to_list(data["_contents"], data["_path"])
                    result.append({
                        "type": "folder",
                        "name": name,
                        "path": data["_path"],
                        "contents": contents
                    })
                else:
                    result.append({
                        "type": "file",
                        "name": name,
                        "path": data["_path"],
                        "size": data["_size"]
                    })
            
            return result
        
        tree = build_tree(blobs)
        structure = tree_to_list(tree)
        
        # Find folders containing PDF + LEDES pairs
        def find_ledes_folders(items):
            """Find folders that contain both PDF and LEDES files."""
            ledes_folders = []
            
            for item in items:
                if item['type'] == 'folder':
                    # Check if this folder contains PDF + LEDES pair
                    files_in_folder = [f for f in item.get('contents', []) if f['type'] == 'file']
                    
                    # Group by base name
                    file_map = {}
                    for f in files_in_folder:
                        base_name = os.path.splitext(f['name'])[0]
                        ext = f['name'].split(".")[-1].lower()
                        
                        if base_name not in file_map:
                            file_map[base_name] = {}
                        
                        if ext == "pdf":
                            file_map[base_name]["pdf"] = f
                        elif ext == "ledes":
                            file_map[base_name]["ledes"] = f
                    
                    # Check for complete pairs
                    pairs = []
                    for base_name, pair in file_map.items():
                        if "pdf" in pair and "ledes" in pair:
                            pairs.append({
                                "base_name": base_name,
                                "pdf": pair["pdf"],
                                "ledes": pair["ledes"]
                            })
                    
                    if pairs:
                        ledes_folders.append({
                            "folder_name": item['name'],
                            "folder_path": item['path'],
                            "pairs": pairs
                        })
                    
                    # Recursively check subfolders
                    ledes_folders.extend(find_ledes_folders(item.get('contents', [])))
            
            return ledes_folders
        
        ledes_folders = find_ledes_folders(structure)
        
        return JSONResponse(content={
            "folder_structure": structure,
            "ledes_folders": ledes_folders,
            "count": len(ledes_folders)
        })
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to list GCS bucket: {str(e)}")


@app.post("/extract-ledes-invoice-gcs")
async def extract_ledes_gcs_invoice(body: LedesGCSExtractRequest):
    """
    Extract text from a LEDES invoice pair (PDF + .ledes) from a GCS folder.
    User provides bucket name and folder path containing both PDF and .ledes files.
    """
    if not body.bucket:
        raise HTTPException(status_code=400, detail="bucket is required")
    if not body.folder_path:
        raise HTTPException(status_code=400, detail="folder_path is required")
    if not body.service_account_key:
        raise HTTPException(status_code=400, detail="service_account_key is required")

    pdf_tmp = None
    ledes_tmp = None
    
    try:
        credentials = _gcs_credentials_from_dict(body.service_account_key)
        project_id = body.service_account_key.get("project_id")
        client = storage.Client(credentials=credentials, project=project_id)
        
        bucket = client.bucket(body.bucket)
        
        # Ensure folder_path ends with /
        folder_prefix = body.folder_path if body.folder_path.endswith("/") else f"{body.folder_path}/"
        
        # List files in the folder
        blobs = list(bucket.list_blobs(prefix=folder_prefix))
        
        # Find PDF and LEDES files
        pdf_blob = None
        ledes_blob = None
        
        for blob in blobs:
            # Skip the folder itself
            if blob.name == folder_prefix:
                continue
            
            # Only look at files directly in this folder (not subfolders)
            relative_path = blob.name[len(folder_prefix):]
            if "/" in relative_path:
                continue
            
            ext = blob.name.split(".")[-1].lower()
            if ext == "pdf" and not pdf_blob:
                pdf_blob = blob
            elif ext == "ledes" and not ledes_blob:
                ledes_blob = blob
        
        if not pdf_blob:
            raise HTTPException(status_code=404, detail=f"No PDF file found in folder: {body.folder_path}")
        if not ledes_blob:
            raise HTTPException(status_code=404, detail=f"No .ledes file found in folder: {body.folder_path}")
        
        # Download PDF
        with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
            pdf_tmp = tmp.name
        pdf_blob.download_to_filename(pdf_tmp)
        
        # Download LEDES
        with tempfile.NamedTemporaryFile(delete=False, suffix=".ledes") as tmp:
            ledes_tmp = tmp.name
        ledes_blob.download_to_filename(ledes_tmp)
        
        # Upload to our GCS bucket and get public URLs
        pdf_filename = os.path.basename(pdf_blob.name)
        ledes_filename = os.path.basename(ledes_blob.name)
        pdf_public_url = _upload_to_gcs_and_get_url(pdf_tmp, pdf_filename)
        ledes_public_url = _upload_to_gcs_and_get_url(ledes_tmp, ledes_filename)
        
        # Extract and structure
        extracted = extract_ledes_invoice(pdf_tmp, ledes_tmp)
        return JSONResponse(content={
            "folder_path": body.folder_path,
            "pdf_blob_name": pdf_blob.name,
            "ledes_blob_name": ledes_blob.name,
            "pdf_url": pdf_public_url,
            "ledes_url": ledes_public_url,
            **extracted
        })

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to extract LEDES from GCS: {str(e)}")
    finally:
        if pdf_tmp and os.path.exists(pdf_tmp):
            os.remove(pdf_tmp)
        if ledes_tmp and os.path.exists(ledes_tmp):
            os.remove(ledes_tmp)


@app.get("/health")
async def health_check():
    return {"status": "ok"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8002)
