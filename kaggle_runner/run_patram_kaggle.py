"""Kaggle 2xT4 GPU Runner for PatramGuard (Real `bharatgenai/Patram1.5-7B`).

Reads `HF_TOKEN` from Kaggle Secrets (`UserSecretsClient`) so no token is ever
committed or logged. Copies code + synthetic benchmark from `/kaggle/input/`,
runs live `bharatgenai/Patram1.5-7B` across both T4 GPUs (32 GB total VRAM),
saves `results/patram_traces.jsonl`, and runs `scripts/eval.py --backend replay`.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path


def run(cmd: list[str], cwd: Path | None = None) -> None:
    print(f"$ {' '.join(cmd)}", flush=True)
    res = subprocess.run(cmd, cwd=str(cwd) if cwd else None, check=True)
    return None


def main() -> None:
    work_dir = Path("/kaggle/working/patram-guard")
    input_dir = Path("/kaggle/input/patram-guard-code")
    if not input_dir.exists():
        # Fallback if Kaggle nests dataset under a different slug
        candidates = list(Path("/kaggle/input").glob("*"))
        raise FileNotFoundError(f"Expected {input_dir}. Found: {candidates}")

    if work_dir.exists():
        shutil.rmtree(work_dir)
    shutil.copytree(input_dir, work_dir)
    print(f"Copied project from {input_dir} -> {work_dir}", flush=True)

    # Check GPUs
    run(["nvidia-smi"])

    # Install pinned deps compatible with Patram 1.5
    run(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "-q",
            "transformers>=4.45.0",
            "accelerate>=0.33.0",
            "einops>=0.8.0",
            "huggingface_hub>=0.24.0",
            "opencv-python-headless>=4.8.0",
        ]
    )

    # Fetch HF_TOKEN securely from Kaggle Secrets
    hf_token = os.environ.get("HF_TOKEN", "")
    if not hf_token:
        try:
            from kaggle_secrets import UserSecretsClient

            hf_token = UserSecretsClient().get_secret("HF_TOKEN")
        except Exception as exc:
            raise RuntimeError(
                "Missing HF_TOKEN Kaggle Secret! Add a secret named 'HF_TOKEN' in Kaggle "
                "(Notebook -> Add-ons -> Secrets) after accepting the license at "
                "https://huggingface.co/bharatgenai/Patram1.5-7B"
            ) from exc

    os.environ["HF_TOKEN"] = hf_token
    os.environ["HUGGING_FACE_HUB_TOKEN"] = hf_token

    # Record REAL Patram 1.5 traces
    traces_path = work_dir / "results" / "patram_traces.jsonl"
    run(
        [
            sys.executable,
            "scripts/record_patram_traces.py",
            "--backend",
            "hf",
            "--model-id",
            "bharatgenai/Patram1.5-7B",
            "--out",
            str(traces_path),
        ],
        cwd=work_dir,
    )

    # Reproduce full benchmark table + Risk-Coverage plot from recorded traces
    run(
        [
            sys.executable,
            "scripts/eval.py",
            "--backend",
            "replay",
            "--cache",
            str(traces_path),
            "--out-dir",
            str(work_dir / "results"),
        ],
        cwd=work_dir,
    )

    # Mirror final outputs to /kaggle/working root for easy `kaggle kernels output` download
    out_root = Path("/kaggle/working")
    for name in ("patram_traces.jsonl", "metrics.json", "report.md", "benchmark_plot.png"):
        src = work_dir / "results" / name
        if src.exists():
            shutil.copy2(src, out_root / name)
            print(f"Exported {out_root / name} ({src.stat().st_size} bytes)", flush=True)


if __name__ == "__main__":
    main()
