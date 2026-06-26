# Varenya by Pustira

AI-powered expiry detection and inwarding validation for food, dairy, beverage, and perishable inventory.

Varenya is a proof-of-concept inwarding control layer for dark stores and mother hubs. It uses OCR, barcode/GS1 parsing, SKU-level shelf-life rules, supervisor review, and image-backed audit trails to prevent unsafe or unverifiable expiry data from becoming inventory truth.

## Demo

Add the product demo GIF here before submission:

```md
![Varenya Demo](assets/demo.gif)
```

<!-- Replace this block with the final demo GIF or hosted GIF URL. -->

## Recommended GitHub Repository

**Repository name**

```text
varenya-ai-expiry-validation
```

Alternative names:

```text
varenya-inwarding-ai
pustira-varenya-expiryguard
varenya-food-safety-ai
```

**GitHub description**

```text
AI-powered expiry detection and inwarding validation system for food safety across dark stores and mother hubs.
```

## Problem

In fast-moving food commerce operations, inwarding teams often validate expiry dates and batch information manually. That creates risk of:

- expired or near-expiry stock entering inventory,
- incorrect manual expiry entry,
- barcode and printed label mismatch,
- inconsistent checks across operators and facilities,
- weak audit evidence for accepted stock.

Varenya addresses this by validating expiry evidence before inventory acceptance.

## What The POC Does

- Upload product, package, or carton label image.
- Preprocess image for OCR and barcode readability.
- Run OCR using PaddleOCR.
- Decode barcodes, QR codes, GS1-style payloads, GS1 Digital Link, and ITF-14 carton identifiers.
- Parse expiry, MFG/PKD date, best-before, batch, and GTIN.
- Apply SKU/category-specific shelf-life rules from a CSV SKU master.
- Compare OCR expiry with barcode expiry when both are available.
- Decide: `ACCEPT`, `REJECT`, `QUARANTINE`, `BLOCK`, or `SUPERVISOR REVIEW`.
- Lock manual expiry entry during normal inwarding.
- Allow controlled supervisor correction with audit trail.
- Store original image, processed image, OCR output, barcode payload, parsed fields, decision, and reason.
- Show dashboards, audit logs, operator activity, and review queues.

## Key Features

### Scan Product

Photo-upload workflow for real OCR/barcode validation. Operators upload product/carton label images and receive an inwarding decision with evidence.

### Validation Engine

Decision logic checks:

- expiry evidence exists,
- product is not expired,
- remaining shelf life meets SKU threshold,
- SKU/GTIN is known when required,
- barcode expiry and OCR expiry match,
- OCR confidence is acceptable,
- ambiguous cases route to supervisor review.

### Barcode Coverage

Current POC supports:

- EAN/UPC-style retail barcodes for SKU identification,
- GS1 Application Identifier payloads,
- GS1 QR style payloads,
- GS1 Digital Link QR URLs,
- GS1-128 style payload parsing,
- ITF-14 carton/case GTIN validation,
- OCR fallback for visible ITF-14 human-readable text.

### Supervisor Review

Exception cases can be reviewed before stock is accepted. Supervisors can manually correct missing expiry, MFG/PKD date, batch, GTIN, SKU, category, and shelf-life threshold. Every correction is locked and written to the audit trail.

### Dashboard

Operational dashboard includes:

- decision distribution,
- risk distribution,
- scan volume over time,
- evidence quality,
- barcode coverage,
- exception sources,
- operator activity by date,
- scan log.

### Audit Trail

Every scan stores:

- scan ID,
- timestamp,
- operator,
- location,
- uploaded image path,
- processed image path,
- OCR text and confidence,
- barcode payload and type,
- parsed GTIN/expiry/MFG/batch,
- SKU and category,
- decision and reason,
- supervisor action/correction,
- full extraction JSON.

## Architecture

```text
Streamlit UI
    |
    v
Scan Pipeline
    |
    +--> Image Preprocessing
    |       - resize
    |       - grayscale
    |       - contrast/sharpening
    |       - denoise
    |
    +--> Barcode Decoder
    |       - pyzbar/OpenCV
    |       - QR / GS1 / Digital Link / ITF-14
    |
    +--> OCR Engine
    |       - PaddleOCR
    |       - confidence filtering
    |
    +--> Parser Layer
    |       - date parser
    |       - batch parser
    |       - GS1 parser
    |       - ITF-14 parser
    |
    +--> Data Fusion
    |       - merge OCR and barcode evidence
    |       - detect mismatch
    |       - choose final expiry source
    |
    +--> SKU Lookup
    |       - data/sku_master.csv
    |       - category shelf-life policy
    |
    +--> Validation Engine
    |       - accept/reject/quarantine/block/review
    |
    +--> Audit Logger
            - SQLite
            - image-backed audit trail
            - dashboard/reporting
```

## Folder Structure

```text
.
|-- app.py
|-- README.md
|-- requirements.txt
|-- implementation.md
|-- assets/
|   `-- pustira-logo.png
|-- data/
|   |-- sku_master.csv
|   |-- test_cases.csv
|   `-- synthetic_labels/
|-- database/
|   `-- varenya.db
|-- modules/
|   |-- audit_logger.py
|   |-- barcode_decoder.py
|   |-- branding.py
|   |-- data_fusion.py
|   |-- date_parser.py
|   |-- gs1_parser.py
|   |-- image_preprocessing.py
|   |-- itf14_parser.py
|   |-- ocr_engine.py
|   |-- pipeline.py
|   |-- sku_lookup.py
|   `-- validation_engine.py
|-- pages/
|   |-- 1_Scan_Product.py
|   |-- 2_Audit_Trail.py
|   |-- 3_Dashboard.py
|   `-- 4_Supervisor_Review.py
|-- outputs/
|   |-- processed_images/
|   |-- reports/
|   `-- uploads/
|-- scripts/
|   `-- generate_synthetic_labels.py
`-- tests/
```

## Installation

### 1. Clone the repository

```powershell
git clone https://github.com/<your-username>/varenya-ai-expiry-validation.git
cd varenya-ai-expiry-validation
```

### 2. Create a virtual environment

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 3. Install Python dependencies

```powershell
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

This project currently uses PaddleOCR and PaddlePaddle GPU packages for local acceleration. On a machine without a compatible GPU/CUDA setup, install the CPU PaddlePaddle package instead and update `requirements.txt` for deployment.

### 4. Install barcode native dependency

`pyzbar` needs the ZBar native runtime.

On Windows, install ZBar and make sure its DLL is available on PATH.

On Linux:

```bash
sudo apt-get update
sudo apt-get install -y libzbar0
```

## Run The App

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Or:

```powershell
.\.venv\Scripts\python.exe app.py
```

Open the local Streamlit URL shown in the terminal, usually:

```text
http://localhost:8501
```

## Demo Workflow

1. Open **Scan Product**.
2. Upload a product/carton label image.
3. Process the scan.
4. Review OCR/barcode evidence and decision.
5. Open **Supervisor Review** for exception cases.
6. Add corrected data if needed and approve/reject.
7. Open **Audit Trail** to inspect the full evidence history.
8. Open **Dashboard** to view analytics and operator activity.

## Generate Synthetic Labels

```powershell
.\.venv\Scripts\python.exe scripts\generate_synthetic_labels.py
```

Generated labels are written to:

```text
data/synthetic_labels/
```

These labels cover common demo cases:

- valid product,
- expired product,
- near-expiry product,
- barcode/OCR mismatch,
- GS1 Digital Link QR.

## Run Tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

## Smoke Test

```powershell
.\.venv\Scripts\python.exe -c "from pathlib import Path; from modules.pipeline import process_scan; r=process_scan(Path('data/synthetic_labels/valid_product.png'), processing_mode='Real OCR/Barcode Mode', save_audit=False); print(r['validation']['decision'], r['extracted']['extraction_source'], r['ocr']['engine'], r['extracted']['final_expiry'])"
```

Expected output:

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
| Date found but no expiry label | SUPERVISOR REVIEW |
| Unknown SKU | SUPERVISOR REVIEW |
| ITF-14 carton with expiry from OCR | ACCEPT if shelf-life rule passes |
| ITF-14 carton without expiry | SUPERVISOR REVIEW |
| Missing expiry/date evidence | BLOCK |

## Deployment Notes

For a hackathon demo, the most reliable option is to run locally with GPU OCR and expose the app temporarily:

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Then use a tunnel such as Cloudflare Tunnel or ngrok.

For free permanent hosting, use Streamlit Community Cloud or Hugging Face Spaces, but expect CPU-only OCR to be slower. For cloud deployment, create a CPU-friendly dependency set using `paddlepaddle` instead of `paddlepaddle-gpu`, and include Linux system dependency `libzbar0` for barcode decoding.

## Production Roadmap

- Mobile/handheld capture for inwarding operators.
- Fixed camera capture at receiving desks or conveyor lanes.
- Auto-stop or quarantine trigger for blocked/supervisor-review cases.
- WMS/API integration.
- Role-based approvals.
- Supplier compliance dashboard.
- Expiry-region detection using object detection.
- Domain-adapted OCR for dot-matrix and low-quality packaging labels.

## Positioning

Varenya starts as a photo-upload AI validation layer. The same OCR and decision engine can scale to handheld scanning and conveyor-camera automation, where blocked or uncertain inventory can pause the receiving flow until supervisor review.

## License

Copyright (c) 2026 Pustira Marketing LLP. All rights reserved.

This repository is proprietary. No use, copying, modification, distribution, hosting, deployment, sublicensing, sale, or commercial use is permitted without prior written permission from Pustira Marketing LLP.
