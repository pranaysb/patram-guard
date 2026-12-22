"""Public Real-World Benchmark Evaluator: ICDAR 2019 SROIE (CC-BY-4.0).

Tests real `bharatgenai/Patram1.5-7B` generalization BEYOND synthetic invoices
using real photographed/scanned receipts from `jsdnrs/ICDAR2019-SROIE` (CC-BY-4.0,
ungated on Hugging Face).

Run on Kaggle 2xT4 GPU (or any 20GB+ VRAM GPU):
    pip install -q datasets "transformers==4.57.6" "huggingface-hub<1.0" accelerate einops
    python3 scripts/eval_sroie_public.py --n 25 --out-dir results_sroie
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.backends import HuggingFacePatramBackend, parse_json_payload  # noqa: E402
from src.quality_gate import analyze_image_quality  # noqa: E402
from src.repair import repair_document_image  # noqa: E402

SROIE_PROMPT = """Read this real-world scanned receipt image.
Extract these fields into strict JSON only (return null and add to "abstained_fields" if unreadable/uncertain):
{
  "company": "merchant/store name or null",
  "date": "date string or null",
  "total": number or null,
  "abstained_fields": []
}
"""


def _norm_str(x: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", str(x or "").lower())


def _parse_total(x: Any) -> float | None:
    if x is None or x == "":
        return None
    s = re.sub(r"[^0-9.]", "", str(x))
    try:
        return float(s)
    except ValueError:
        return None


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate Patram 1.5 on public CC-BY-4.0 SROIE receipts.")
    parser.add_argument("--n", type=int, default=25)
    parser.add_argument("--split", default="test")
    parser.add_argument("--out-dir", default=str(ROOT / "results_sroie"))
    args = parser.parse_args()

    from datasets import load_dataset

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    ds = load_dataset("jsdnrs/ICDAR2019-SROIE", split=args.split)
    n = min(args.n, len(ds))

    backend = HuggingFacePatramBackend(model_id="bharatgenai/Patram1.5-7B")
    rows: List[Dict[str, Any]] = []
    tot_ok_raw = tot_ok_rep = 0
    with tempfile.TemporaryDirectory() as tmp:
        for i in range(n):
            item = ds[i]
            img = item["image"].convert("RGB")
            img_path = Path(tmp) / f"sroie_{i:03d}.png"
            img.save(img_path)
            ent = item.get("entities") or {}
            if isinstance(ent, str):
                ent = parse_json_payload(ent)
            gt_total = _parse_total(ent.get("total"))

            q = analyze_image_quality(img_path)
            raw_txt, _ = backend._run_prompt(img_path, SROIE_PROMPT)
            raw_pred = parse_json_payload(raw_txt)
            p_tot = _parse_total(raw_pred.get("total"))
            raw_hit = (gt_total is not None and p_tot is not None and abs(p_tot - gt_total) <= 0.05)
            tot_ok_raw += int(raw_hit)

            rep_hit = raw_hit
            rep_actions: List[str] = []
            if not q.passed or q.contrast_std < 32 or abs(q.skew_angle_deg) > 2.0:
                rep_path = Path(tmp) / f"sroie_{i:03d}_rep.png"
                rep = repair_document_image(img_path, rep_path)
                rep_actions = rep.actions_applied
                if rep_actions:
                    rep_txt, _ = backend._run_prompt(rep_path, SROIE_PROMPT)
                    rep_pred = parse_json_payload(rep_txt)
                    rp_tot = _parse_total(rep_pred.get("total"))
                    rep_hit = (gt_total is not None and rp_tot is not None and abs(rp_tot - gt_total) <= 0.05)
            tot_ok_rep += int(rep_hit)
            rows.append(
                {
                    "idx": i,
                    "gt_total": gt_total,
                    "raw_pred": raw_pred,
                    "raw_total_ok": raw_hit,
                    "repaired_total_ok": rep_hit,
                    "repair_actions": rep_actions,
                    "quality": q.to_dict(),
                }
            )
            print(f"[{i+1}/{n}] gt_total={gt_total} raw_ok={raw_hit} rep_ok={rep_hit} actions={rep_actions}", flush=True)

    summary = {
        "dataset": "jsdnrs/ICDAR2019-SROIE",
        "license": "CC-BY-4.0",
        "split": args.split,
        "n": n,
        "raw_total_acc": round(tot_ok_raw / n, 4),
        "repaired_total_acc": round(tot_ok_rep / n, 4),
    }
    (out_dir / "sroie_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    (out_dir / "sroie_rows.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    print("\n=== SROIE Public Benchmark Summary ===")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
