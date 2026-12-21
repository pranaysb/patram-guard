"""Unit tests for PatramGuard deterministic checks & end-to-end pipeline."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.backends import SimulatedPatramBackend  # noqa: E402
from src.pipeline import PatramGuard  # noqa: E402
from src.quality_gate import analyze_image_quality  # noqa: E402
from src.schemas import Decision, ExtractionResult  # noqa: E402
from src.validators import compute_gstin_checksum, validate_extraction, validate_gstin  # noqa: E402


class TestGSTINValidator(unittest.TestCase):
    def test_valid_gstin_checksum(self) -> None:
        prefix = "29AAECK1234F1Z"
        gstin = prefix + compute_gstin_checksum(prefix)
        ok, errs = validate_gstin(gstin)
        self.assertTrue(ok, errs)

    def test_invalid_gstin_checksum_caught(self) -> None:
        prefix = "29AAECK1234F1Z"
        good = prefix + compute_gstin_checksum(prefix)
        bad = good[:-1] + ("0" if good[-1] != "0" else "1")
        ok, errs = validate_gstin(bad)
        self.assertFalse(ok)
        self.assertTrue(any("checksum_mismatch" in e for e in errs))


class TestDomainRules(unittest.TestCase):
    def test_tax_regime_conflict_caught(self) -> None:
        prefix = "27AABCS5678M1Z"
        gstin = prefix + compute_gstin_checksum(prefix)
        ext = ExtractionResult(
            doc_type="tax_invoice",
            vendor_name="Test Co",
            gstin=gstin,
            invoice_number="INV-100",
            invoice_date="2026-05-10",
            subtotal=1000.0,
            cgst=90.0,
            sgst=90.0,
            igst=180.0,  # Invalid: both CGST/SGST and IGST present
            total_amount=1360.0,
        )
        f_issues, doc_issues = validate_extraction(ext)
        self.assertIn("cgst", f_issues)
        self.assertTrue(any("tax_regime_conflict" in x for x in doc_issues))

    def test_total_mismatch_caught(self) -> None:
        prefix = "27AABCS5678M1Z"
        gstin = prefix + compute_gstin_checksum(prefix)
        ext = ExtractionResult(
            doc_type="tax_invoice",
            vendor_name="Test Co",
            gstin=gstin,
            invoice_number="INV-101",
            invoice_date="2026-05-10",
            subtotal=1000.0,
            cgst=90.0,
            sgst=90.0,
            igst=0.0,
            total_amount=1500.0,  # Wrong total
        )
        f_issues, _ = validate_extraction(ext)
        self.assertIn("total_amount", f_issues)


class TestEndToEndPipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        labels_path = ROOT / "data" / "labels.jsonl"
        cls.records = [
            json.loads(line)
            for line in labels_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        cls.by_id = {r["doc_id"]: r for r in cls.records}
        cls.backend = SimulatedPatramBackend(cls.by_id)
        cls.guard = PatramGuard(cls.backend)

    def test_quality_gate_rejects_blank_and_blur(self) -> None:
        blank = next(r for r in self.records if r["scenario"] == "blank_page")
        blur = next(r for r in self.records if r["scenario"] == "heavy_blur")
        clean = next(r for r in self.records if r["scenario"] == "clean")

        self.assertFalse(analyze_image_quality(ROOT / blank["image_path"]).passed)
        self.assertFalse(analyze_image_quality(ROOT / blur["image_path"]).passed)
        self.assertTrue(analyze_image_quality(ROOT / clean["image_path"]).passed)

    def test_clean_doc_auto_accepted(self) -> None:
        clean = next(r for r in self.records if r["scenario"] == "clean")
        report = self.guard.run(ROOT / clean["image_path"], doc_id=clean["doc_id"])
        self.assertEqual(report.doc_decision, Decision.AUTO_ACCEPT)

    def test_invalid_gstin_never_auto_accepted(self) -> None:
        bad = next(r for r in self.records if r["scenario"] == "invalid_gstin")
        report = self.guard.run(ROOT / bad["image_path"], doc_id=bad["doc_id"])
        self.assertNotEqual(report.doc_decision, Decision.AUTO_ACCEPT)
        self.assertEqual(report.field_verdicts["gstin"].decision, Decision.ABSTAIN_REVIEW)

    def test_wrong_doc_type_rejected(self) -> None:
        wrong = next(r for r in self.records if r["scenario"] == "wrong_doc_type")
        report = self.guard.run(ROOT / wrong["image_path"], doc_id=wrong["doc_id"])
        self.assertEqual(report.doc_decision, Decision.REJECT_RESCAN)


if __name__ == "__main__":
    unittest.main()
