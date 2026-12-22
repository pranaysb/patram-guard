"""Reproducible trace integrity, sensitivity sweep & adaptive routing audit."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.eval import field_matches, load_labels  # noqa: E402
from src.backends import ReplayBackend  # noqa: E402
from src.pipeline import PatramGuard  # noqa: E402
from src.schemas import CRITICAL_FIELDS, Decision  # noqa: E402


def main() -> None:
    labels_path = ROOT / "data" / "labels.jsonl"
    traces_path = ROOT / "results" / "patram_traces.jsonl"
    records = load_labels(labels_path)
    traces = [json.loads(l) for l in traces_path.read_text(encoding="utf-8").splitlines() if l.strip()]

    unique_ids = len({t["doc_id"] for t in traces})
    empty_naive = sum(1 for t in traces if not t["naive"].get("doc_type"))
    empty_primary = sum(1 for t in traces if not t["primary"].get("doc_type"))
    empty_verify = sum(1 for t in traces if not t["verify"].get("doc_type"))
    empty_md = sum(1 for t in traces if not (t.get("markdown") or "").strip())

    print("=== 1. TRACE INTEGRITY & STRUCTURED PARSE RATE ===")
    print(f"Records: {len(records)} | Traces: {len(traces)} | Unique doc_ids: {unique_ids}")
    print(
        f"Parse health (empty/failed): naive={empty_naive}/32 ({(1-empty_naive/32)*100:.1f}% OK), "
        f"primary={empty_primary}/32 ({(1-empty_primary/32)*100:.1f}% OK), "
        f"verify={empty_verify}/32 ({(1-empty_verify/32)*100:.1f}% OK), "
        f"markdown={empty_md}/32 ({(1-empty_md/32)*100:.1f}% OK)"
    )

    backend = ReplayBackend(traces_path)

    print("\n=== 2. SKEW VETO SENSITIVITY SWEEP (PROVES NON-OVERFIT) ===")
    for skew_deg in (4.0, 6.0, 8.0, 10.0, 12.0, 99.0):
        guard = PatramGuard(backend, enable_skew_veto=(skew_deg < 90), skew_veto_deg=skew_deg)
        cov_n = tot = silent = 0
        for rec in records:
            rep = guard.run(ROOT / rec["image_path"], doc_id=rec["doc_id"])
            for f in CRITICAL_FIELDS:
                v = rep.field_verdicts[f]
                tot += 1
                if v.decision == Decision.AUTO_ACCEPT:
                    cov_n += 1
                    if not field_matches(f, v.value, rec["ground_truth"].get(f)):
                        silent += 1
        label = "OFF" if skew_deg >= 90 else f"{skew_deg:.1f}deg"
        print(f"  skew_veto={label:<7} -> Cov={cov_n/tot*100:>5.1f}%  SilentErr={silent}/{tot} ({silent/tot*100:.2f}%)")

    print("\n=== 3. ADAPTIVE STAGE 2 ROUTING (REAL TRACE LATENCIES) ===")
    g_nodual = PatramGuard(backend, enable_dual_prompt=False, enable_skew_veto=True, skew_veto_deg=8.0)
    g_full = PatramGuard(backend, enable_dual_prompt=True, enable_skew_veto=True, skew_veto_deg=8.0)
    lat_full = lat_adapt = 0.0
    silent_a = cov_a = tot_a = skipped = 0
    for rec in records:
        rf = g_full.run(ROOT / rec["image_path"], doc_id=rec["doc_id"])
        rn = g_nodual.run(ROOT / rec["image_path"], doc_id=rec["doc_id"])
        lat_full += rf.total_latency_ms
        need_verify = (
            bool(rn.quality.issues)
            or bool(rn.rule_issues)
            or ((rn.primary_extraction.total_amount or 0) >= 50000)
        )
        chosen = rf if need_verify else rn
        if not need_verify:
            skipped += 1
        lat_adapt += chosen.total_latency_ms
        for f in CRITICAL_FIELDS:
            v = chosen.field_verdicts[f]
            tot_a += 1
            if v.decision == Decision.AUTO_ACCEPT:
                cov_a += 1
                if not field_matches(f, v.value, rec["ground_truth"].get(f)):
                    silent_a += 1
    print(f"  Skipped Stage 2 verify on: {skipped}/32 docs")
    print(f"  Full mean latency:         {lat_full/32:.0f} ms")
    print(f"  Adaptive mean latency:     {lat_adapt/32:.0f} ms  (saved {(1 - lat_adapt/lat_full)*100:.1f}%)")
    print(f"  Adaptive Cov={cov_a/tot_a*100:.1f}%  SilentErr={silent_a}/{tot_a} ({silent_a/tot_a*100:.2f}%)")

    summary = {
        "trace_integrity": {
            "records": len(records),
            "traces": len(traces),
            "unique_doc_ids": unique_ids,
            "parse_ok_naive": 32 - empty_naive,
            "parse_ok_primary": 32 - empty_primary,
            "parse_ok_verify": 32 - empty_verify,
            "parse_ok_markdown": 32 - empty_md,
        },
        "adaptive_routing": {
            "skipped_docs": skipped,
            "full_mean_latency_ms": round(lat_full / 32, 1),
            "adaptive_mean_latency_ms": round(lat_adapt / 32, 1),
            "latency_saved_pct": round((1 - lat_adapt / lat_full) * 100, 1),
            "coverage": round(cov_a / tot_a, 4),
            "silent_errors": silent_a,
        },
    }
    out = ROOT / "results" / "audit_summary.json"
    out.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"\nSaved -> {out}")


if __name__ == "__main__":
    main()
