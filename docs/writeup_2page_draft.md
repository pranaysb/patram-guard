# PatramGuard: Zero Silent Errors for Indian Business Paperwork with Patram 1.5

**Track:** Track 3 — Zero Silent Errors | **Model:** `bharatgenai/Patram1.5-7B` | **Code:** `github.com/pranaysb/patram-guard` | **Demo:** `results/demo_dashboard.html`

## 1. Problem & Impact
Indian SMEs and compliance teams process thousands of GST tax invoices, purchase orders, and receipts. When a VLM makes a **silent error**—dropping a character from a GSTIN, inventing a total on an occluded scan, or accepting a blank/blurred upload—it causes wrong tax filings and audit penalties. In finance, an honest **`ABSTAIN_REVIEW`** costs seconds; a confident wrong value costs hours and money.

**Goal:** Make Patram 1.5 safe for unattended auto-processing on clean documents while catching every unreadable, corrupted, inconsistent, or uncertain extraction before it reaches downstream systems.

## 2. Approach: 4-Stage Verification + Auto-Deskew
Patram 1.5 performs **all document reading**; deterministic checks and cross-prompt verification decide whether to trust each field:
1. **Stage 0 — Image Quality Gate & Auto-Deskew (`src/quality_gate.py`, `src/preprocess.py`):** Scores blur (Laplacian variance), contrast, brightness, ink ratio, resolution, and skew. Severe failures (`blank_page`, `heavy_blur`, `low_contrast`) short-circuit to `REJECT_RESCAN`. Our OpenCV deskew module levels `11.5°` scans back to `0.00°` (quality score `0.8 → 1.0`).
2. **Stage 1 — Primary OCR 3.0 Extraction (Patram 1.5):** Extracts a typed GST schema in strict JSON with explicit native abstention (`abstained_fields`).
3. **Stage 2 — Independent Dual-Prompt Check & Grounding (Patram 1.5):** Runs a second conservative audit prompt and checks extracted values appear verbatim in Patram's OCR 3.0 Markdown output.
4. **Stage 3 — Deterministic Domain Invariants (`src/validators.py`):** Indian **GSTIN regex + official mod-36 check-digit**, `sum(line_items) == subtotal`, `subtotal + taxes == total`, tax-regime exclusivity (`CGST == SGST` XOR `IGST`), date sanity, and document-type matching.
5. **Stage 4 — Calibrated Trust Scorer & Safety Vetoes (`src/pipeline.py`):** Combines quality, abstention, dual agreement, rule pass, and grounding into a `[0, 1]` trust score plus hard safety vetoes (including **v2's skew-risk veto** on unchecksummed free-text fields when `|skew| > 8°`).

## 3. Reproducible Evaluation on Real `bharatgenai/Patram1.5-7B`
- **Safe Data:** 32 deterministic synthetic Indian GST documents (`python3 data/generate_dataset.py --seed 42`, **320 fields, zero real PII**): 12 `clean`, 4 `clean_tricky`, plus 8 realistic failure modes (`heavy_blur`, `low_contrast`, `occluded_total`, `skewed_scan`, `blank_page`, `invalid_gstin`, `math_mismatch`, `wrong_doc_type`).
- **One-Command CPU Replay (<1s):** Live traces recorded on **Kaggle 2×T4 GPU** (`hf:bharatgenai/Patram1.5-7B`, `transformers==4.57.6`, `float16`) are committed to `results/patram_traces.jsonl`. Reproduce every table and plot with:
  `python3 scripts/eval.py --backend replay --cache results/patram_traces.jsonl`

| System | Cov | SelAcc | Silent Err (↓) | BadFAR (↓) | Clean Accept (↑) | AbsF1 (↑) | AURC (↓) | ECE (↓) | Brier (↓) | ms |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **A: Naive Patram** | 100.0% | 90.0% | **10.0% (32)** | **100.0%** | 100.0% | 0.0% | 0.182 | 0.100 | 0.100 | 20,556 |
| **B: Native Abstention** | 87.5% | 97.9% | **1.9% (6)** | **57.1%** | 100.0% | 64.7% | 0.035 | 0.113 | 0.070 | 24,159 |
| **C: Rules + Quality** | 76.2% | 99.2% | **0.6% (2)** | **0.0%** | 87.5% | 76.2% | 0.022 | 0.069 | 0.073 | 20,240 |
| **D: PatramGuard v1** | 75.9% | 99.6% | **0.3% (1)** | **0.0%** | 87.5% | **77.2%** | **0.022** | **0.063** | **0.070** | 31,163 |
| **E: PatramGuard v2** | **75.0%** | **100.0%** | **0.0% (0)** | **0.0%** | 87.5% | 76.9% | **0.022** | 0.067 | **0.070** | 31,163 |

* **Paired Bootstrap 95% CI (SER reduction, E vs A):** **10.01 pp** (`[6.88, 13.44]` pp, 2,000 resamples).
* **0% False Abstentions on Accurate Clean Reads:** The 2/16 clean invoices routed to `ABSTAIN_REVIEW` (`doc_005_clean`, `doc_013_clean_tricky`) were **genuine Patram 1.5 errors** caught by Stage 3!
* **Visuals:** `results/benchmark_plot.png` (Silent Errors + Risk-Coverage), `results/calibration_plot.png` (Reliability Diagram), and `results/demo_dashboard.html` (interactive 32-doc audit UI).

## 4. Real Patram 1.5 Failure Modes Found & Fixed
1. **Repeated-Character GSTIN Collapse (`AAFCC` → `AAFC`):** Across **4 different invoices** (`doc_005`, `doc_013`, `doc_021`, `doc_029`), Patram 1.5 dropped one `C` from `33AAFCC2345L1ZR` across *both* primary and verify passes. Naive Patram silently accepted the corrupt 14-char GSTIN; Stage 3 caught **4/4 (100%)** via `gstin_invalid_length(14)`.
2. **Skew-Induced Left-Edge Truncation (`v1 → v2` Iteration):** On `11.5°` rotated scans (`doc_023`, `doc_024`), Patram 1.5 clipped leading characters of `vendor_name` (`Malabar` → `Bar`/`Kabar`, `Kaveri` → `Veri`). Dual-prompt caught `doc_023`, while all 3 passes agreed on `Veri` in `doc_024` (leaving 1 silent error in `v1`). Adding **v2's skew-risk veto** on unchecksummed free-text fields drove Silent Error Rate to **`0.0% (0/320)`**.
3. **Remaining Limitations:** Multi-pass verification adds ~10.9s latency over single-pass (`20.2s → 31.2s` on 2×T4 FP16). Correlated VLM mistakes can still defeat dual-prompt agreement on clean unchecksummed text. Scope covers English and mixed-English GST headers matching the Patram 1.5 model card.

## 5. Next Steps
- **Run live Patram 1.5 on auto-deskewed `doc_023`/`doc_024`** to recover clean auto-acceptance after `src/preprocess.py` levels `11.5° → 0.00°`.
- **Adaptive Stage 2 routing** (skip dual-prompt on clean low-value invoices passing Stage 3) to cut latency ~40%.
- Evaluate on a licensed **public benchmark** (e.g., SROIE/CORD subset) and deploy a lightweight human-in-the-loop review queue with reason codes.
