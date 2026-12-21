"""Record REAL `bharatgenai/Patram1.5-7B` inference traces to JSONL for reproducible replay.

Run this script once on a 20GB+ VRAM GPU (Colab A100/L4, Kaggle, RunPod, etc.):
    python3 scripts/record_patram_traces.py --backend hf --out results/patram_traces.jsonl

Or against a running vLLM server:
    python3 scripts/record_patram_traces.py --backend vllm --vllm-url http://127.0.0.1:8000/v1 --out results/patram_traces.jsonl

Then anyone (including hackathon judges on CPU!) can reproduce every metric in <1s:
    python3 scripts/eval.py --backend replay --cache results/patram_traces.jsonl
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.backends import HuggingFacePatramBackend, PatramBackend, VLLMPatramBackend  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Record real Patram 1.5 inference traces.")
    parser.add_argument("--labels", default=str(ROOT / "data" / "labels.jsonl"))
    parser.add_argument("--backend", choices=["hf", "vllm"], default="hf")
    parser.add_argument("--vllm-url", default="http://127.0.0.1:8000/v1")
    parser.add_argument("--model-id", default="bharatgenai/Patram1.5-7B")
    parser.add_argument("--out", default=str(ROOT / "results" / "patram_traces.jsonl"))
    args = parser.parse_args()

    if args.backend == "hf":
        backend: PatramBackend = HuggingFacePatramBackend(model_id=args.model_id)
    else:
        backend = VLLMPatramBackend(base_url=args.vllm_url, model_id=args.model_id)

    labels_path = Path(args.labels)
    records = [json.loads(line) for line in labels_path.read_text(encoding="utf-8").splitlines() if line.strip()]

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    t_start = time.perf_counter()

    with out_path.open("w", encoding="utf-8") as f:
        for idx, rec in enumerate(records, start=1):
            doc_id = rec["doc_id"]
            img_path = ROOT / rec["image_path"]
            print(f"[{idx}/{len(records)}] Running Patram 1.5 on {doc_id} ...", flush=True)

            naive = backend.extract_naive(img_path, doc_id=doc_id)
            primary = backend.extract_primary(img_path, doc_id=doc_id)
            verify = backend.extract_verify(img_path, doc_id=doc_id)
            markdown = backend.extract_markdown(img_path, doc_id=doc_id)
            primary.raw_markdown = markdown

            row = {
                "doc_id": doc_id,
                "model_id": args.model_id,
                "backend": backend.name,
                "naive": naive.to_dict(),
                "primary": primary.to_dict(),
                "verify": verify.to_dict(),
                "markdown": markdown,
            }
            f.write(json.dumps(row) + "\n")
            f.flush()

    elapsed = time.perf_counter() - t_start
    print(f"\nDone! Recorded {len(records)} traces in {elapsed:.1f}s -> {out_path}")
    print(f"Verify reproducibly on CPU with:\n  python3 scripts/eval.py --backend replay --cache {out_path}")


if __name__ == "__main__":
    main()
