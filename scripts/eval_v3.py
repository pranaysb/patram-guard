"""Reproducible evaluation & plotting for PatramGuard v3 (80 total real Patram 1.5 docs).

Reads:
- `results_v3/v2_recovery_results.json` (Part A: closed-loop repair of v2 failures)
- `results_v3/v3_patram_traces.jsonl`   (Part B: 48-doc 4-layout hard benchmark)

Writes:
- `results_v3/v3_summary.json`
- `results_v3/v3_layouts_plot.png`
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any, Dict

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.validators import validate_gstin  # noqa: E402


def _eq(a: Any, b: Any, num: bool = False) -> bool:
    if b is None:
        return a is None
    if a is None:
        return False
    if num:
        try:
            return abs(float(a) - float(b)) <= 0.5
        except (TypeError, ValueError):
            return False
    return re.sub(r"[^a-z0-9]", "", str(a).lower()) == re.sub(r"[^a-z0-9]", "", str(b).lower())


def main() -> None:
    rec_path = ROOT / "results_v3" / "v2_recovery_results.json"
    traces_path = ROOT / "results_v3" / "v3_patram_traces.jsonl"
    labels = {
        r["doc_id"]: r
        for r in (json.loads(l) for l in (ROOT / "data_v3" / "labels.jsonl").read_text().splitlines() if l.strip())
    }

    recovery = json.loads(rec_path.read_text(encoding="utf-8"))
    rows = [json.loads(l) for l in traces_path.read_text(encoding="utf-8").splitlines() if l.strip()]

    # Part A summary
    part_a: Dict[str, Dict[str, int]] = {
        "clahe_low_contrast": {"n": 0, "recovered": 0},
        "deskew_vendor": {"n": 0, "recovered": 0},
        "roi_2_5x_gstin": {"n": 0, "recovered": 0},
    }
    for r in recovery:
        if r["mode"] == "clahe":
            part_a["clahe_low_contrast"]["n"] += 1
            ap = r["after_primary"]
            if _eq(ap.get("gstin"), r["gt_gstin"]) and _eq(ap.get("total_amount"), r["gt_total"], True):
                part_a["clahe_low_contrast"]["recovered"] += 1
        elif r["mode"] == "deskew":
            part_a["deskew_vendor"]["n"] += 1
            if _eq(r["after_primary"].get("vendor_name"), r["gt_vendor"]):
                part_a["deskew_vendor"]["recovered"] += 1
        elif r["mode"] == "roi_crop":
            part_a["roi_2_5x_gstin"]["n"] += 1
            if _eq(r["roi_pred"].get("gstin"), r["gt_gstin"]):
                part_a["roi_2_5x_gstin"]["recovered"] += 1

    # Part B summary by layout + Stage 3 GSTIN catch rate
    by_layout: Dict[str, Dict[str, int]] = {}
    gstin_errors_raw = 0
    gstin_errors_caught = 0
    for row in rows:
        gt = labels[row["doc_id"]]["ground_truth"]
        if row["scenario"] == "blank_page":
            continue
        lay = row["layout"]
        raw = row["raw_primary"]
        rep = row["repaired_primary"] or raw
        roi = row["roi_pred"] or {}
        d = by_layout.setdefault(lay, {"n": 0, "raw_g": 0, "rep_g": 0, "roi_g": 0, "raw_t": 0, "rep_t": 0})
        d["n"] += 1
        d["raw_g"] += int(_eq(raw.get("gstin"), gt.get("gstin")))
        d["rep_g"] += int(_eq(rep.get("gstin"), gt.get("gstin")))
        d["roi_g"] += int(_eq(roi.get("gstin"), gt.get("gstin")))
        d["raw_t"] += int(_eq(raw.get("total_amount"), gt.get("total_amount"), True))
        d["rep_t"] += int(_eq(rep.get("total_amount"), gt.get("total_amount"), True))

        if not _eq(raw.get("gstin"), gt.get("gstin")):
            gstin_errors_raw += 1
            ok, _ = validate_gstin(raw.get("gstin"))
            if not ok:
                gstin_errors_caught += 1

    # Also check how many invalid_gstin docs (where OCR read faithfully) Stage 3 caught
    invalid_caught = 0
    invalid_total = 0
    for row in rows:
        if row["scenario"] == "invalid_gstin":
            invalid_total += 1
            ok, _ = validate_gstin(row["raw_primary"].get("gstin"))
            if not ok:
                invalid_caught += 1

    print("=== PART A: CLOSED-LOOP RECOVERY (REAL PATRAM 1.5-7B) ===")
    for k, v in part_a.items():
        print(f"  {k:<22}: {v['recovered']}/{v['n']}")

    print("\n=== PART B: 4-LAYOUT GENERALIZATION (n=46 non-blank docs) ===")
    for lay, d in sorted(by_layout.items()):
        n = d["n"]
        print(
            f"  {lay:<18} n={n:2d} | GSTIN raw={d['raw_g']/n*100:5.1f}% rep={d['rep_g']/n*100:5.1f}% "
            f"roi={d['roi_g']/n*100:5.1f}% | Total raw={d['raw_t']/n*100:5.1f}%"
        )
    print(f"\nStage 3 GSTIN validator caught OCR errors: {gstin_errors_caught}/{gstin_errors_raw}")
    print(f"Stage 3 GSTIN validator caught tampered GSTINs: {invalid_caught}/{invalid_total}")

    # Plot
    layouts = sorted(by_layout.keys())
    x = np.arange(len(layouts))
    w = 0.25
    raw_pct = [by_layout[l]["raw_g"] / by_layout[l]["n"] * 100 for l in layouts]
    rep_pct = [by_layout[l]["rep_g"] / by_layout[l]["n"] * 100 for l in layouts]
    roi_pct = [by_layout[l]["roi_g"] / by_layout[l]["n"] * 100 for l in layouts]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 4.2), dpi=150)
    b1 = ax1.bar(x - w, raw_pct, w, label="Raw Full-Page", color="#64748b")
    b2 = ax1.bar(x, rep_pct, w, label="Auto-Repaired", color="#2563eb")
    b3 = ax1.bar(x + w, roi_pct, w, label="2.5x Header ROI", color="#16a085")
    ax1.set_xticks(x)
    ax1.set_xticklabels(layouts, rotation=12, ha="right", fontsize=8.5)
    ax1.set_ylabel("Exact GSTIN Accuracy (%)")
    ax1.set_ylim(0, 115)
    ax1.set_title("Hard-48 GSTIN Accuracy Across 4 Layouts")
    ax1.grid(axis="y", alpha=0.25)
    ax1.legend(fontsize=8)
    for bar in list(b1) + list(b2) + list(b3):
        h = bar.get_height()
        ax1.text(bar.get_x() + bar.get_width() / 2, h + 1.5, f"{h:.0f}%", ha="center", va="bottom", fontsize=6.5)

    # Panel 2: Closed-loop recovery rates on v2 failures
    cats = ["CLAHE Contrast\n(low_contrast)", "Auto-Deskew\n(clipped frame)", "2.5x ROI Zoom\n(AAFCC->AAFC)"]
    vals = [
        part_a["clahe_low_contrast"]["recovered"] / max(1, part_a["clahe_low_contrast"]["n"]) * 100,
        part_a["deskew_vendor"]["recovered"] / max(1, part_a["deskew_vendor"]["n"]) * 100,
        part_a["roi_2_5x_gstin"]["recovered"] / max(1, part_a["roi_2_5x_gstin"]["n"]) * 100,
    ]
    colors = ["#10b981", "#f59e0b", "#ef4444"]
    bars = ax2.bar(cats, vals, width=0.52, color=colors)
    ax2.set_ylim(0, 118)
    ax2.set_ylabel("Field Recovery Rate (%)")
    ax2.set_title("Closed-Loop Repair vs. Root-Cause Limits")
    ax2.grid(axis="y", alpha=0.25)
    for bar, v in zip(bars, vals):
        ax2.text(bar.get_x() + bar.get_width() / 2, v + 2.5, f"{v:.0f}%", ha="center", va="bottom", fontsize=8.5, fontweight="bold")

    plt.tight_layout()
    plot_path = ROOT / "results_v3" / "v3_layouts_plot.png"
    plt.savefig(plot_path, bbox_inches="tight")
    plt.close(fig)

    summary = {
        "part_a_recovery": part_a,
        "part_b_by_layout": by_layout,
        "stage3_gstin_ocr_errors_caught": f"{gstin_errors_caught}/{gstin_errors_raw}",
        "stage3_tampered_gstins_caught": f"{invalid_caught}/{invalid_total}",
    }
    out_json = ROOT / "results_v3" / "v3_summary.json"
    out_json.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"\nSaved -> {out_json}\nSaved -> {plot_path}")


if __name__ == "__main__":
    main()
