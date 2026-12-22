"""Unit tests for PatramGuard v3 closed-loop auto-repair & 4-layout hard benchmark."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.quality_gate import analyze_image_quality  # noqa: E402
from src.repair import repair_document_image, save_header_roi_crop  # noqa: E402


class TestV3RepairAndBenchmark(unittest.TestCase):
    def test_v3_benchmark_counts_and_layouts(self) -> None:
        labels_path = ROOT / "data_v3" / "labels.jsonl"
        self.assertTrue(labels_path.exists(), "Run data/generate_v3_hard_benchmark.py first")
        recs = [json.loads(l) for l in labels_path.read_text(encoding="utf-8").splitlines() if l.strip()]
        self.assertEqual(len(recs), 48)
        layouts = {r["layout"] for r in recs}
        self.assertEqual(layouts, {"corporate_boxed", "minimal_saas", "tally_dense", "thermal_receipt"})

    def test_clahe_repairs_faded_and_shadow_docs(self) -> None:
        faded = ROOT / "data_v3" / "images" / "v3_021_corporate_boxed_faded_thermal.png"
        q_before = analyze_image_quality(faded)
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp) / "repaired.png"
            res = repair_document_image(faded, dst, force_contrast=True)
            q_after = analyze_image_quality(dst)
            self.assertIn("clahe_shadow_norm", res.actions_applied)
            self.assertGreater(q_after.contrast_std, q_before.contrast_std)

    def test_deskew_repairs_all_four_layouts(self) -> None:
        skewed_imgs = sorted((ROOT / "data_v3" / "images").glob("*_skewed_11deg.png"))
        self.assertEqual(len(skewed_imgs), 4)
        with tempfile.TemporaryDirectory() as tmp:
            for src in skewed_imgs:
                dst = Path(tmp) / f"repaired_{src.name}"
                res = repair_document_image(src, dst)
                self.assertTrue(any(a.startswith("deskew(") for a in res.actions_applied), src.name)
                self.assertLess(abs(res.quality_after["skew_angle_deg"]), 1.5, src.name)

    def test_roi_crop_upscales_header(self) -> None:
        src = ROOT / "data" / "images" / "doc_005_clean.png"
        orig = cv2.imread(str(src))
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp) / "roi.png"
            save_header_roi_crop(src, dst, top_frac=0.28, upscale=2.5)
            roi = cv2.imread(str(dst))
            self.assertIsNotNone(roi)
            self.assertAlmostEqual(roi.shape[1] / orig.shape[1], 2.5, delta=0.05)


if __name__ == "__main__":
    unittest.main()
