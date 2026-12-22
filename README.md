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

# 6. Reproduce parse-health, sensitivity sweep & adaptive routing audit
python3 scripts/audit_traces.py

# 7. Test PatramGuard on ANY unseen document image (for judges!)
python3 scripts/predict.py --image path/to/your_doc.png --backend hf --deskew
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

Evaluated on 32 synthetic Indian GST documents (**320 fields, zero real PII**) using `hf:bharatgenai/Patram1.5-7B` on Kaggle **2×T4 GPU** (`transformers==4.57.6`, `float16`). Reproduce every number locally on CPU in `<1s` with `python3 scripts/eval.py --backend replay --cache results/patram_traces.jsonl`.

| System | Cov | SelAcc | Silent Err (↓) | BadFAR (↓) | Clean Accept (↑) | AbsF1 (↑) | AURC (↓) | ECE (↓) | Brier (↓) | ms |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **A: Naive Patram** | 100.0% | 90.0% | **10.0% (32)** | **100.0%** | 100.0% | 0.0% | 0.182 | 0.100 | 0.100 | 20,556 |
| **B: Native Abstention** | 87.5% | 97.9% | **1.9% (6)** | **57.1%** | 100.0% | 64.7% | 0.035 | 0.113 | 0.070 | 24,159 |
| **C: Rules + Quality** | 76.2% | 99.2% | **0.6% (2)** | **0.0%** | 87.5% | 76.2% | 0.022 | 0.069 | 0.073 | 20,240 |
| **D: PatramGuard v1** | 75.9% | 99.6% | **0.3% (1)** | **0.0%** | 87.5% | **77.2%** | **0.022** | **0.063** | **0.070** | 31,163 |
| **E: PatramGuard v2** | **75.0%** | **100.0%** | **0.0% (0)** | **0.0%** | 87.5% | 76.9% | **0.022** | 0.067 | **0.070** | 31,163 |

- **Paired Bootstrap 95% CI (SER reduction, E vs A):** **10.01 pp** (`[6.88, 13.44]` pp, 2,000 resamples).
- **v3 Hard-48 4-Layout Generalization & Closed-Loop Repair** (`python3 scripts/eval_v3.py`, total **80 real `Patram1.5-7B` docs**):
  - **CLAHE + shadow normalization:** recovered **2 / 2 (`100%`)** previously unreadable faded scans (`contrast 8.5 → 51.4`, exact GSTIN + total).
  - **2.5× header ROI zoom:** **0 / 4** recovery on `AAFCC → AAFC` (proving a decoder/tokenizer limit, not resolution); **thermal receipts** jumped **`54.5% → 63.6%`**.
  - **Auto-deskew:** recovered skewed GSTINs **`3/4 → 4/4` (`100%`)** across all 4 layouts; frame-clipped vendor letters remained unrecoverable (**`0/2`**), confirming the skew veto is essential.
  - **Stage 3 GSTIN validator across all 80 docs:** caught **11 / 11 OCR errors (`100%`)** and **6 / 6 tampered GSTINs (`100%`)**.
- **Public Real-World Benchmark — `SROIE-25` (`jsdnrs/ICDAR2019-SROIE`, `CC-BY-4.0`):** **`24 / 25 (96.0%)`** exact total accuracy (raw & auto-repaired), **`0 / 25 (0.0%)` silent wrong totals** (the single miss `idx=17` returned `null`, caught by abstention), and `9 / 25` triggered Stage 0 repair with zero regressions. **Combined: 105 real `bharatgenai/Patram1.5-7B` evaluated documents!**
- **Interactive Judge Demo:** Open `results/demo_dashboard.html` in any browser (generated by `python3 scripts/build_demo.py`).
- **Outputs:**
  - `results/patram_traces.jsonl` — recorded real `bharatgenai/Patram1.5-7B` inference traces (159 KB)
  - `results/metrics.json` — machine-readable metrics + bootstrap CIs
  - `results/report.md` — Markdown comparison table
  - `results/benchmark_plot.png` — Silent Error Rate + Risk-Coverage Curve
  - `results/calibration_plot.png` — 10-bin Reliability Diagram
  - `docs/PatramGuard_Writeup.pdf` — polished **exact 2-page** submission PDF
  - `docs/writeup_2page_draft.md` & `docs/demo_video_script_3min.md`
