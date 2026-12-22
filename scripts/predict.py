"""Single-document CLI for testing PatramGuard on UNSEEN judge documents.

Usage:
    # Live Patram 1.5 via Hugging Face (20GB+ GPU):
    python3 scripts/predict.py --image path/to/invoice.png --backend hf --deskew

    # Live Patram 1.5 via vLLM endpoint:
    python3 scripts/predict.py --image path/to/invoice.png --backend vllm --vllm-url http://127.0.0.1:8000/v1

    # Replay one of the cached synthetic benchmark docs on CPU:
    python3 scripts/predict.py --image data/images/doc_024_skewed_scan.png --doc-id doc_024_skewed_scan --backend replay
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.backends import HuggingFacePatramBackend, PatramBackend, ReplayBackend, VLLMPatramBackend  # noqa: E402
from src.pipeline import PatramGuard  # noqa: E402
from src.preprocess import deskew_image  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Run PatramGuard on a single unseen document image.")
    parser.add_argument("--image", required=True, help="Path to document image (PNG/JPG)")
    parser.add_argument("--doc-id", default="", help="Optional doc_id (required for --backend replay)")
    parser.add_argument("--backend", choices=["hf", "vllm", "replay"], default="hf")
    parser.add_argument("--cache", default=str(ROOT / "results" / "patram_traces.jsonl"))
    parser.add_argument("--vllm-url", default="http://127.0.0.1:8000/v1")
    parser.add_argument("--model-id", default="bharatgenai/Patram1.5-7B")
    parser.add_argument("--expected-doc-type", default="tax_invoice")
    parser.add_argument("--deskew", action="store_true", help="Auto-deskew rotated scans before inference")
    parser.add_argument("--json-out", default="", help="Optional path to save full JSON audit report")
    args = parser.parse_args()

    img_path = Path(args.image)
    if not img_path.exists():
        raise FileNotFoundError(f"Image not found: {img_path}")

    doc_id = args.doc_id or img_path.stem
    if args.backend == "hf":
        backend: PatramBackend = HuggingFacePatramBackend(model_id=args.model_id)
    elif args.backend == "vllm":
        backend = VLLMPatramBackend(base_url=args.vllm_url, model_id=args.model_id)
    else:
        backend = ReplayBackend(args.cache)

    guard = PatramGuard(backend, expected_doc_type=args.expected_doc_type, enable_skew_veto=True, skew_veto_deg=8.0)

    if args.deskew and args.backend != "replay":
        with tempfile.TemporaryDirectory() as tmp:
            deskewed = Path(tmp) / f"deskewed_{img_path.name}"
            _, applied = deskew_image(img_path, deskewed)
            print(f"[Stage 0 Deskew] applied angle: {applied:.2f} deg")
            report = guard.run(deskewed, doc_id=doc_id)
    else:
        report = guard.run(img_path, doc_id=doc_id)

    print(f"\n=== PatramGuard Audit: {doc_id} ===")
    print(f"Document Decision: {report.doc_decision.value}  (trust={report.doc_trust_score:.3f})")
    print(
        f"Stage 0 Quality:   passed={report.quality.passed} score={report.quality.quality_score:.2f} "
        f"blur={report.quality.blur_score} skew={report.quality.skew_angle_deg}deg"
    )
    if report.rule_issues:
        print(f"Stage 3 Issues:    {report.rule_issues}")
    print("\nField Verdicts:")
    for fname, v in report.field_verdicts.items():
        reasons = ", ".join(v.reasons) if v.reasons else "-"
        print(f"  {fname:<16} {v.decision.value:<15} trust={v.trust_score:.2f}  val={v.value!r}  reasons={reasons}")

    if args.json_out:
        out = Path(args.json_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report.to_dict(), indent=2) + "\n", encoding="utf-8")
        print(f"\nSaved JSON report -> {out}")


if __name__ == "__main__":
    main()
