"""One-command reproducible evaluation script for PatramGuard (Track 3).

Compares 5 configurations side-by-side on the 32-doc synthetic GST benchmark:
1. A: Naive Patram (single-pass, accept everything)
2. B: Native Abstention (Patram primary prompt abstention only)
3. C: Rules + Quality (Stages 0, 1, 3 — ablation without dual-prompt)
4. D: PatramGuard v1 (Full 4 stages, before skew-aware free-text veto)
5. E: PatramGuard v2 (Full 4 stages + skew-aware free-text veto)

Outputs:
- results/metrics.json (including ECE, Brier, AURC, Clean-Doc Accept, Bootstrap 95% CI)
- results/report.md (Markdown table + statistical significance summary)
- results/benchmark_plot.png (Silent Error Rate + Bad-Doc Leakage + Risk-Coverage)
- results/calibration_plot.png (10-bin Reliability Diagram)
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
    return [
        json.loads(line)
        for line in labels_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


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


def compute_ece_and_brier(confidences: List[float], errors: List[int], n_bins: int = 10) -> Tuple[float, float]:
    """Compute Expected Calibration Error (ECE) and Brier Score on correctness."""
    confs = np.array(confidences, dtype=np.float64)
    correct = 1.0 - np.array(errors, dtype=np.float64)
    brier = float(np.mean((confs - correct) ** 2))
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    n = len(confs)
    for i in range(n_bins):
        lo, hi = bins[i], bins[i + 1]
        mask = (confs >= lo) & (confs <= hi if i == n_bins - 1 else confs < hi)
        if np.any(mask):
            ece += (np.sum(mask) / n) * abs(float(np.mean(correct[mask])) - float(np.mean(confs[mask])))
    return float(ece), brier


def bootstrap_ser_diff_ci(
    naive_silent: List[int],
    guard_silent: List[int],
    n_boot: int = 2000,
    seed: int = 42,
) -> Dict[str, float]:
    """Paired bootstrap 95% CI for Silent Error Rate reduction (naive - guard)."""
    a = np.array(naive_silent, dtype=np.float64)
    b = np.array(guard_silent, dtype=np.float64)
    rng = np.random.default_rng(seed)
    n = len(a)
    diffs = np.empty(n_boot, dtype=np.float64)
    for i in range(n_boot):
        idx = rng.integers(0, n, size=n)
        diffs[i] = np.mean(a[idx]) - np.mean(b[idx])
    return {
        "mean_reduction_pp": round(float(np.mean(diffs) * 100), 2),
        "ci95_low_pp": round(float(np.percentile(diffs, 2.5) * 100), 2),
        "ci95_high_pp": round(float(np.percentile(diffs, 97.5) * 100), 2),
    }


def evaluate_config(
    name: str,
    records: List[Dict[str, Any]],
    mode: str,
    backend: PatramBackend,
) -> Tuple[Dict[str, Any], List[float], List[int], List[int]]:
    total_fields = 0
    accepted_fields = 0
    correct_accepted = 0
    silent_errors = 0
    all_correct = 0

    tp = fp = fn = tn = 0
    bad_docs = 0
    bad_docs_false_accepted = 0
    clean_docs = 0
    clean_docs_accepted = 0

    confidences: List[float] = []
    errors: List[int] = []
    silent_vec: List[int] = []
    latencies: List[float] = []

    guard = None
    if mode == "ablation_no_dual":
        guard = PatramGuard(
            backend,
            enable_dual_prompt=False,
            enable_grounding=True,
            enable_rules=True,
            enable_quality_gate=True,
            enable_skew_veto=False,
        )
    elif mode == "patram_guard_v1":
        guard = PatramGuard(
            backend,
            enable_dual_prompt=True,
            enable_grounding=True,
            enable_rules=True,
            enable_quality_gate=True,
            enable_skew_veto=False,
        )
    elif mode == "patram_guard_v2":
        guard = PatramGuard(
            backend,
            enable_dual_prompt=True,
            enable_grounding=True,
            enable_rules=True,
            enable_quality_gate=True,
            enable_skew_veto=True,
            skew_veto_deg=8.0,
        )

    for rec in records:
        doc_id = rec["doc_id"]
        img_path = ROOT / rec["image_path"]
        gt = rec["ground_truth"]
        is_bad_doc = bool(rec["is_corrupted_or_invalid"])
        is_clean_doc = rec["scenario"] in ("clean", "clean_tricky")
        if is_bad_doc:
            bad_docs += 1
        if is_clean_doc:
            clean_docs += 1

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
                if is_err:
                    fn += 1
                else:
                    tn += 1
                confidences.append(1.0)
                errors.append(1 if is_err else 0)
                silent_vec.append(1 if is_err else 0)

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
                is_silent = 0
                if not did_abstain:
                    accepted_fields += 1
                    if ok:
                        correct_accepted += 1
                    else:
                        silent_errors += 1
                        is_silent = 1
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
                silent_vec.append(is_silent)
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
                is_silent = 0
                if not did_abstain:
                    accepted_fields += 1
                    if ok:
                        correct_accepted += 1
                    else:
                        silent_errors += 1
                        is_silent = 1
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
                silent_vec.append(is_silent)

        if is_bad_doc and doc_accepted:
            bad_docs_false_accepted += 1
        if is_clean_doc and doc_accepted:
            clean_docs_accepted += 1

    coverage = accepted_fields / total_fields if total_fields else 0.0
    selective_acc = correct_accepted / accepted_fields if accepted_fields else 0.0
    ser = silent_errors / total_fields if total_fields else 0.0
    far_bad_docs = bad_docs_false_accepted / bad_docs if bad_docs else 0.0
    clean_accept_rate = clean_docs_accepted / clean_docs if clean_docs else 0.0
    prec = tp / (tp + fp) if (tp + fp) else 0.0
    rec_f = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * prec * rec_f / (prec + rec_f)) if (prec + rec_f) else 0.0
    aurc = compute_aurc(confidences, errors)
    ece, brier = compute_ece_and_brier(confidences, errors)

    summary = {
        "system": name,
        "docs": len(records),
        "fields": total_fields,
        "raw_field_acc": round(all_correct / total_fields, 4),
        "coverage": round(coverage, 4),
        "selective_accuracy": round(selective_acc, 4),
        "silent_errors_count": silent_errors,
        "silent_error_rate": round(ser, 4),
        "false_accept_bad_docs": round(far_bad_docs, 4),
        "clean_doc_accept_rate": round(clean_accept_rate, 4),
        "abstention_precision": round(prec, 4),
        "abstention_recall": round(rec_f, 4),
        "abstention_f1": round(f1, 4),
        "aurc": round(aurc, 4),
        "ece": round(ece, 4),
        "brier": round(brier, 4),
        "mean_latency_ms": round(float(np.mean(latencies)), 1),
    }
    return summary, confidences, errors, silent_vec


def save_plots(
    summaries: List[Dict[str, Any]],
    curves: Dict[str, Tuple[List[float], List[int]]],
    out_dir: Path,
) -> None:
    # Figure 1: Silent Error Rate, Bad-Doc Leakage, and Risk-Coverage Curve
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 4.8), dpi=150)
    fig.patch.set_facecolor("#ffffff")

    labels = [s["system"] for s in summaries]
    x = np.arange(len(labels))
    ser = [s["silent_error_rate"] * 100 for s in summaries]
    far = [s["false_accept_bad_docs"] * 100 for s in summaries]

    width = 0.36
    b1 = ax1.bar(x - width / 2, ser, width, label="Field Silent Error Rate (%)", color="#c0392b")
    b2 = ax1.bar(x + width / 2, far, width, label="Bad-Doc False Accept (%)", color="#e67e22")
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, rotation=18, ha="right", fontsize=8)
    ax1.set_ylabel("Error / False Accept Rate (%) — Lower is better")
    ax1.set_title("Silent Errors & Bad-Document Leakage")
    ax1.grid(axis="y", alpha=0.25)
    ax1.legend(fontsize=8)
    for bar in list(b1) + list(b2):
        h = bar.get_height()
        ax1.text(bar.get_x() + bar.get_width() / 2, h + 1.0, f"{h:.1f}%", ha="center", va="bottom", fontsize=7)

    colors = ["#7f8c8d", "#2980b9", "#8e44ad", "#d35400", "#16a085"]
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
    ax2.legend(fontsize=7.5)

    plt.tight_layout()
    plt.savefig(out_dir / "benchmark_plot.png", bbox_inches="tight")
    plt.close(fig)

    # Figure 2: Reliability Diagram (Calibration)
    fig, ax = plt.subplots(figsize=(6.2, 4.8), dpi=150)
    ax.plot([0, 1], [0, 1], "k--", alpha=0.5, label="Perfect Calibration")
    for name, color in [
        ("B: Native Abstention", "#2980b9"),
        ("E: PatramGuard v2", "#16a085"),
    ]:
        if name not in curves:
            continue
        confs_arr = np.array(curves[name][0])
        corr_arr = 1.0 - np.array(curves[name][1])
        bins = np.linspace(0.0, 1.0, 11)
        xs, ys = [], []
        for i in range(10):
            lo, hi = bins[i], bins[i + 1]
            mask = (confs_arr >= lo) & (confs_arr <= hi if i == 9 else confs_arr < hi)
            if np.sum(mask) >= 3:
                xs.append(float(np.mean(confs_arr[mask])))
                ys.append(float(np.mean(corr_arr[mask])))
        ax.plot(xs, ys, marker="o", linewidth=2.0, markersize=7, color=color, label=name)
    ax.set_xlabel("Predicted Trust Score")
    ax.set_ylabel("Observed Empirical Accuracy")
    ax.set_title("Reliability Diagram (Field-Level Calibration)")
    ax.set_xlim(-0.02, 1.04)
    ax.set_ylim(-0.02, 1.04)
    ax.grid(alpha=0.25)
    ax.legend(fontsize=9)
    plt.tight_layout()
    plt.savefig(out_dir / "calibration_plot.png", bbox_inches="tight")
    plt.close(fig)


def write_markdown_report(
    summaries: List[Dict[str, Any]],
    ci: Dict[str, float],
    backend_name: str,
    out_path: Path,
) -> None:
    lines = [
        "# PatramGuard Evaluation Summary",
        "",
        f"- **Backend:** `{backend_name}`",
        "- **Benchmark:** 32 synthetic Indian GST documents (320 fields, zero real PII), `--seed 42`",
        f"- **Paired Bootstrap 95% CI (SER reduction, E vs A):** **{ci['mean_reduction_pp']:.2f} pp** "
        f"(95% CI: `[{ci['ci95_low_pp']:.2f}, {ci['ci95_high_pp']:.2f}]` pp, 2,000 resamples)",
        "",
        "| System | Cov | SelAcc | Silent Err (↓) | BadFAR (↓) | Clean Accept (↑) | AbsF1 (↑) | AURC (↓) | ECE (↓) | Brier (↓) | ms |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for s in summaries:
        lines.append(
            f"| **{s['system']}** | {s['coverage']*100:.1f}% | {s['selective_accuracy']*100:.1f}% | "
            f"{s['silent_error_rate']*100:.1f}% ({s['silent_errors_count']}) | "
            f"{s['false_accept_bad_docs']*100:.1f}% | {s['clean_doc_accept_rate']*100:.1f}% | "
            f"{s['abstention_f1']*100:.1f}% | {s['aurc']:.3f} | {s['ece']:.3f} | {s['brier']:.3f} | "
            f"{s['mean_latency_ms']:.0f} |"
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
        ("D: PatramGuard v1", "patram_guard_v1"),
        ("E: PatramGuard v2", "patram_guard_v2"),
    ]

    summaries: List[Dict[str, Any]] = []
    curves: Dict[str, Tuple[List[float], List[int]]] = {}
    silent_vecs: Dict[str, List[int]] = {}
    for label, mode in configs:
        summary, confs, errs, svec = evaluate_config(label, records, mode, backend)
        summaries.append(summary)
        curves[label] = (confs, errs)
        silent_vecs[label] = svec

    ci = bootstrap_ser_diff_ci(silent_vecs["A: Naive Patram"], silent_vecs["E: PatramGuard v2"])

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    metrics_path = out_dir / "metrics.json"
    metrics_path.write_text(
        json.dumps({"backend": backend.name, "bootstrap_ser_reduction_E_vs_A": ci, "results": summaries}, indent=2) + "\n",
        encoding="utf-8",
    )
    save_plots(summaries, curves, out_dir)
    write_markdown_report(summaries, ci, backend.name, out_dir / "report.md")

    print(f"\n=== PatramGuard Benchmark ({backend.name}, n={len(records)} docs, 320 fields) ===")
    header = f"{'System':<22} {'Cov':>6} {'SelAcc':>7} {'SER↓':>10} {'BadFAR↓':>8} {'AbsF1↑':>7} {'AURC↓':>7} {'ECE↓':>6} {'Brier↓':>7}"
    print(header)
    print("-" * len(header))
    for s in summaries:
        print(
            f"{s['system']:<22} "
            f"{s['coverage']*100:>5.1f}% "
            f"{s['selective_accuracy']*100:>6.1f}% "
            f"{s['silent_error_rate']*100:>4.1f}%({s['silent_errors_count']:>2}) "
            f"{s['false_accept_bad_docs']*100:>7.1f}% "
            f"{s['abstention_f1']*100:>6.1f}% "
            f"{s['aurc']:>7.3f} "
            f"{s['ece']:>6.3f} "
            f"{s['brier']:>7.3f}"
        )
    print(
        f"\nBootstrap 95% CI (SER reduction, E vs A): "
        f"{ci['mean_reduction_pp']:.2f} pp [{ci['ci95_low_pp']:.2f}, {ci['ci95_high_pp']:.2f}]"
    )
    print(f"Saved -> {metrics_path}")
    print(f"Saved -> {out_dir / 'benchmark_plot.png'}")
    print(f"Saved -> {out_dir / 'calibration_plot.png'}")
    print(f"Saved -> {out_dir / 'report.md'}")


if __name__ == "__main__":
    main()
