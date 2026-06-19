# Varenya by Pustira Implementation Plan

This plan starts from the current POC baseline:

- Workflow, validation engine, GS1 parsing, date parsing, SKU rules, audit trail, dashboard, and real OCR/barcode processing are already testable.
- Remaining work is to make the app a demo-ready AI POC with real OCR/barcode capability, clear UI, fail-safe flows, and pitch polish.

## Target Outcome

The final POC should convincingly show:

1. Upload product image.
2. Real OCR reads expiry, MFG, and batch where possible.
3. Barcode, QR, or GS1-style payload is decoded where present.
4. SKU shelf-life rules are applied.
5. Manual expiry entry is locked.
6. Unsafe or uncertain cases are blocked, quarantined, or routed to review.
7. Every scan is saved with image evidence.
8. Dashboard shows business impact.

The final demo should feel like an AI-assisted inwarding safety system with fail-safe validation, not just a rules engine.

## Phase 0: Baseline Confirmation

Goal: Confirm the current POC is stable before adding real OCR/barcode features.

Commands:

```bash
cd ~/Desktop/Warehouse
source .venv/Scripts/activate
python -m unittest discover tests
python app.py
```

Expected baseline demo cases:

| Validation Case | Image | Expected |
|---|---|---|
| Valid product | `valid_product.png` | `ACCEPT` |
| Expired product | `expired_product.png` | `REJECT` |
| Near-expiry dairy | `near_expiry.png` | `QUARANTINE` |
| Barcode OCR mismatch | `mismatch.png` | `BLOCK` |

Exit criteria:

- Unit tests pass.
- App opens on localhost.
- Demo images exist.
- Four demo cases work.
- Audit trail stores scans.
- Dashboard updates.

## Phase 1: Real Scan Mode

Goal: Make the app transparent and credible.

Use actual image processing only.

Result screen must clearly show one of:

- Extraction Source: Real OCR
- Extraction Source: Barcode / GS1
- Extraction Source: OCR and Barcode Match

Exit criteria:

- No manual/demo override path is exposed.
- UI clearly labels selected mode.
- Result page shows extraction source.

## Phase 2: Install and Configure Real OCR Dependencies

Goal: Enable actual expiry text reading from uploaded images.

Primary dependency:

```bash
pip install paddleocr paddlepaddle opencv-python
```

Fallback option:

```bash
pip install easyocr opencv-python
```

Expected OCR output:

```json
{
  "raw_text": "MFG 12/05/2026 BEST BEFORE 6 MONTHS LOT B2431",
  "confidence": 0.91,
  "text_blocks": [
    {"text": "MFG 12/05/2026", "confidence": 0.94},
    {"text": "BEST BEFORE 6 MONTHS", "confidence": 0.88}
  ]
}
```

Exit criteria:

- OCR module imports.
- Clear synthetic label extracts text.
- OCR confidence is returned.
- Raw OCR is shown in the UI.
- OCR failure does not crash the app.

## Phase 3: Improve Image Preprocessing

Goal: Improve OCR performance before extraction.

Recommended steps:

1. Load image.
2. Resize if too large.
3. Convert to grayscale.
4. Improve contrast.
5. Denoise.
6. Sharpen.
7. Save processed image.

UI should show original and processed image.

Exit criteria:

- Processed image is saved.
- Processed image path is stored in audit trail.
- OCR runs on processed image.
- Original image is retained.
- Clear images are not over-processed.

## Phase 4: Real Barcode / QR / GS1 Decoding

Goal: Decode actual barcode or QR from uploaded images.

Dependencies:

```bash
pip install pyzbar pillow
```

If `pyzbar` is difficult on Windows, use OpenCV QR detection first.

Minimum real test payload:

```text
(01)09501101530003(17)260930(10)BATCHA123
```

Expected parsed result:

```json
{
  "gtin": "09501101530003",
  "expiry_date": "2026-09-30",
  "batch": "BATCHA123"
}
```

Exit criteria:

- QR image is decoded.
- GS1 payload is parsed.
- GTIN, expiry, batch, and barcode payload appear from real extraction.
- No-barcode images continue to OCR.

## Phase 5: Connect Real OCR Output to Date Parser

Goal: Use actual OCR text as input to the current date parser.

Pipeline:

```text
OCR raw text -> date parser -> structured expiry / MFG / batch
```

Parser should handle:

- `EXP: 30/09/2026`
- `EXP DATE: 30 SEP 2026`
- `USE BY: 30-09-26`
- `MFG: 12/05/2026`
- `BEST BEFORE 6 MONTHS FROM MFG`
- `LOT: B2431`
- `BATCH NO: B2431`
- `PKD: 12 MAY 2026`

Exit criteria:

- Direct expiry parsed.
- MFG plus best-before parsed.
- Batch parsed.
- Ambiguous dates route to review.
- Missing expiry is blocked.

## Phase 6: Data Fusion Layer

Goal: Combine barcode and OCR evidence intelligently.

Fusion rules:

| Case | Behavior |
|---|---|
| OCR expiry only | Use OCR expiry and validate against SKU rules |
| Barcode expiry only | Use barcode expiry and validate against SKU rules |
| OCR and barcode match | Mark high-confidence evidence and validate |
| OCR and barcode mismatch | Block |
| Low OCR confidence | Supervisor review |
| Missing expiry | Block |

Unified output:

```json
{
  "gtin": "09501101530003",
  "sku_name": "Chocolate Milkshake",
  "ocr_expiry": "2026-09-30",
  "barcode_expiry": "2026-09-30",
  "final_expiry": "2026-09-30",
  "batch": "BATCHA123",
  "confidence": 0.94,
  "source": "OCR_AND_BARCODE_MATCH"
}
```

Exit criteria:

- Result page shows OCR expiry, barcode expiry, final expiry used, extraction source, and mismatch status.

## Phase 7: Manual Entry Prevention UI

Goal: Directly show prevention of incorrect manual data entry.

Add an Inventory Entry Preview section:

- GTIN: auto-filled.
- SKU Name: auto-filled.
- Batch: auto-filled.
- Expiry Date: auto-filled and locked.
- Decision: auto-filled.
- Manual Entry: Disabled.

For uncertain cases:

- Expiry Date: Not confirmed.
- Manual Entry: Disabled.
- Supervisor Review Required.

Exit criteria:

- Expiry field appears locked.
- Manual edit is unavailable.
- Supervisor review path exists.
- Audit logs manual entry status.

## Phase 8: Supervisor Review / Exception Queue

Goal: Show fail-safe handling of uncertain cases.

Queue reasons:

- `LOW_OCR_CONFIDENCE`
- `EXPIRY_MISSING`
- `UNKNOWN_SKU`
- `BARCODE_OCR_MISMATCH`
- `NEAR_EXPIRY`
- `INVALID_DATE_FORMAT`
- `BATCH_MISSING`

Review statuses:

- Pending
- Approved
- Rejected
- Escalated

Exit criteria:

- Quarantine, blocked, and low-confidence cases appear in the queue.
- Audit trail links to exception.
- Dashboard exception count updates.

## Phase 9: Add Fifth Validation Case: Low Confidence / Unclear Image

Goal: Show that uncertain AI output is not auto-accepted.

Add:

```text
data/synthetic_labels/low_confidence.png
```

Expected decision:

```text
SUPERVISOR REVIEW
```

or:

```text
BLOCK
```

Exit criteria:

- Image exists.
- App processes it.
- Confidence is shown.
- Decision is not `ACCEPT`.
- Exception queue updates.

## Phase 10: Dashboard Upgrade for Business Story

Goal: Make dashboard pitch-friendly.

Add cards:

- Total Scans.
- Accepted.
- Rejected.
- Quarantined.
- Blocked.
- Manual Entries Prevented.
- Audit Coverage.
- Average OCR Confidence.
- Pending Review.

Pitch line:

> The system gives operations and food-safety teams real-time visibility into expiry risk at inwarding.

## Phase 11: Audit Trail Hardening

Goal: Make audit trail compliance-ready.

Fields to verify:

- Scan ID.
- Timestamp.
- Operator ID.
- Location.
- Original image.
- Processed image.
- Raw OCR text.
- Barcode payload.
- Parsed GTIN.
- Parsed expiry.
- Parsed batch.
- SKU name.
- Category.
- Shelf-life threshold.
- Remaining shelf life.
- OCR confidence.
- Decision.
- Decision reason.
- Manual entry status.
- Review status.

Exit criteria:

- Every scan has image evidence.
- Every decision has a reason.
- Raw OCR and parsed data are saved.
- Manual lock status is saved.
- Dashboard reads audit DB.

## Phase 12: End-to-End Real Mode Testing

Goal: Test the full real image pipeline from upload to dashboard.

Test matrix:

| Test | Input | Expected |
|---|---|---|
| Real OCR valid label | Clean synthetic label | Expiry extracted |
| Real QR GS1 | QR with GS1 payload | GTIN, expiry, batch extracted |
| OCR only | No barcode image | Uses OCR expiry |
| Barcode only | QR/barcode with expiry | Uses barcode expiry |
| OCR/barcode match | Both same expiry | Proceed |
| OCR/barcode mismatch | Different expiry | Block |
| Missing expiry | Label without expiry | Block |
| Low confidence | Blurry label | Supervisor Review |
| Unknown SKU | GTIN not in SKU master | Supervisor Review |
| Expired product | Past expiry | Reject |
| Near-expiry | Below threshold | Quarantine |

Exit criteria:

- Existing tests pass.
- New OCR/data-fusion tests pass.
- Five demo cases pass.
- Real mode works on at least three images.

## Phase 13: Testing Upgrade

Goal: Increase confidence before submission.

Add tests:

- `test_real_mode_pipeline.py`
- `test_data_fusion.py`
- `test_manual_entry_lock.py`
- `test_exception_queue.py`

Target:

```text
Ran 25+ tests ... OK
```

## Phase 14: README and Demo Documentation

Goal: Make the project understandable to judges, teammates, and reviewers.

README sections:

- Project Overview.
- Problem Statement.
- Solution.
- Tech Stack.
- How to Run.
- How to Run Tests.
- Validation Cases.
- Architecture.
- Workflow.
- Current Limitations.
- Pilot Upgrade Path.

Exit criteria:

- A reviewer can run the app using the README alone.

## Phase 15: Final Demo Script

Goal: Prepare a clean 60-90 second demo.

Demo sequence:

1. Valid product -> `ACCEPT`.
2. Expired product -> `REJECT`.
3. Near-expiry dairy -> `QUARANTINE`.
4. Barcode/OCR mismatch -> `BLOCK`.
5. Low confidence -> `SUPERVISOR REVIEW`.
6. Dashboard and audit trail close.

Closing line:

> Every scan is logged with image evidence, decision reason, and operational metrics.

## Phase 16: Pitch Integration

Goal: Connect POC to business story.

Key pitch wording:

> The POC demonstrates a complete inwarding validation loop using real OCR/barcode extraction from uploaded images. The system is designed to avoid unsafe auto-acceptance: uncertain cases are blocked, quarantined, or routed to supervisor review.

## Recommended Timeline From Current State

| Day | Focus | Output |
|---|---|---|
| Day 1 | Real scan setup + OCR install | Real scan flow visible |
| Day 2 | Real OCR pipeline + preprocessing | OCR text from uploaded image |
| Day 3 | QR/barcode decoding + data fusion | Real GS1 QR decoded and compared |
| Day 4 | Manual-entry lock + exception queue | Strong challenge alignment |
| Day 5 | Dashboard polish + README + demo script | Final demo-ready POC |

## Final Remaining Work Checklist

Critical:

- Keep scan flow real OCR/barcode only.
- Install/configure OCR dependency.
- Run real OCR on uploaded image.
- Show raw OCR text and confidence.
- Decode real QR/GS1 payload from image.
- Connect OCR output to date parser.
- Compare OCR expiry vs barcode expiry.
- Show manual expiry field as locked.
- Add supervisor review / exception queue.
- Add low-confidence validation case.
- Ensure audit trail saves original and processed image.
- Update dashboard with business metrics.
- Update README.
- Record/demo five cases.

Important:

- Add more test coverage.
- Add extraction source labels.
- Add processed-image preview.
- Add scan detail page.
- Add pitch screenshots.
- Add limitations and pilot roadmap.

Optional:

- Add mobile-responsive UI.
- Add camera capture.
- Add YOLO expiry-region detector.
- Add Supabase/PostgreSQL.
- Add WMS API mock.
- Add IoT temperature simulation.

## Definition of Done

The final demo POC is complete when it can show:

1. Upload image.
2. OCR/barcode extraction runs.
3. Expiry, batch, and GTIN are extracted.
4. SKU shelf-life rule is applied.
5. System decides `ACCEPT`, `REJECT`, `QUARANTINE`, `BLOCK`, or `SUPERVISOR REVIEW`.
6. Manual expiry entry is locked.
7. Original and processed image are saved.
8. Audit trail stores the scan.
9. Dashboard updates.
10. Five demo cases work reliably.

Final positioning:

> This is not just OCR. This is a fail-safe expiry validation layer for inwarding operations.
