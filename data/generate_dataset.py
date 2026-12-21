"""Deterministic synthetic Indian GST document benchmark generator.

ZERO REAL PII: All vendor names, GSTINs, PAN-shaped segments, addresses, and
line items are 100% synthetically generated with a fixed seed (--seed 42).

Generates 32 PNG images + `labels.jsonl` covering:
- 12 clean GST tax invoices (CGST+SGST & IGST)
-  4 clean tricky invoices (dense/high-value totals)
-  2 heavy_blur scans
-  2 low_contrast / faded scans
-  2 occluded_total scans (blacked-out total box)
-  2 skewed_scan docs (rotated ~10 degrees)
-  2 blank_page docs
-  2 invalid_gstin invoices (1-char checksum flip)
-  2 math_mismatch invoices (arithmetic inconsistency)
-  2 wrong_doc_type docs (purchase_order / delivery_challan)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.validators import compute_gstin_checksum  # noqa: E402

VENDORS = [
    ("Kaveri Precision Tools Pvt Ltd", "29", "AAECK1234F"),
    ("Sahyadri Cloud Systems LLP", "27", "AABCS5678M"),
    ("Deccan Agro Logistics Pvt Ltd", "36", "AABCD9012K"),
    ("Narmada Solar Components Ltd", "24", "AAACN3456P"),
    ("Vindhya Medical Supplies Pvt Ltd", "07", "AABCV7890R"),
    ("Coromandel Textiles Co.", "33", "AAFCC2345L"),
    ("Hooghly Industrial Packaging", "19", "AABCH6789N"),
    ("Malabar Spice Exports LLP", "32", "AAEFM4321Q"),
]

STATE_NAMES = {
    "29": "Karnataka",
    "27": "Maharashtra",
    "36": "Telangana",
    "24": "Gujarat",
    "07": "Delhi",
    "33": "Tamil Nadu",
    "19": "West Bengal",
    "32": "Kerala",
}

CATALOG = [
    ("CNC Aluminum Bracket Set", 1450.0),
    ("Industrial IoT Sensor Node", 3200.0),
    ("Managed Cloud Compute (Monthly)", 8500.0),
    ("Corrugated Export Carton (Pack 50)", 980.0),
    ("Solar Charge Controller 24V", 4120.0),
    ("Sterile Diagnostic Test Kit", 640.0),
    ("Cotton Twill Fabric Roll (10m)", 2750.0),
    ("Annual Support & Calibration", 5500.0),
]


def _make_valid_gstin(state_code: str, pan_like: str, entity: str = "1") -> str:
    prefix14 = f"{state_code}{pan_like}{entity}Z"
    return prefix14 + compute_gstin_checksum(prefix14)


def _flip_gstin_checksum(gstin: str) -> str:
    last = gstin[-1]
    alt = "0" if last != "0" else "1"
    return gstin[:-1] + alt


def _load_font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    candidates = [
        "/System/Library/Fonts/Helvetica.ttc",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold else "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def _render_invoice_image(
    gt: Dict[str, Any],
    state_code: str,
    header_title: str = "TAX INVOICE",
    mixed_subtitle: str = "",
) -> Image.Image:
    w, h = 1000, 1300
    img = Image.new("RGB", (w, h), "white")
    draw = ImageDraw.Draw(img)

    f_title = _load_font(34, bold=True)
    f_sub = _load_font(20, bold=False)
    f_hdr = _load_font(20, bold=True)
    f_body = _load_font(19, bold=False)
    f_total = _load_font(24, bold=True)

    # Outer border
    draw.rectangle([30, 30, w - 30, h - 30], outline="#222222", width=3)

    # Header bar
    draw.rectangle([30, 30, w - 30, 130], fill="#1b365d")
    draw.text((60, 52), header_title, fill="white", font=f_title)
    if mixed_subtitle:
        draw.text((60, 96), mixed_subtitle, fill="#d8e3f0", font=f_sub)
    draw.text((w - 280, 62), "SYNTHETIC TEST DOC", fill="#a8c0dd", font=f_sub)

    # Vendor & Invoice metadata block
    y = 160
    draw.text((60, y), gt["vendor_name"], fill="#111111", font=f_hdr)
    y += 32
    draw.text((60, y), f"State: {STATE_NAMES.get(state_code, 'India')} ({state_code})", fill="#333333", font=f_body)
    y += 28
    draw.text((60, y), f"GSTIN: {gt['gstin']}", fill="#111111", font=f_hdr)

    # Right column
    draw.text((600, 160), f"Invoice No: {gt['invoice_number']}", fill="#111111", font=f_hdr)
    draw.text((600, 192), f"Date: {gt['invoice_date']}", fill="#333333", font=f_body)
    draw.text((600, 222), f"Currency: {gt['currency']}", fill="#333333", font=f_body)

    draw.line([50, 275, w - 50, 275], fill="#444444", width=2)

    # Line items table header
    y = 305
    draw.rectangle([50, y, w - 50, y + 44], fill="#eef2f7", outline="#99a8bb", width=1)
    draw.text((70, y + 11), "Description", fill="#111111", font=f_hdr)
    draw.text((540, y + 11), "Qty", fill="#111111", font=f_hdr)
    draw.text((650, y + 11), "Unit Price", fill="#111111", font=f_hdr)
    draw.text((810, y + 11), "Amount (INR)", fill="#111111", font=f_hdr)

    y += 44
    for idx, item in enumerate(gt["line_items"]):
        bg = "#ffffff" if idx % 2 == 0 else "#f9fafc"
        draw.rectangle([50, y, w - 50, y + 50], fill=bg, outline="#cfd8e3", width=1)
        draw.text((70, y + 14), item["description"], fill="#222222", font=f_body)
        draw.text((545, y + 14), str(item["qty"]), fill="#222222", font=f_body)
        draw.text((650, y + 14), f"{item['unit_price']:,.2f}", fill="#222222", font=f_body)
        draw.text((810, y + 14), f"{item['amount']:,.2f}", fill="#111111", font=f_body)
        y += 50

    # Summary totals block
    y = max(y + 70, 740)
    draw.rectangle([520, y, w - 50, y + 230], fill="#f8fafc", outline="#1b365d", width=2)
    rows = [
        ("Subtotal", f"INR {gt['subtotal']:,.2f}", f_body, "#222222"),
        ("CGST", f"INR {gt['cgst']:,.2f}", f_body, "#222222"),
        ("SGST", f"INR {gt['sgst']:,.2f}", f_body, "#222222"),
        ("IGST", f"INR {gt['igst']:,.2f}", f_body, "#222222"),
    ]
    ry = y + 20
    for label, val, font, color in rows:
        draw.text((545, ry), label, fill=color, font=font)
        draw.text((755, ry), val, fill=color, font=font)
        ry += 36

    draw.line([540, ry + 4, w - 70, ry + 4], fill="#1b365d", width=2)
    draw.text((545, ry + 18), "TOTAL", fill="#1b365d", font=f_total)
    draw.text((755, ry + 18), f"INR {gt['total_amount']:,.2f}", fill="#1b365d", font=f_total)

    # Footer
    draw.text(
        (60, h - 90),
        "Declaration: Synthetic GST document generated for Patram Innovision Hackathon (zero real PII).",
        fill="#666666",
        font=_load_font(16),
    )
    return img


def _apply_degradation(img: Image.Image, scenario: str) -> Image.Image:
    if scenario == "heavy_blur":
        return img.filter(ImageFilter.GaussianBlur(radius=9.5))

    if scenario == "low_contrast":
        arr = np.array(img, dtype=np.float32)
        # Fade ink severely toward light gray paper
        faded = 225.0 + (arr - 225.0) * 0.14
        return Image.fromarray(np.clip(faded, 0, 255).astype(np.uint8))

    if scenario == "occluded_total":
        out = img.copy()
        draw = ImageDraw.Draw(out)
        # Black stamp / redaction covering TOTAL amount
        draw.rectangle([735, 895, 955, 968], fill="#111111")
        draw.text((755, 920), "REDACTED", fill="#555555", font=_load_font(20, bold=True))
        return out

    if scenario == "skewed_scan":
        arr = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
        h, w = arr.shape[:2]
        mat = cv2.getRotationMatrix2D((w // 2, h // 2), 11.5, 1.0)
        rot = cv2.warpAffine(arr, mat, (w, h), borderValue=(245, 245, 245))
        return Image.fromarray(cv2.cvtColor(rot, cv2.COLOR_BGR2RGB))

    if scenario == "blank_page":
        blank = Image.new("RGB", (1000, 1300), "#fdfdfd")
        return blank

    return img


def _build_invoice_gt(
    rng: np.random.Generator,
    idx: int,
    doc_type: str = "tax_invoice",
    invalid_gstin: bool = False,
    math_mismatch: bool = False,
) -> tuple[Dict[str, Any], str]:
    vendor_name, state_code, pan_like = VENDORS[idx % len(VENDORS)]
    gstin = _make_valid_gstin(state_code, pan_like)
    if invalid_gstin:
        gstin = _flip_gstin_checksum(gstin)

    n_items = int(rng.integers(2, 5))
    chosen = rng.choice(len(CATALOG), size=n_items, replace=False)
    items: List[Dict[str, Any]] = []
    subtotal = 0.0
    for ci in chosen:
        desc, price = CATALOG[int(ci)]
        qty = int(rng.integers(1, 6))
        amt = round(qty * price, 2)
        subtotal += amt
        items.append({"description": desc, "qty": qty, "unit_price": price, "amount": amt})

    subtotal = round(subtotal, 2)
    inter_state = bool(idx % 3 == 0)
    if inter_state:
        cgst, sgst = 0.0, 0.0
        igst = round(subtotal * 0.18, 2)
    else:
        cgst = round(subtotal * 0.09, 2)
        sgst = round(subtotal * 0.09, 2)
        igst = 0.0

    total = round(subtotal + cgst + sgst + igst, 2)
    if math_mismatch:
        # Deliberate ₹500 arithmetic error in document itself
        total = round(total + 500.0, 2)

    month = int(rng.integers(1, 13))
    day = int(rng.integers(1, 28))
    gt = {
        "doc_type": doc_type,
        "vendor_name": vendor_name,
        "gstin": gstin,
        "invoice_number": f"INV-2026-{1000 + idx:04d}",
        "invoice_date": f"2026-{month:02d}-{day:02d}",
        "currency": "INR",
        "subtotal": subtotal,
        "cgst": cgst,
        "sgst": sgst,
        "igst": igst,
        "total_amount": total,
        "line_items": items,
    }
    return gt, state_code


def generate_benchmark(output_dir: str | Path, seed: int = 42) -> Path:
    rng = np.random.default_rng(seed)
    out = Path(output_dir)
    img_dir = out / "images"
    img_dir.mkdir(parents=True, exist_ok=True)
    labels_path = out / "labels.jsonl"

    plan: List[tuple[str, str, bool]] = (
        [("clean", "tax_invoice", False)] * 12
        + [("clean_tricky", "tax_invoice", False)] * 4
        + [("heavy_blur", "tax_invoice", True)] * 2
        + [("low_contrast", "tax_invoice", True)] * 2
        + [("occluded_total", "tax_invoice", True)] * 2
        + [("skewed_scan", "tax_invoice", False)] * 2
        + [("blank_page", "blank", True)] * 2
        + [("invalid_gstin", "tax_invoice", True)] * 2
        + [("math_mismatch", "tax_invoice", True)] * 2
        + [("wrong_doc_type", "purchase_order", True), ("wrong_doc_type", "delivery_challan", True)]
    )

    with labels_path.open("w", encoding="utf-8") as f:
        for idx, (scenario, doc_type, should_abstain_doc) in enumerate(plan, start=1):
            doc_id = f"doc_{idx:03d}_{scenario}"
            gt, state_code = _build_invoice_gt(
                rng,
                idx,
                doc_type=doc_type,
                invalid_gstin=(scenario == "invalid_gstin"),
                math_mismatch=(scenario == "math_mismatch"),
            )
            title = {
                "tax_invoice": "TAX INVOICE",
                "purchase_order": "PURCHASE ORDER",
                "delivery_challan": "DELIVERY CHALLAN",
                "blank": "TAX INVOICE",
            }[doc_type]
            subtitle = "GST Compliant · Original for Recipient" if idx % 2 == 0 else "B2B Tax Document · English/Mixed"
            img = _render_invoice_image(gt, state_code, header_title=title, mixed_subtitle=subtitle)
            img = _apply_degradation(img, scenario)

            img_path = img_dir / f"{doc_id}.png"
            img.save(img_path)

            if scenario == "blank_page":
                gt_out = {k: None for k in gt}
                gt_out["doc_type"] = "blank"
                gt_out["line_items"] = []
            else:
                gt_out = gt

            record = {
                "doc_id": doc_id,
                "image_path": str(img_path.relative_to(ROOT)),
                "scenario": scenario,
                "expected_doc_type": "tax_invoice",
                "should_abstain_doc": should_abstain_doc,
                "is_corrupted_or_invalid": scenario
                in {
                    "heavy_blur",
                    "low_contrast",
                    "occluded_total",
                    "blank_page",
                    "invalid_gstin",
                    "math_mismatch",
                    "wrong_doc_type",
                },
                "ground_truth": gt_out,
            }
            f.write(json.dumps(record) + "\n")

    print(f"Generated {len(plan)} synthetic benchmark documents -> {img_dir}")
    print(f"Labels written -> {labels_path}")
    return labels_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate synthetic Indian GST document benchmark.")
    parser.add_argument("--out", default=str(ROOT / "data"), help="Output directory")
    parser.add_argument("--seed", type=int, default=42, help="Deterministic RNG seed")
    args = parser.parse_args()
    generate_benchmark(args.out, seed=args.seed)


if __name__ == "__main__":
    main()
