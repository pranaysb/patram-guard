"""Stage 3: Deterministic Domain & Cross-Field Invariant Validators.

Pure Python verification rules for Indian GST invoices and business paperwork:
1. GSTIN format + official mod-36 check-digit validation
2. Arithmetic invariants (line items -> subtotal -> taxes -> total)
3. Indian tax-regime invariants (CGST == SGST and mutually exclusive with IGST)
4. Date format & sanity checks
5. Document-type compatibility checks
6. Grounding check: extracted values appear in Patram's full-page OCR Markdown
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from .schemas import ExtractionResult

GSTIN_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
GSTIN_REGEX = re.compile(r"^[0-3][0-9][A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
VALID_STATE_CODES = {f"{i:02d}" for i in range(1, 39)} | {"97", "99"}
DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d %b %Y", "%d %B %Y")


def compute_gstin_checksum(gstin_prefix_14: str) -> str:
    """Compute official Indian GSTIN mod-36 check character for the first 14 chars."""
    prefix = gstin_prefix_14.upper()
    if len(prefix) != 14:
        raise ValueError("Expected 14-character GSTIN prefix")
    factor = 1
    total = 0
    mod = len(GSTIN_CHARS)  # 36
    for ch in prefix:
        code_point = GSTIN_CHARS.index(ch)
        digit = factor * code_point
        factor = 2 if factor == 1 else 1
        digit = (digit // mod) + (digit % mod)
        total += digit
    check_code = (mod - (total % mod)) % mod
    return GSTIN_CHARS[check_code]


def validate_gstin(gstin: Optional[str]) -> Tuple[bool, List[str]]:
    """Validate GSTIN regex, state code, and mod-36 check digit."""
    if not gstin or not str(gstin).strip():
        return False, ["gstin_missing"]
    cleaned = re.sub(r"\s+", "", str(gstin)).upper()
    if len(cleaned) != 15:
        return False, [f"gstin_invalid_length({len(cleaned)})"]
    if not GSTIN_REGEX.match(cleaned):
        return False, ["gstin_invalid_format"]
    if cleaned[:2] not in VALID_STATE_CODES:
        return False, [f"gstin_invalid_state_code({cleaned[:2]})"]
    expected = compute_gstin_checksum(cleaned[:14])
    if cleaned[14] != expected:
        return False, [f"gstin_checksum_mismatch(got={cleaned[14]},expected={expected})"]
    return True, []


def parse_date_safe(value: Optional[str]) -> Optional[datetime]:
    if not value or not str(value).strip():
        return None
    s = str(value).strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None


def _as_float(val: Any) -> Optional[float]:
    if val is None or val == "":
        return None
    if isinstance(val, (int, float)):
        return float(val)
    cleaned = re.sub(r"[₹,\sINR]", "", str(val), flags=re.IGNORECASE)
    try:
        return float(cleaned)
    except ValueError:
        return None


def _normalize_text(val: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", str(val).lower())


def check_grounding(field_name: str, value: Any, markdown: str) -> float:
    """Return [0, 1] grounding score checking if value appears in OCR Markdown."""
    if value is None or str(value).strip() == "":
        return 0.0
    if not markdown or not markdown.strip():
        return 0.5  # Unknown grounding if no markdown provided

    md_norm = _normalize_text(markdown)
    if isinstance(value, (int, float)) or field_name in {
        "subtotal",
        "cgst",
        "sgst",
        "igst",
        "total_amount",
    }:
        num = _as_float(value)
        if num is None:
            return 0.0
        # Zero taxes are often implicit / blank in invoices
        if abs(num) < 1e-6:
            return 0.85
        candidates = [
            f"{num:.2f}",
            f"{num:.0f}" if abs(num - round(num)) < 1e-6 else f"{num:.2f}",
            f"{num:,.2f}",
        ]
        for c in candidates:
            if _normalize_text(c) in md_norm:
                return 1.0
        return 0.0

    val_norm = _normalize_text(value)
    if not val_norm:
        return 0.0
    if val_norm in md_norm:
        return 1.0
    # Partial token overlap for vendor names / dates
    tokens = [t for t in re.split(r"[\s,./\-]+", str(value).lower()) if len(t) >= 2]
    if not tokens:
        return 0.0
    hits = sum(1 for t in tokens if _normalize_text(t) in md_norm)
    return hits / len(tokens)


def validate_extraction(
    ext: ExtractionResult,
    expected_doc_type: str = "tax_invoice",
    tolerance: float = 1.0,
) -> Tuple[Dict[str, List[str]], List[str]]:
    """Run all deterministic domain & cross-field invariants.

    Returns:
        field_issues: mapping from field_name -> list of rule failure reasons
        doc_issues: list of document-level rule failure reasons
    """
    field_issues: Dict[str, List[str]] = {}
    doc_issues: List[str] = []

    def add_issue(field_name: str, reason: str) -> None:
        field_issues.setdefault(field_name, []).append(reason)
        if reason not in doc_issues:
            doc_issues.append(reason)

    # 1. Document type check
    doc_type = (ext.doc_type or "").strip().lower()
    if not doc_type:
        add_issue("doc_type", "doc_type_missing")
    elif doc_type != expected_doc_type:
        add_issue("doc_type", f"doc_type_mismatch(got={doc_type},expected={expected_doc_type})")

    # 2. Vendor name & invoice number presence
    if not ext.vendor_name or len(str(ext.vendor_name).strip()) < 2:
        add_issue("vendor_name", "vendor_name_missing")
    if not ext.invoice_number or len(str(ext.invoice_number).strip()) < 3:
        add_issue("invoice_number", "invoice_number_missing")

    # 3. GSTIN format + mod-36 checksum
    gstin_ok, gstin_errs = validate_gstin(ext.gstin)
    if not gstin_ok:
        for err in gstin_errs:
            add_issue("gstin", err)

    # 4. Date validity
    parsed_dt = parse_date_safe(ext.invoice_date)
    if parsed_dt is None:
        add_issue("invoice_date", "invoice_date_invalid_or_missing")
    elif parsed_dt.year < 2017 or parsed_dt.year > 2028:
        add_issue("invoice_date", f"invoice_date_out_of_range({parsed_dt.year})")

    # 5. Arithmetic & Indian GST tax invariants
    subtotal = _as_float(ext.subtotal)
    cgst = _as_float(ext.cgst)
    sgst = _as_float(ext.sgst)
    igst = _as_float(ext.igst)
    total = _as_float(ext.total_amount)

    if subtotal is None:
        add_issue("subtotal", "subtotal_missing")
    if total is None:
        add_issue("total_amount", "total_amount_missing")
    if cgst is None:
        add_issue("cgst", "cgst_missing")
    if sgst is None:
        add_issue("sgst", "sgst_missing")
    if igst is None:
        add_issue("igst", "igst_missing")

    # Line items sum check
    if ext.line_items and subtotal is not None:
        item_sum = 0.0
        bad_item = False
        for item in ext.line_items:
            amt = _as_float(item.get("amount"))
            qty = _as_float(item.get("qty"))
            price = _as_float(item.get("unit_price"))
            if amt is None:
                bad_item = True
                continue
            item_sum += amt
            if qty is not None and price is not None and abs(qty * price - amt) > tolerance:
                add_issue(
                    "subtotal",
                    f"line_item_math_mismatch({qty}*{price}!={amt})",
                )
        if not bad_item and abs(item_sum - subtotal) > tolerance:
            add_issue(
                "subtotal",
                f"line_items_sum_mismatch(sum={item_sum:.2f},subtotal={subtotal:.2f})",
            )

    # Tax mutual exclusivity & equality check (CGST == SGST, XOR with IGST)
    if cgst is not None and sgst is not None and igst is not None:
        has_intra = (cgst > 0.01) or (sgst > 0.01)
        has_inter = igst > 0.01
        if has_intra and has_inter:
            msg = f"tax_regime_conflict(cgst={cgst},sgst={sgst},igst={igst})"
            add_issue("cgst", msg)
            add_issue("sgst", msg)
            add_issue("igst", msg)
        if has_intra and abs(cgst - sgst) > tolerance:
            msg = f"cgst_sgst_asymmetry(cgst={cgst:.2f},sgst={sgst:.2f})"
            add_issue("cgst", msg)
            add_issue("sgst", msg)

    # Subtotal + taxes == total check
    if None not in (subtotal, cgst, sgst, igst, total):
        expected_total = subtotal + cgst + sgst + igst
        if abs(expected_total - total) > tolerance:
            msg = f"total_math_mismatch(expected={expected_total:.2f},got={total:.2f})"
            add_issue("total_amount", msg)
            add_issue("subtotal", msg)

    return field_issues, doc_issues
