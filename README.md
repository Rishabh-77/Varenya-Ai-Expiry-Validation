# Varenya by Pustira

AI-powered expiry detection and inwarding validation POC by Pustira Marketing LLP for dark stores and mother hubs.

The app accepts a product/package photo, extracts expiry evidence from OCR and barcode/GS1-style payloads, validates it against SKU-level shelf-life rules, and stores an image-backed audit trail.

## Current POC Scope

- Streamlit photo-upload app.
- Real OCR via PaddleOCR.
- Real QR/GS1 decoding via pyzbar/OpenCV.
- Synthetic GS1-compatible payload parsing.
- ITF-14 carton/case GTIN validation with OCR-based expiry evidence.
- Date, manufacturing date, best-before, and batch parsing.
- SKU master lookup from CSV.
- Accept, Reject, Quarantine, Block, and Supervisor Review decisions.
- SQLite audit trail and dashboard.

## Install

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

The current local environment has the real OCR/barcode stack installed in `.venv`. PaddleOCR model files are cached under `.paddlex_cache`, which is ignored by git because the model files are large.

On Windows, pyzbar may also require the ZBar native runtime to decode real barcodes.

## Run

```powershell
streamlit run app.py
```

or:

```powershell
python app.py
```

## Generate Synthetic Labels

```powershell
python scripts/generate_synthetic_labels.py
```

The generator writes validation label PNGs under `data/synthetic_labels` with embedded QR payloads.

## Run Tests

```powershell
python -m unittest discover tests
```

## Real Mode Smoke Check

```powershell
python -c "from pathlib import Path; from modules.pipeline import process_scan; r=process_scan(Path('data/synthetic_labels/valid_product.png'), processing_mode='Real OCR/Barcode Mode', save_audit=False); print(r['validation']['decision'], r['extracted']['extraction_source'], r['ocr']['engine'], r['extracted']['final_expiry'])"
```

Expected:

```text
ACCEPT OCR_AND_BARCODE_MATCH paddleocr 2026-09-30
```

## Validation Cases

| Case | Expected Decision |
|---|---|
| Valid product | ACCEPT |
| Expired product | REJECT |
| Near-expiry product | QUARANTINE |
| Barcode/OCR mismatch | BLOCK |
| GS1 Digital Link QR | ACCEPT |
| ITF-14 carton case | ACCEPT when OCR expiry is found; supervisor review when expiry is missing |
