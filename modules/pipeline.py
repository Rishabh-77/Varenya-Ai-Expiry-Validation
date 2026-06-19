from __future__ import annotations

import re
import uuid
from pathlib import Path
from typing import Any, BinaryIO

from .audit_logger import log_scan
from .barcode_decoder import decode_barcode, itf14_from_ocr_text
from .data_fusion import fuse_extraction_data
from .date_parser import extract_dates_and_batch
from .image_preprocessing import preprocess_image
from .ocr_engine import extract_text
from .sku_lookup import find_sku
from .validation_engine import validate_scan


ROOT_DIR = Path(__file__).resolve().parents[1]
UPLOAD_DIR = ROOT_DIR / "outputs" / "uploads"


def process_scan(
    uploaded_file: Any,
    operator_id: str = "operator-001",
    location: str = "dark-store-001",
    processing_mode: str = "Real OCR/Barcode Mode",
    save_audit: bool = True,
) -> dict[str, Any]:
    scan_id = f"scan_{uuid.uuid4().hex[:12]}"
    image_path = save_uploaded_file(uploaded_file, scan_id)
    processed_path, preprocessing = preprocess_image(image_path)

    barcode = decode_barcode(processed_path)
    ocr = extract_text(processed_path)
    if not barcode.get("barcode_found"):
        barcode = itf14_from_ocr_text(ocr.get("raw_text")) or barcode
    parsed = extract_dates_and_batch(ocr.get("raw_text"), lines=ocr.get("lines"))

    extracted = fuse_extraction_data(
        parsed_ocr=parsed,
        barcode=barcode,
        ocr=ocr,
        processing_mode=processing_mode,
    )
    sku = find_sku(extracted.get("gtin"))
    validation = validate_scan(extracted, sku)

    result = {
        "scan_id": scan_id,
        "image_path": str(image_path),
        "processed_image_path": str(processed_path),
        "processing_mode": processing_mode,
        "preprocessing": preprocessing,
        "ocr": ocr,
        "barcode": barcode,
        "parsed": parsed,
        "extracted": extracted,
        "sku": sku,
        "validation": validation,
    }

    if save_audit:
        log_scan(_audit_record_from_result(result, operator_id, location))

    return result


def save_uploaded_file(uploaded_file: Any, scan_id: str) -> Path:
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    original_name = getattr(uploaded_file, "name", "upload.jpg")
    suffix = Path(original_name).suffix.lower() or ".jpg"
    safe_stem = re.sub(r"[^A-Za-z0-9_.-]+", "_", Path(original_name).stem)[:60]
    target = UPLOAD_DIR / f"{scan_id}_{safe_stem}{suffix}"

    data = _read_uploaded_bytes(uploaded_file)
    target.write_bytes(data)
    return target


def _read_uploaded_bytes(uploaded_file: Any) -> bytes:
    if isinstance(uploaded_file, (str, Path)):
        return Path(uploaded_file).read_bytes()
    if isinstance(uploaded_file, bytes):
        return uploaded_file
    if hasattr(uploaded_file, "getbuffer"):
        return bytes(uploaded_file.getbuffer())
    if hasattr(uploaded_file, "read"):
        handle: BinaryIO = uploaded_file
        return handle.read()
    raise TypeError("Unsupported uploaded_file type.")


def _audit_record_from_result(
    result: dict[str, Any], operator_id: str, location: str
) -> dict[str, Any]:
    extracted = result["extracted"]
    sku = result.get("sku") or {}
    validation = result["validation"]
    barcode = result["barcode"]
    ocr = result["ocr"]
    parsed = result["parsed"]

    return {
        "scan_id": result["scan_id"],
        "operator_id": operator_id,
        "location": location,
        "image_path": result["image_path"],
        "processed_image_path": result["processed_image_path"],
        "raw_ocr_text": ocr.get("raw_text"),
        "ocr_confidence": ocr.get("confidence"),
        "ocr_engine": ocr.get("engine"),
        "barcode_payload": barcode.get("payload"),
        "barcode_type": barcode.get("barcode_type"),
        "gtin": extracted.get("gtin"),
        "parsed_expiry": extracted.get("expiry_date"),
        "parsed_mfg_date": parsed.get("mfg_date"),
        "parsed_batch": extracted.get("batch"),
        "sku_name": sku.get("sku_name"),
        "category": sku.get("category"),
        "min_shelf_life_days": sku.get("min_shelf_life_days"),
        "remaining_shelf_life_days": validation.get("remaining_shelf_life_days"),
        "decision": validation.get("decision"),
        "reason": validation.get("reason"),
        "risk_level": validation.get("risk_level"),
        "processing_mode": result.get("processing_mode"),
        "extraction_source": extracted.get("extraction_source"),
        "manual_entry_status": extracted.get("manual_entry_status"),
        "extraction_json": {
            "preprocessing": result.get("preprocessing"),
            "barcode": barcode,
            "ocr": ocr,
            "parsed": parsed,
            "extracted": extracted,
            "sku": sku,
            "validation": validation,
        },
    }
