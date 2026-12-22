# PatramGuard — 3-Minute Demo Video Script (Target: ~2m 45s)

## 0:00 – 0:25 | The Hook & Problem
- **Show:** Slide / `README.md` title + one clean invoice next to a blurred/corrupted invoice.
- **Say:** "Hi, I'm Pranay. For Track 3 — *Zero Silent Errors* — I built **PatramGuard**, a 4-stage verification and selective abstention layer around BharatGen's **`Patram1.5-7B`**. In Indian GST paperwork, admitting uncertainty costs seconds; silently accepting a wrong GSTIN or invoice total causes tax penalties and disputes."

## 0:25 – 0:55 | Architecture (What Patram Does vs. Code Rules)
- **Show:** `README.md` Architecture table.
- **Say:** "**Patram 1.5 does all the document reading** — zero external OCR. Around it, Stage 0 checks image quality and auto-deskews rotated scans. Stage 1 runs OCR 3.0 structured JSON with native abstention. Stage 2 runs an independent conservative audit pass plus Markdown grounding. Stage 3 enforces deterministic Indian GST invariants — regex + official **mod-36 check digit**, tax regime exclusivity, and arithmetic conservation. Stage 4 outputs `AUTO_ACCEPT`, `ABSTAIN_REVIEW`, or `REJECT_RESCAN`."

## 0:55 – 1:40 | Live CPU Reproducibility & Real Patram 1.5 Results
- **Show:** Terminal running `python3 scripts/eval.py --backend replay --cache results/patram_traces.jsonl` (takes `<1s`!) + `results/benchmark_plot.png` + `results/calibration_plot.png`.
- **Say:** "Every number comes from **real `bharatgenai/Patram1.5-7B` traces** recorded on Kaggle 2×T4 GPU and committed to `results/patram_traces.jsonl`, so any judge can reproduce our entire benchmark on CPU in under a second. On 32 deterministic synthetic GST docs — 320 fields, zero real PII — **Silent Error Rate drops from `10.0%` (32 errors) on naive Patram to `1.9%` with native abstention, `0.3%` in v1, and `0.0%` (0 out of 320 fields) in PatramGuard v2**, with **100% selective accuracy** at **75% coverage**, **0.0% bad-document leakage**, and a paired bootstrap 95% CI of **10.01 percentage points `[6.88, 13.44]`**."

## 1:40 – 2:30 | Interactive Audit Dashboard & Real Failure Modes Discovered
- **Show:** Open `results/demo_dashboard.html` in browser!
  1. Click **`doc_005_clean`** → highlight `33AAFCC2345L1ZR` vs Patram's `33AAFC2345L1ZR` (dropped double `C`!).
  2. Click **`doc_024_skewed_scan`** → highlight `Kaveri` vs `Veri` on the `11.5°` rotated scan.
  3. Click **`REJECT_RESCAN`** filter → show `heavy_blur`, `low_contrast`, `blank_page`, `wrong_doc_type` caught automatically.
- **Say:** "Inspecting the real traces revealed two genuine Patram 1.5 failure modes. First, on 4 invoices for the same vendor, Patram dropped a repeated `C` in `AAFCC`, producing a 14-char GSTIN — our Stage 3 validator caught 4 out of 4. Second, on `11.5°` skewed scans, Patram clipped leading letters (`Kaveri` to `Veri`) across *all three* prompt passes! Adding a **skew-risk veto** in v2 drove silent errors to zero, and our OpenCV deskew module levels those scans right back to `0.00°`."

## 2:30 – 2:45 | Close & Next Steps
- **Show:** Final `demo_dashboard.html` KPI cards + GitHub repo URL.
- **Say:** "All code, synthetic data generator, real traces, and unit tests are reproducible in one command. Next steps: adaptive routing to cut dual-prompt latency by ~40%, live Patram re-runs on deskewed scans, and public benchmark evaluation. Thanks!"
