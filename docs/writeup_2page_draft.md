# PatramGuard: Zero Silent Errors for Indian Business Paperwork with Patram 1.5

**Track:** Track 3 — Zero Silent Errors | **Model:** `bharatgenai/Patram1.5-7B` | **Code:** `github.com/pranaysb/patram-guard` *(make public on submission)* | **Demo Video:** *(≤3 min link)*

## 1. Problem & Impact
Indian SMEs, accountants, and compliance teams process thousands of GST tax invoices, purchase orders, and receipts. When an AI parser makes a **silent error**—misreading a digit in a GSTIN, inventing a total on an occluded scan, or accepting a blank/blurred upload—it causes wrong tax filings, payment disputes, and audit penalties. In finance, an honest **`ABSTAIN_REVIEW`** routed to a human costs seconds; a confident wrong value costs hours and money.

**Goal:** Make Patram 1.5 trustworthy enough for unattended auto-processing on clean documents while refusing to pass unreadable, inconsistent, or uncertain extractions silently.

## 2. Approach: 4-Stage Verification Architecture
Patram 1.5 performs **all document reading**; lightweight deterministic checks and cross-prompt verification decide whether to trust each field:

1. **Stage 0 — Image Quality Gate (OpenCV):** Scores blur (Laplacian variance), contrast, brightness, ink ratio, resolution, and skew. Severe failures (`blank_page`, `heavy_blur`, `low_contrast`) short-circuit to `REJECT_RESCAN` before the VLM can hallucinate.
2. **Stage 1 — Primary OCR 3.0 Extraction (Patram 1.5):** Extracts a typed GST invoice schema in strict JSON with explicit native abstention (`abstained_fields`).
3. **Stage 2 — Independent Dual-Prompt Check & Grounding (Patram 1.5):** Runs a second conservative audit prompt and verifies extracted values appear verbatim in Patram's full-page OCR 3.0 Markdown output.
4. **Stage 3 — Deterministic Domain Invariants (Python):** Official Indian **GSTIN regex + mod-36 check-digit validation**, arithmetic conservation (`sum(line_items) == subtotal`, `subtotal + taxes == total`), Indian GST regime rule (`CGST == SGST`, mutually exclusive with `IGST`), date sanity, and document-type matching (`tax_invoice` vs `purchase_order` / `delivery_challan`).
5. **Stage 4 — Calibrated Trust Scorer & Safety Vetoes:** Combines all 5 signals into a per-field trust score `[0, 1]` and outputs `AUTO_ACCEPT`, `ABSTAIN_REVIEW`, or `REJECT_RESCAN`.

## 3. Evaluation & Reproducibility
- **Safe Data:** 32 deterministic synthetic Indian GST documents (`python3 data/generate_dataset.py --seed 42`), **zero real PII**. Includes clean CGST/SGST and IGST invoices (`clean`, `clean_tricky`) plus 8 failure modes (`heavy_blur`, `low_contrast`, `occluded_total`, `skewed_scan`, `blank_page`, `invalid_gstin`, `math_mismatch`, `wrong_doc_type`).
- **One-Command Reproducibility (CPU, <1s):**
  - Live traces recorded on **Kaggle 2×T4 GPU** (`hf:bharatgenai/Patram1.5-7B`, `transformers==4.57.6`, `float16`) and saved to `results/patram_traces.jsonl`.
  - Any judge reproduces every table and chart on CPU with:
    `python3 scripts/eval.py --backend replay --cache results/patram_traces.jsonl`

### Verified Real `bharatgenai/Patram1.5-7B` Results (n=32 docs, 320 fields)

| System | Coverage | Selective Acc | Silent Error Rate (↓) | Bad-Doc False Accept (↓) | Abstention F1 (↑) | AURC (↓) | Mean Latency |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **A: Naive Patram** | 100.0% | 90.0% | **10.0%** | **100.0%** | 0.0% | 0.182 | 20.6 s |
| **B: Native Abstention** | 87.5% | 97.9% | **1.9%** | **57.1%** | 64.7% | 0.035 | 24.2 s |
| **C: Rules + Quality** | 76.2% | 99.2% | **0.6%** | **0.0%** | 76.2% | 0.022 | 20.2 s |
| **D: PatramGuard (Full)** | **75.9%** | **99.6%** | **0.3%** | **0.0%** | **77.2%** | **0.022** | 31.2 s |

*(See `results/benchmark_plot.png` for the Risk-Coverage curve and leakage comparison.)*

**Key Wins:**
- **32× lower Silent Error Rate** (`10.0% → 0.3%`, only **1** silent error in **320** fields).
- **0.0% Bad-Doc False Accept Rate** — every corrupted/invalid document was caught (`heavy_blur`, `low_contrast`, `blank_page`, `wrong_doc_type` → `REJECT_RESCAN`; `occluded_total`, `invalid_gstin`, `math_mismatch`, `skewed_scan` → `ABSTAIN_REVIEW`), while **14/16** clean invoices auto-accepted cleanly (`11/12 clean`, `3/4 clean_tricky`).
- **98.0% Abstention Recall** and **99.6% Selective Accuracy** with **75.9%** field coverage; AURC dropped **8.3×** vs. Naive (`0.182 → 0.022`).

## 4. Honest Account of Failures & Limitations
- **Single Remaining Field-Level Silent Error (`doc_024_skewed_scan`):** On an `11.5°` rotated scan, Patram 1.5 misread `vendor_name` as `"Veri Precision Tools Pvt Ltd"` instead of `"Kaveri Precision Tools Pvt Ltd"`. Because **all three** passes (primary JSON, audit JSON, and OCR Markdown) made the identical truncation mistake and free-text vendor names have no checksum, the field scored `0.97` trust. *(At the **document** level, `doc_024_skewed_scan` was still routed to `ABSTAIN_REVIEW`.)*
- **Latency Overhead:** Running primary + audit + Markdown passes increases mean latency from `20.2s` (`C`) to `31.2s` (`D`) on 2×T4 FP16 (note Stage 0 short-circuits reduce latency for unreadable docs).
- **Correlated Errors Under Degradation:** Dual-prompt agreement fails when an image defect causes the same systematic misread across prompts—proving deterministic quality/domain checks are indispensable.
- **Language Scope:** Evaluated on English and mixed-English GST headers matching the Patram 1.5 model card; pure regional-script invoices require separate evaluation.

## 5. Next Steps
- Add **automatic deskew preprocessing** in Stage 0 when `|skew_angle| > 5°` and lower trust on free-text fields whenever skew exceeds threshold.
- Add **adaptive Stage 2 routing** (skip dual-prompt on clean low-value invoices passing Stage 3) to cut latency ~40%.
- Benchmark on a public document dataset (checking non-commercial license terms) and ship a lightweight human-in-the-loop review queue showing exact abstention reason codes.
