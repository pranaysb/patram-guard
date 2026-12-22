# PatramGuard — Zero Silent Errors for Indian Document AI

> **Patram Innovision Hackathon by BharatGen (Track 3: Zero silent errors)**  
> Built around **`bharatgenai/Patram1.5-7B`** (open-weight VLM, OCR 3.0 & native abstention).

When automating invoices, purchase orders, or GST compliance paperwork, **a confident wrong number (silent error) is far worse than admitting uncertainty**. `PatramGuard` wraps Patram 1.5 in a 4-stage verification and selective abstention pipeline so only mathematically consistent, cross-checked, grounded fields are auto-accepted.

---

## Architecture

| Stage | Component | What It Does | Responsibility |
| :--- | :--- | :--- | :--- |
| **0** | `src/quality_gate.py` | Detects blank pages, heavy blur (Laplacian variance), low contrast, resolution & skew. | Deterministic (OpenCV) |
| **1** | `src/prompts.py` + `src/backends.py` | Primary **OCR 3.0 structured JSON** extraction with native `abstained_fields`. | **Patram 1.5** |
| **2** | `src/backends.py` | Independent conservative audit pass (**dual-prompt agreement**) + full-page **OCR Markdown grounding**. | **Patram 1.5** |
| **3** | `src/validators.py` | Real **Indian GSTIN mod-36 checksum**, CGST==SGST XOR IGST tax invariants, `sum(items)==subtotal`, `subtotal+tax==total`, date & doc-type checks. | Deterministic (Python) |
| **4** | `src/pipeline.py` | Calibrated Trust Score + hard safety vetoes → `AUTO_ACCEPT`, `ABSTAIN_REVIEW` (HITL), or `REJECT_RESCAN`. | Policy Engine |

---

## Quickstart (One-Command Reproducible Eval)

```bash
# 1. Generate deterministic 32-doc synthetic GST benchmark (zero real PII)
python3 data/generate_dataset.py --seed 42

# 2. Run unit tests
python3 -m unittest discover -s tests -v

# 3. Run offline dry-run evaluation (verifies pipeline logic on CPU)
python3 scripts/eval.py --backend simulated

# 4. Run LIVE Patram 1.5 on a 20GB+ VRAM GPU & record replayable traces
python3 scripts/record_patram_traces.py --backend hf --out results/patram_traces.jsonl
# (or use notebooks/run_patram_colab.ipynb on Google Colab L4/A100!)

# 5. Replay recorded real Patram 1.5 traces on ANY CPU in <1 second
python3 scripts/eval.py --backend replay --cache results/patram_traces.jsonl
```

---

## Synthetic Benchmark (Safe Data Only — Zero Real PII)

32 deterministic documents (`--seed 42`) covering clean **CGST/SGST** & **IGST** invoices plus targeted failure modes:
- `clean` (12) + `clean_tricky` (4)
- `heavy_blur` (2), `low_contrast` (2), `occluded_total` (2), `skewed_scan` (2), `blank_page` (2)
- `invalid_gstin` (2 — valid format, 1-char mod-36 checksum flip)
- `math_mismatch` (2 — ₹500 arithmetic error in document)
- `wrong_doc_type` (2 — Purchase Order & Delivery Challan)

---

## Verified Real `bharatgenai/Patram1.5-7B` Results

Evaluated on 32 synthetic Indian GST documents (320 fields, zero real PII) using `hf:bharatgenai/Patram1.5-7B` on Kaggle **2×T4 GPU** (`transformers==4.57.6`, `float16`). Reproduce every number locally on CPU in `<1s` with `python3 scripts/eval.py --backend replay --cache results/patram_traces.jsonl`.

| System | Coverage | Selective Acc | Silent Error Rate (↓) | Bad-Doc False Accept (↓) | Abstention F1 (↑) | AURC (↓) | Mean Latency |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **A: Naive Patram** | 100.0% | 90.0% | **10.0%** | **100.0%** | 0.0% | 0.182 | 20.6 s |
| **B: Native Abstention** | 87.5% | 97.9% | **1.9%** | **57.1%** | 64.7% | 0.035 | 24.2 s |
| **C: Rules + Quality** | 76.2% | 99.2% | **0.6%** | **0.0%** | 76.2% | 0.022 | 20.2 s |
| **D: PatramGuard (Full)** | **75.9%** | **99.6%** | **0.3%** | **0.0%** | **77.2%** | **0.022** | 31.2 s |

Outputs written by `scripts/eval.py`:
- `results/patram_traces.jsonl` — recorded real `bharatgenai/Patram1.5-7B` inference traces (159 KB)
- `results/metrics.json` — machine-readable metrics for all 4 baselines/ablations
- `results/report.md` — Markdown comparison table
- `results/benchmark_plot.png` — Silent Error Rate + Risk-Coverage Curve
