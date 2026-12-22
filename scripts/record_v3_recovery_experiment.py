"""Closed-Loop Auto-Repair & 2.5x Header ROI Crop Experiment (`PatramGuard v3`).

Run on Kaggle 2xT4 GPU (or any 20GB+ VRAM GPU) to measure real `bharatgenai/Patram1.5-7B`:
Part A: Closed-loop recovery of our exact v2 failures:
  - 4 repeated-char GSTIN drops (`AAFCC -> AAFC`) via 2.5x upscaled blind header ROI crop
  - 2 rotated-scan prefix truncations (`Kaveri -> Veri`, `Malabar -> Bar`) via auto-deskew
  - 2 faded low-contrast scans via CLAHE + shadow normalization
Part B: Generalization across the 48-doc, 4-layout hard benchmark (`data_v3/labels.jsonl`):
  - `corporate_boxed`, `minimal_saas`, `tally_dense`, `thermal_receipt`
  - Comparing RAW Patram 1.5 vs. AUTO-REPAIRED Patram 1.5 + Guard!
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.backends import HuggingFacePatramBackend, PatramBackend, VLLMPatramBackend, parse_json_payload  # noqa: E402
from src.repair import repair_document_image, save_header_roi_crop  # noqa: E402

HEADER_ROI_PROMPT = """Read this zoomed-in top header of an Indian business invoice.
Extract ONLY these 4 fields in strict JSON (return null if unreadable):
{
  "vendor_name": "exact full vendor name preserving leading letters",
  "gstin": "exact 15-character Indian GSTIN preserving EVERY repeated letter or digit",
  "invoice_number": "exact invoice number",
  "invoice_date": "YYYY-MM-DD or original date string"
}
"""


def _read_roi(backend: PatramBackend, roi_path: Path) -> Dict[str, Any]:
    if hasattr(backend, "_run_prompt"):
        raw, latency = backend._run_prompt(roi_path, HEADER_ROI_PROMPT)  # type: ignore[attr-defined]
        data = parse_json_payload(raw)
        data["_latency_ms"] = round(latency, 2)
        return data
    ext = backend.extract_verify(roi_path, doc_id=roi_path.stem)
    return {
        "vendor_name": ext.vendor_name,
        "gstin": ext.gstin,
        "invoice_number": ext.invoice_number,
        "invoice_date": ext.invoice_date,
        "_latency_ms": ext.latency_ms,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Record v3 closed-loop recovery + 4-layout benchmark traces.")
    parser.add_argument("--backend", choices=["hf", "vllm"], default="hf")
    parser.add_argument("--vllm-url", default="http://127.0.0.1:8000/v1")
    parser.add_argument("--model-id", default="bharatgenai/Patram1.5-7B")
    parser.add_argument("--out-dir", default=str(ROOT / "results_v3"))
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    repair_dir = out_dir / "repaired_images"
    roi_dir = out_dir / "roi_crops"
    repair_dir.mkdir(parents=True, exist_ok=True)
    roi_dir.mkdir(parents=True, exist_ok=True)

    backend: PatramBackend = (
        HuggingFacePatramBackend(model_id=args.model_id)
        if args.backend == "hf"
        else VLLMPatramBackend(base_url=args.vllm_url, model_id=args.model_id)
    )

    t0 = time.perf_counter()

    # --- PART A: Targeted Closed-Loop Recovery on v2 Failures ---
    v2_labels = {
        r["doc_id"]: r
        for r in (json.loads(l) for l in (ROOT / "data" / "labels.jsonl").read_text().splitlines() if l.strip())
    }
    recovery_targets = [
        ("doc_005_clean", "roi_crop"),
        ("doc_013_clean_tricky", "roi_crop"),
        ("doc_021_occluded_total", "roi_crop"),
        ("doc_029_math_mismatch", "roi_crop"),
        ("doc_023_skewed_scan", "deskew"),
        ("doc_024_skewed_scan", "deskew"),
        ("doc_019_low_contrast", "clahe"),
        ("doc_020_low_contrast", "clahe"),
    ]
    recovery_rows: List[Dict[str, Any]] = []
    for doc_id, mode in recovery_targets:
        rec = v2_labels[doc_id]
        src = ROOT / rec["image_path"]
        gt = rec["ground_truth"]
        print(f"[Part A | {mode}] {doc_id} ...", flush=True)

        if mode == "roi_crop":
            roi_path = roi_dir / f"{doc_id}_roi.png"
            save_header_roi_crop(src, roi_path, top_frac=0.28, upscale=2.5)
            roi_pred = _read_roi(backend, roi_path)
            recovery_rows.append(
                {
                    "doc_id": doc_id,
                    "mode": mode,
                    "gt_gstin": gt.get("gstin"),
                    "gt_vendor": gt.get("vendor_name"),
                    "roi_pred": roi_pred,
                }
            )
        else:
            rep_path = repair_dir / f"{doc_id}_repaired.png"
            rep = repair_document_image(src, rep_path, force_contrast=(mode == "clahe"))
            after_ext = backend.extract_primary(rep_path, doc_id=doc_id)
            recovery_rows.append(
                {
                    "doc_id": doc_id,
                    "mode": mode,
                    "repair": rep.to_dict(),
                    "gt_vendor": gt.get("vendor_name"),
                    "gt_gstin": gt.get("gstin"),
                    "gt_total": gt.get("total_amount"),
                    "after_primary": after_ext.to_dict(),
                }
            )

    rec_path = out_dir / "v2_recovery_results.json"
    rec_path.write_text(json.dumps(recovery_rows, indent=2) + "\n", encoding="utf-8")
    print(f"Saved Part A recovery -> {rec_path}", flush=True)

    # --- PART B: 48-Doc 4-Layout Hard Benchmark ---
    v3_labels = [
        json.loads(l)
        for l in (ROOT / "data_v3" / "labels.jsonl").read_text().splitlines()
        if l.strip()
    ]
    traces_path = out_dir / "v3_patram_traces.jsonl"
    with traces_path.open("w", encoding="utf-8") as f:
        for idx, rec in enumerate(v3_labels, start=1):
            doc_id = rec["doc_id"]
            src = ROOT / rec["image_path"]
            print(f"[Part B {idx}/{len(v3_labels)}] {doc_id} ...", flush=True)

            raw_primary = backend.extract_primary(src, doc_id=doc_id)
            # Apply closed-loop auto-repair only if Stage 0 flags a recoverable issue
            rep_path = repair_dir / f"{doc_id}_repaired.png"
            rep = repair_document_image(src, rep_path)
            repaired_primary = None
            if rep.actions_applied and rec["scenario"] != "blank_page":
                repaired_primary = backend.extract_primary(rep_path, doc_id=doc_id).to_dict()

            # Blind 2.5x header ROI check for non-blank invoices
            roi_pred = None
            if rec["scenario"] != "blank_page":
                roi_src = rep_path if rep.actions_applied else src
                roi_path = roi_dir / f"{doc_id}_roi.png"
                save_header_roi_crop(roi_src, roi_path, top_frac=0.28, upscale=2.5)
                roi_pred = _read_roi(backend, roi_path)

            row = {
                "doc_id": doc_id,
                "layout": rec["layout"],
                "scenario": rec["scenario"],
                "repair": rep.to_dict(),
                "raw_primary": raw_primary.to_dict(),
                "repaired_primary": repaired_primary,
                "roi_pred": roi_pred,
            }
            f.write(json.dumps(row) + "\n")
            f.flush()

    print(f"All v3 experiments complete in {time.perf_counter()-t0:.1f}s -> {out_dir}", flush=True)


if __name__ == "__main__":
    main()
