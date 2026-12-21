"""One-command reproducible evaluation script for PatramGuard (Track 3).

Compares 4 configurations side-by-side on the 32-doc synthetic GST benchmark:
1. Baseline A: Single-pass naive Patram extraction (accept everything)
2. Baseline B: Patram primary extraction + native abstention only
3. Ablation C: Patram + Stage 0 Quality Gate + Stage 3 Domain Rules (no dual-prompt)
4. PatramGuard (Proposed): Full 4-stage pipeline (Quality + Dual-Prompt + Rules + Grounding)

Usage:
    # Offline pipeline dry-run (clearly labeled simulated backend; CPU instant)
    python3 scripts/eval.py --backend simulated

    # Replay recorded REAL Patram 1.5 inference traces (100% reproducible CPU verify)
    python3 scripts/eval.py --backend replay --cache results/patram_traces.jsonl

    # Live Patram 1.5 via OpenAI-compatible vLLM endpoint (20GB+ GPU)
    python3 scripts/eval.py --backend vllm --vllm-url http://127.0.0.1:8000/v1

    # Live Patram 1.5 via Hugging Face Transformers (20GB+ GPU)
    python3 scripts/eval.py --backend hf
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.backends import (  # noqa: E402
    HuggingFacePatramBackend,
    PatramBackend,
    ReplayBackend,
    SimulatedPatramBackend,
    VLLMPatramBackend,
)
from src.pipeline import PatramGuard  # noqa: E402
from src.schemas import CRITICAL_FIELDS, Decision  # noqa: E402


def load_labels(labels_path: Path) -> List[Dict[str, Any]]:
    records: List[Dict[str, Any]] = []
    with labels_path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def field_matches(field_name: str, pred: Any, truth: Any, tol: float = 0.5) -> bool:
    if truth is None:
        return pred is None
    if pred is None:
        return False
    if field_name in {"subtotal", "cgst", "sgst", "igst", "total_amount"}:
        try:
            return abs(float(pred) - float(truth)) <= tol
        except (TypeError, ValueError):
            return False
    np_ = re.sub(r"[^a-z0-9]", "", str(pred).lower())
    nt = re.sub(r"[^a-z0-9]", "", str(truth).lower())
    return np_ == nt


def compute_aurc(confidences: List[float], errors: List[int]) -> float:
    """Area Under the Risk-Coverage Curve (lower is better)."""
    if not confidences:
        return 0.0
    order = np.argsort(-np.array(confidences))
    sorted_errs = np.array(errors)[order]
    cum_errs = np.cumsum(sorted_errs)
    coverages = np.arange(1, len(sorted_errs) + 1)
    risks = cum_errs / coverages
    return float(np.mean(risks))


def evaluate_config(
    name: str,
    records: List[Dict[str, Any]],
    mode: str,
    backend: PatramBackend,
) -> Tuple[Dict[str, Any], List[float], List[int]]:
    """Run one system configuration across all benchmark documents."""
    total_fields = 0
    accepted_fields = 0
    correct_accepted = 0
    silent_errors = 0  # Auto-accepted WRONG field (the Track 3 cardinal sin!)
    all_correct = 0

    # For abstention F1: positive class = "should abstain" (error OR corrupted doc)
    tp = fp = fn = tn = 0
    bad_docs = 0
    bad_docs_false_accepted = 0

    confidences: List[float] = []
    errors: List[int] = []
    latencies: List[float] = []

    guard = None
    if mode == "ablation_no_dual":
        guard = PatramGuard(backend, enable_dual_prompt=False, enable_grounding=True, enable_rules=True, enable_quality_gate=True)
    elif mode == "patram_guard":
        guard = PatramGuard(backend, enable_dual_prompt=True, enable_grounding=True, enable_rules=True, enable_quality_gate=True)

    for rec in records:
        doc_id = rec["doc_id"]
        img_path = ROOT / rec["image_path"]
        gt = rec["ground_truth"]
        is_bad_doc = bool(rec["is_corrupted_or_invalid"])
        if is_bad_doc:
            bad_docs += 1

        if mode == "baseline_naive":
            ext = backend.extract_naive(img_path, doc_id=doc_id)
            latencies.append(ext.latency_ms)
            doc_accepted = True
            for fname in CRITICAL_FIELDS:
                pred = ext.get_field(fname)
                ok = field_matches(fname, pred, gt.get(fname))
                is_err = not ok
                total_fields += 1
                accepted_fields += 1
                if ok:
                    correct_accepted += 1
                    all_correct += 1
                else:
                    silent_errors += 1
                should_abs = is_err
                if should_abs:
                    fn += 1
                else:
                    tn += 1
                confidences.append(1.0)
                errors.append(1 if should_abs else 0)

        elif mode == "baseline_abstention":
            ext = backend.extract_primary(img_path, doc_id=doc_id)
            latencies.append(ext.latency_ms)
            abstained_set = set(ext.abstained_fields or [])
            any_abstain = False
            for fname in CRITICAL_FIELDS:
                pred = ext.get_field(fname)
                ok = field_matches(fname, pred, gt.get(fname))
                did_abstain = (fname in abstained_set) or (pred is None)
                if did_abstain:
                    any_abstain = True
                total_fields += 1
                if ok:
                    all_correct += 1
                if not did_abstain:
                    accepted_fields += 1
                    if ok:
                        correct_accepted += 1
                    else:
                        silent_errors += 1
                should_abs = not ok
                if did_abstain and should_abs:
                    tp += 1
                elif did_abstain and not should_abs:
                    fp += 1
                elif not did_abstain and should_abs:
                    fn += 1
                else:
                    tn += 1
                confidences.append(0.1 if did_abstain else 0.9)
                errors.append(1 if should_abs else 0)
            doc_accepted = not any_abstain

        else:
            assert guard is not None
            report = guard.run(img_path, doc_id=doc_id)
            latencies.append(report.total_latency_ms)
            doc_accepted = report.doc_decision == Decision.AUTO_ACCEPT
            for fname in CRITICAL_FIELDS:
                verdict = report.field_verdicts[fname]
                ok = field_matches(fname, verdict.value, gt.get(fname))
                did_abstain = verdict.decision != Decision.AUTO_ACCEPT
                total_fields += 1
                if ok:
                    all_correct += 1
                if not did_abstain:
                    accepted_fields += 1
                    if ok:
                        correct_accepted += 1
                    else:
                        silent_errors += 1
                should_abs = not ok
                if did_abstain and should_abs:
                    tp += 1
                elif did_abstain and not should_abs:
                    fp += 1
                elif not did_abstain and should_abs:
                    fn += 1
                else:
                    tn += 1
                confidences.append(verdict.trust_score)
                errors.append(1 if should_abs else 0)

        if is_bad_doc and doc_accepted:
            bad_docs_false_accepted += 1

    coverage = accepted_fields / total_fields if total_fields else 0.0
    selective_acc = correct_accepted / accepted_fields if accepted_fields else 0.0
    ser = silent_errors / total_fields if total_fields else 0.0
    far_bad_docs = bad_docs_false_accepted / bad_docs if bad_docs else 0.0
    prec = tp / (tp + fp) if (tp + fp) else 0.0
    rec_f = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * prec * rec_f / (prec + rec_f)) if (prec + rec_f) else 0.0
    aurc = compute_aurc(confidences, errors)

    summary = {
        "system": name,
        "docs": len(records),
        "fields": total_fields,
        "raw_field_acc": round(all_correct / total_fields, 4),
        "coverage": round(coverage, 4),
        "selective_accuracy": round(selective_acc, 4),
        "silent_error_rate": round(ser, 4),
        "false_accept_bad_docs": round(far_bad_docs, 4),
        "abstention_precision": round(prec, 4),
        "abstention_recall": round(rec_f, 4),
        "abstention_f1": round(f1, 4),
        "aurc": round(aurc, 4),
        "mean_latency_ms": round(float(np.mean(latencies)), 1),
    }
    return summary, confidences, errors


def save_plots(
    summaries: List[Dict[str, Any]],
    curves: Dict[str, Tuple[List[float], List[int]]],
    out_path: Path,
) -> None:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.6), dpi=140)
    fig.patch.set_facecolor("#ffffff")

    # Panel 1: Silent Error Rate vs Bad-Doc False Accept Rate
    labels = [s["system"] for s in summaries]
    x = np.arange(len(labels))
    ser = [s["silent_error_rate"] * 100 for s in summaries]
    far = [s["false_accept_bad_docs"] * 100 for s in summaries]

    width = 0.36
    b1 = ax1.bar(x - width / 2, ser, width, label="Field Silent Error Rate (%)", color="#c0392b")
    b2 = ax1.bar(x + width / 2, far, width, label="Bad-Doc False Accept (%)", color="#e67e22")
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, rotation=16, ha="right", fontsize=8.5)
    ax1.set_ylabel("Error / False Accept Rate (%) — Lower is better")
    ax1.set_title("Silent Errors & Bad-Document Leakage")
    ax1.grid(axis="y", alpha=0.25)
    ax1.legend(fontsize=8)
    for bar in list(b1) + list(b2):
        h = bar.get_height()
        ax1.text(bar.get_x() + bar.get_width() / 2, h + 1.0, f"{h:.1f}%", ha="center", va="bottom", fontsize=7)

    # Panel 2: Risk-Coverage Curve
    colors = ["#7f8c8d", "#2980b9", "#8e44ad", "#16a085"]
    for (label, (confs, errs)), color in zip(curves.items(), colors):
        order = np.argsort(-np.array(confs))
        s_errs = np.array(errs)[order]
        cov = np.arange(1, len(s_errs) + 1) / len(s_errs)
        risk = np.cumsum(s_errs) / np.arange(1, len(s_errs) + 1)
        ax2.plot(cov * 100, risk * 100, label=label, linewidth=2.1, color=color)
    ax2.set_xlabel("Coverage (% Fields Auto-Accepted)")
    ax2.set_ylabel("Risk / Error Rate on Accepted Fields (%)")
    ax2.set_title("Risk-Coverage Curve (Lower-Right is Better)")
    ax2.grid(alpha=0.25)
    ax2.legend(fontsize=8)

    plt.tight_layout()
    plt.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def write_markdown_report(summaries: List[Dict[str, Any]], backend_name: str, out_path: Path) -> None:
    lines = [
        "# PatramGuard Evaluation Summary",
        "",
        f"- **Backend:** `{backend_name}`",
        "- **Benchmark:** 32 synthetic Indian GST documents (zero real PII), `--seed 42`",
        "",
    ]
    if "simulated" in backend_name:
        lines += [
            "> **NOTE:** These numbers come from `SimulatedPatramBackend` (an offline pipeline dry-run verifying code correctness on CPU). Re-run with `--backend hf` or `--backend vllm` on a 20GB+ GPU to record **real `bharatgenai/Patram1.5-7B` results** before final submission!",
            "",
        ]
    lines += [
        "| System | Coverage | Selective Acc | Silent Error Rate (↓) | Bad-Doc False Accept (↓) | Abstention F1 (↑) | AURC (↓) | Mean Latency |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for s in summaries:
        lines.append(
            f"| **{s['system']}** | {s['coverage']*100:.1f}% | {s['selective_accuracy']*100:.1f}% | "
            f"{s['silent_error_rate']*100:.1f}% | {s['false_accept_bad_docs']*100:.1f}% | "
            f"{s['abstention_f1']*100:.1f}% | {s['aurc']:.3f} | {s['mean_latency_ms']:.0f} ms |"
        )
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Reproducible PatramGuard evaluation harness.")
    parser.add_argument("--labels", default=str(ROOT / "data" / "labels.jsonl"))
    parser.add_argument("--backend", choices=["simulated", "replay", "vllm", "hf"], default="simulated")
    parser.add_argument("--cache", default=str(ROOT / "results" / "patram_traces.jsonl"))
    parser.add_argument("--vllm-url", default="http://127.0.0.1:8000/v1")
    parser.add_argument("--model-id", default="bharatgenai/Patram1.5-7B")
    parser.add_argument("--out-dir", default=str(ROOT / "results"))
    args = parser.parse_args()

    labels_path = Path(args.labels)
    if not labels_path.exists():
        raise FileNotFoundError(f"Labels not found at {labels_path}. Run data/generate_dataset.py first.")

    records = load_labels(labels_path)
    labels_by_id = {r["doc_id"]: r for r in records}

    if args.backend == "simulated":
        backend: PatramBackend = SimulatedPatramBackend(labels_by_id)
    elif args.backend == "replay":
        backend = ReplayBackend(args.cache)
    elif args.backend == "vllm":
        backend = VLLMPatramBackend(base_url=args.vllm_url, model_id=args.model_id)
    else:
        backend = HuggingFacePatramBackend(model_id=args.model_id)

    configs = [
        ("A: Naive Patram", "baseline_naive"),
        ("B: Native Abstention", "baseline_abstention"),
        ("C: Rules + Quality", "ablation_no_dual"),
        ("D: PatramGuard (Full)", "patram_guard"),
    ]

    summaries: List[Dict[str, Any]] = []
    curves: Dict[str, Tuple[List[float], List[int]]] = {}
    for label, mode in configs:
        summary, confs, errs = evaluate_config(label, records, mode, backend)
        summaries.append(summary)
        curves[label] = (confs, errs)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    metrics_path = out_dir / "metrics.json"
    metrics_path.write_text(
        json.dumps({"backend": backend.name, "results": summaries}, indent=2) + "\n",
        encoding="utf-8",
    )
    save_plots(summaries, curves, out_dir / "benchmark_plot.png")
    write_markdown_report(summaries, backend.name, out_dir / "report.md")

    print(f"\n=== PatramGuard Benchmark ({backend.name}, n={len(records)} docs) ===")
    if args.backend == "simulated":
        print("NOTE: Simulated offline dry-run. Use --backend hf/vllm on a 20GB+ GPU for real Patram 1.5 scores.\n")
    header = f"{'System':<24} {'Cov':>6} {'SelAcc':>7} {'SER↓':>6} {'BadFAR↓':>8} {'AbsF1↑':>7} {'AURC↓':>7} {'ms':>7}"
    print(header)
    print("-" * len(header))
    for s in summaries:
        print(
            f"{s['system']:<24} "
            f"{s['coverage']*100:>5.1f}% "
            f"{s['selective_accuracy']*100:>6.1f}% "
            f"{s['silent_error_rate']*100:>5.1f}% "
            f"{s['false_accept_bad_docs']*100:>7.1f}% "
            f"{s['abstention_f1']*100:>6.1f}% "
            f"{s['aurc']:>7.3f} "
            f"{s['mean_latency_ms']:>6.0f}"
        )
    print(f"\nSaved -> {metrics_path}")
    print(f"Saved -> {out_dir / 'benchmark_plot.png'}")
    print(f"Saved -> {out_dir / 'report.md'}")


if __name__ == "__main__":
    main()
