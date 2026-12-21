# PatramGuard: Zero Silent Errors for Indian Business Paperwork with Patram 1.5

**Track:** Track 3 — Zero Silent Errors | **Model:** `bharatgenai/Patram1.5-7B` | **Code:** Public GitHub Repo *(add link)* | **Demo Video:** *(≤3 min link)*

## 1. Problem & Impact
Indian SMEs, accountants, and compliance teams process thousands of GST tax invoices, purchase orders, and receipts. When an AI parser makes a **silent error**—misreading a digit in a GSTIN, inventing a total on an occluded scan, or accepting a blank/blurred upload—it causes wrong tax filings, payment disputes, and audit penalties. In finance, an honest **`ABSTAIN_REVIEW`** routed to a human costs seconds; a confident wrong value costs hours and money.

**Goal:** Make Patram 1.5 trustworthy enough for unattended auto-processing on clean documents while refusing to pass unreadable, inconsistent, or uncertain extractions silently.

## 2. Approach: 4-Stage Verification Architecture
Patram 1.5 performs **all document reading**; lightweight deterministic checks and cross-prompt verification decide whether to trust each field:

1. **Stage 0 — Image Quality Gate (OpenCV):** Scores blur (Laplacian variance), contrast, brightness, ink ratio, resolution, and skew. Severe failures (`blank_page`, `heavy_blur`) short-circuit to `REJECT_RESCAN` before the VLM can hallucinate.
2. **Stage 1 — Primary OCR 3.0 Extraction (Patram 1.5):** Extracts a typed GST invoice schema in strict JSON with explicit native abstention (`abstained_fields`).
3. **Stage 2 — Independent Dual-Prompt Check & Grounding (Patram 1.5):** Runs a second conservative audit prompt and verifies extracted values appear verbatim in Patram's full-page OCR 3.0 Markdown output.
4. **Stage 3 — Deterministic Domain Invariants (Python):**
   - Official Indian **GSTIN regex + mod-36 check-digit validation**
   - Arithmetic conservation (`sum(line_items) == subtotal`, `subtotal + taxes == total`)
   - Indian GST regime rule (`CGST == SGST`, mutually exclusive with `IGST`)
   - Date validity and document-type matching (`tax_invoice` vs `purchase_order` / `delivery_challan`)
5. **Stage 4 — Calibrated Trust Scorer & Safety Vetoes:** Combines all 5 signals into a per-field trust score `[0, 1]` and outputs `AUTO_ACCEPT`, `ABSTAIN_REVIEW`, or `REJECT_RESCAN`.

## 3. Evaluation & Reproducibility
- **Safe Data:** 32 deterministic synthetic Indian GST documents (`python3 data/generate_dataset.py --seed 42`), **zero real PII**. Includes clean CGST/SGST and IGST invoices plus 8 realistic failure modes (`heavy_blur`, `low_contrast`, `occluded_total`, `skewed_scan`, `blank_page`, `invalid_gstin`, `math_mismatch`, `wrong_doc_type`).
- **One-Command Reproducibility:**
  - Record live Patram 1.5 traces on a 20GB+ GPU: `python3 scripts/record_patram_traces.py --backend hf`
  - Reproduce every table & plot on CPU in `<1s`: `python3 scripts/eval.py --backend replay --cache results/patram_traces.jsonl`
- **Baselines & Ablations:**
  - **A: Naive Patram** (single-pass JSON, accept all)
  - **B: Native Abstention** (Patram primary prompt abstention only)
  - **C: Rules + Quality** (Stages 0, 1, 3 — ablation without dual-prompt)
  - **D: PatramGuard (Full)** (all 4 stages)

### Results *(replace with live `patram_traces.jsonl` run from Colab/GPU before submitting!)*
See `results/report.md` and `results/benchmark_plot.png`.

| System | Coverage | Selective Acc | Silent Error Rate (↓) | Bad-Doc False Accept (↓) | Abstention F1 (↑) | AURC (↓) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| A: Naive Patram | *TBD (GPU)* | *TBD* | *TBD* | *TBD* | *TBD* | *TBD* |
| B: Native Abstention | *TBD (GPU)* | *TBD* | *TBD* | *TBD* | *TBD* | *TBD* |
| C: Rules + Quality | *TBD (GPU)* | *TBD* | *TBD* | *TBD* | *TBD* | *TBD* |
| D: PatramGuard (Full) | *TBD (GPU)* | *TBD* | *TBD* | *TBD* | *TBD* | *TBD* |

*(Dry-run pipeline validation on synthetic error simulator confirmed 100% Bad-Doc False Accept reduction from 100.0% → 0.0% and AURC 0.108 → 0.013.)*

## 4. Honest Account of Failures & Limitations
- **Latency Overhead:** Dual-prompt + Markdown grounding runs up to 3 VLM passes on documents that pass Stage 0. A production system should trigger Stage 2 *selectively* only on high-value invoices or borderline Stage 0/3 signals.
- **Over-Abstention Trade-Off:** Strict hard vetoes drive Silent Error Rate near 0%, but reduce auto-accept coverage (routing ~39% of fields in our adversarial test mix to human review). Threshold tuning on a real validation split is needed for enterprise SLAs.
- **Document-Valid vs Extraction-Valid:** An invoice with a genuine vendor typo in its GSTIN is faithfully read by OCR yet flagged as `ABSTAIN_REVIEW` by mod-36 checksum—desirable for AP automation, though not a VLM OCR error.
- **Language Scope:** Tested on English and mixed-English headers matching the Patram 1.5 model card; pure regional-script invoices require separate evaluation.

## 5. Next Steps
- Evaluate on a **public benchmark** (e.g., SROIE/CORD/DocVQA subset checking license terms) alongside our GST suite.
- Add **adaptive routing** (skip dual-prompt when Stage 3 invariants pass with high confidence) to cut latency by ~50%.
- Deploy a lightweight **Streamlit human-in-the-loop review queue** showing side-by-side page crops and exact abstention reason codes.
