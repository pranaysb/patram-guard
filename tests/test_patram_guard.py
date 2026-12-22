"""Unit tests for PatramGuard deterministic checks, deskew, and real-trace regressions."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.backends import ReplayBackend, SimulatedPatramBackend  # noqa: E402
from src.pipeline import PatramGuard  # noqa: E402
from src.preprocess import deskew_image  # noqa: E402
from src.quality_gate import analyze_image_quality  # noqa: E402
from src.schemas import CRITICAL_FIELDS, Decision, ExtractionResult  # noqa: E402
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
            igst=180.0,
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
            total_amount=1500.0,
        )
        f_issues, _ = validate_extraction(ext)
        self.assertIn("total_amount", f_issues)


class TestDeskewPreprocessing(unittest.TestCase):
    def test_deskew_levels_rotated_scan(self) -> None:
        skewed = ROOT / "data" / "images" / "doc_024_skewed_scan.png"
        before = analyze_image_quality(skewed)
        self.assertGreater(abs(before.skew_angle_deg), 8.0)
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp) / "deskewed.png"
            _, applied = deskew_image(skewed, dst)
            after = analyze_image_quality(dst)
            self.assertGreater(abs(applied), 8.0)
            self.assertLess(abs(after.skew_angle_deg), 1.0)
            self.assertEqual(after.quality_score, 1.0)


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


class TestRealPatramTracesRegression(unittest.TestCase):
    def test_zero_silent_errors_on_real_patram_traces(self) -> None:
        traces = ROOT / "results" / "patram_traces.jsonl"
        if not traces.exists():
            self.skipTest("patram_traces.jsonl not present")
        labels = [
            json.loads(line)
            for line in (ROOT / "data" / "labels.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        backend = ReplayBackend(traces)
        guard = PatramGuard(backend, enable_skew_veto=True, skew_veto_deg=8.0)

        # Specific real Patram 1.5 regression 1: 14-char collapsed GSTIN caught
        r5 = guard.run(ROOT / "data" / "images" / "doc_005_clean.png", doc_id="doc_005_clean")
        self.assertEqual(r5.field_verdicts["gstin"].decision, Decision.ABSTAIN_REVIEW)
        self.assertIn("gstin_invalid_length(14)", r5.field_verdicts["gstin"].reasons)

        # Specific real Patram 1.5 regression 2: skewed 'Kaveri' -> 'Veri' caught by skew veto
        r24 = guard.run(ROOT / "data" / "images" / "doc_024_skewed_scan.png", doc_id="doc_024_skewed_scan")
        self.assertEqual(r24.field_verdicts["vendor_name"].decision, Decision.ABSTAIN_REVIEW)

        # Global regression: 0 field-level silent errors across all 320 fields
        from scripts.eval import field_matches

        silent = 0
        for rec in labels:
            rep = guard.run(ROOT / rec["image_path"], doc_id=rec["doc_id"])
            for f in CRITICAL_FIELDS:
                v = rep.field_verdicts[f]
                if v.decision == Decision.AUTO_ACCEPT and not field_matches(f, v.value, rec["ground_truth"].get(f)):
                    silent += 1
        self.assertEqual(silent, 0)


if __name__ == "__main__":
    unittest.main()
