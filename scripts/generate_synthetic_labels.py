from __future__ import annotations

import csv
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


ROOT_DIR = Path(__file__).resolve().parents[1]
TEST_CASES_PATH = ROOT_DIR / "data" / "test_cases.csv"
OUTPUT_DIR = ROOT_DIR / "data" / "synthetic_labels"
LOGO_PATH = ROOT_DIR / "assets" / "pustira-logo.png"


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    for case in load_cases():
        create_label(case)
    print(f"Generated labels in {OUTPUT_DIR}")


def load_cases() -> list[dict[str, str]]:
    with TEST_CASES_PATH.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def create_label(case: dict[str, str]) -> None:
    image = Image.new("RGB", (1000, 640), "#f7f7f2")
    draw = ImageDraw.Draw(image)
    font_large = _font(44)
    font_medium = _font(30)
    font_small = _font(22)

    decision_color = {
        "ACCEPT": "#188038",
        "REJECT": "#b3261e",
        "QUARANTINE": "#b06000",
        "BLOCK": "#8c1d18",
    }.get(case["expected_decision"], "#5f6368")

    draw.rectangle((0, 0, 1000, 96), fill="#102414")
    _paste_logo(image, (26, 13, 92, 83))
    draw.text((118, 16), "Varenya", fill="white", font=font_large)
    draw.text((120, 61), "by Pustira", fill="#f6b700", font=font_small)
    draw.rounded_rectangle((760, 22, 950, 74), radius=8, fill=decision_color)
    draw.text((780, 34), case["expected_decision"], fill="white", font=font_small)

    draw.text((40, 130), case["case_name"], fill="#111111", font=font_large)
    draw.text((40, 202), f"GTIN: {case['gtin']}", fill="#222222", font=font_medium)
    draw.text((40, 260), case["ocr_text"], fill="#222222", font=font_medium)

    draw.text((40, 350), "Synthetic GS1-compatible payload:", fill="#444444", font=font_small)
    draw.text((40, 386), case["barcode_payload"], fill="#111111", font=font_small)

    qr_box = (700, 180, 940, 420)
    if not _draw_qr_if_available(image, case["barcode_payload"], qr_box):
        _draw_faux_code(draw, qr_box)
        draw.text((712, 438), "Barcode payload evidence", fill="#444444", font=font_small)

    draw.text((40, 560), "Photo-upload POC sample", fill="#555555", font=font_small)
    output_path = OUTPUT_DIR / f"{case['case_id']}.png"
    image.save(output_path)


def _draw_qr_if_available(image: Image.Image, payload: str, box: tuple[int, int, int, int]) -> bool:
    try:
        import qrcode
    except Exception:
        return False

    qr = qrcode.QRCode(border=1, box_size=8)
    qr.add_data(payload)
    qr.make(fit=True)
    qr_image = qr.make_image(fill_color="black", back_color="white").convert("RGB")
    width = box[2] - box[0]
    height = box[3] - box[1]
    qr_image.thumbnail((width, height))
    x = box[0] + (width - qr_image.width) // 2
    y = box[1] + (height - qr_image.height) // 2
    image.paste(qr_image, (x, y))
    return True


def _draw_faux_code(draw: ImageDraw.ImageDraw, box: tuple[int, int, int, int]) -> None:
    x1, y1, x2, y2 = box
    draw.rectangle(box, fill="white", outline="#111111", width=2)
    cell = 20
    for row in range((y2 - y1) // cell):
        for col in range((x2 - x1) // cell):
            if (row * 7 + col * 11 + row * col) % 5 in {0, 2}:
                x = x1 + col * cell
                y = y1 + row * cell
                draw.rectangle((x, y, x + cell - 2, y + cell - 2), fill="#111111")


def _paste_logo(image: Image.Image, box: tuple[int, int, int, int]) -> None:
    if not LOGO_PATH.exists():
        return
    logo = Image.open(LOGO_PATH).convert("RGBA")
    width = box[2] - box[0]
    height = box[3] - box[1]
    logo.thumbnail((width, height))
    x = box[0] + (width - logo.width) // 2
    y = box[1] + (height - logo.height) // 2
    image.paste(logo, (x, y), logo)


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for name in ["arial.ttf", "DejaVuSans.ttf"]:
        try:
            return ImageFont.truetype(name, size=size)
        except OSError:
            continue
    return ImageFont.load_default()


if __name__ == "__main__":
    main()
