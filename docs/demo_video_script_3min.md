# PatramGuard — 3-Minute Demo Video Script (Target: ~2m 45s)

> **Recording tip:** Just record clean voiceover audio (phone voice memo / QuickTime Audio / `.m4a` or `.mp3`) reading the **"Say"** lines naturally at a calm pace. Drop the audio file into `patram-guard/` and we can assemble the synced 1080p MP4 with all visuals, charts, and transitions!

---

## 0:00 – 0:25 | Scene 1: The Hook & Problem
* **On screen:** Clean title slide → side-by-side clean invoice vs. blurred/corrupted invoice (`doc_019_low_contrast.png`).
* **Say:**
  > "Hi, I'm Pranay. For Track 3 — *Zero Silent Errors* — I built **PatramGuard**, a verification, closed-loop auto-repair, and selective abstention pipeline around BharatGen's **`Patram 1.5-7B`**. In Indian GST paperwork, admitting uncertainty costs a few seconds of human review. Silently accepting a wrong GSTIN or a fabricated invoice total causes wrong tax filings, disputes, and audit penalties."

## 0:25 – 0:55 | Scene 2: Architecture (Patram Reads, Code Verifies)
* **On screen:** Clean 4-stage pipeline diagram (`Stage 0 OpenCV Quality + Auto-Repair` → `Stage 1 Patram 1.5 Primary JSON` → `Stage 2 Patram 1.5 Audit + Markdown Grounding` → `Stage 3 Indian GST Rules` → `Stage 4 Trust Score & Decision`).
* **Say:**
  > "**Patram 1.5 does 100% of the document reading** — zero external OCR. Around it, Stage 0 checks blur, contrast, blank pages, and skew, and triggers targeted OpenCV repair. Stage 1 extracts structured JSON with native abstention. Stage 2 runs an independent audit pass plus OCR Markdown grounding. Stage 3 enforces deterministic Indian GST invariants — regex, official **mod-36 check digit**, tax-regime exclusivity, and arithmetic conservation. Stage 4 routes every field and document to `AUTO_ACCEPT`, `ABSTAIN_REVIEW`, or `REJECT_RESCAN`."

## 0:55 – 1:40 | Scene 3: Real `Patram 1.5` Results & Reproducibility (`GST-32`)
* **On screen:** Terminal running `python3 scripts/eval.py --backend replay --cache results/patram_traces.jsonl` (`<1s`!) → `benchmark_plot.png` → `calibration_plot.png`.
* **Say:**
  > "All of our numbers come from **real `bharatgenai/Patram1.5-7B` inference** run on Kaggle 2×T4 GPUs — **105 evaluated documents across three benchmarks**, fully reproducible on CPU in under a second. On our synthetic **GST-32** suite (320 fields, zero real PII), **Silent Error Rate drops from 10.0% — 32 errors — on naive Patram, to 1.9% with native abstention, 0.3% in v1, and 0.0% — zero out of 320 fields — in PatramGuard v2.** Selective accuracy hits **100%** at **75% coverage**, with **0% bad-document leakage** and a paired bootstrap 95% confidence interval of **10.01 percentage points** `[6.88, 13.44]`."

## 1:40 – 2:20 | Scene 4: What We Actually Discovered (`v3` Hard-48 + Repairs)
* **On screen:** `demo_dashboard.html` **Tab 2 (`v3 Closed-Loop Repair`)**:
  1. `doc_019_low_contrast` **Before → After CLAHE** (`contrast 8.5 → 51.2`, recovered `₹55,365.60`)
  2. `doc_005_clean` **2.5× ROI crop** (`33AAFCC2345L1ZR → 33AAFC2345L1ZR`)
  3. `doc_024_skewed_scan` **Before → After Deskew** (`11.5° → 0.0°`, `Kaveri → Veri`)
  4. **Tab 3 (`Hard-48`)** → `v3_layouts_plot.png`
* **Say:**
  > "Testing **48 harder documents across four distinct layouts** uncovered three real Patram 1.5 behaviors. First, **CLAHE shadow normalization** recovered **2 out of 2** previously unreadable faded scans, boosting contrast from **8.5 to 51.4** and restoring exact GSTINs and totals. Second, Patram dropped a repeated `C` in `AAFCC`, producing a 14-character GSTIN even under a **2.5× zoomed header crop** — proving it's a **decoder limit**, not resolution. Our Stage 3 validator caught **17 out of 17** corrupted and tampered GSTINs across all 80 GST documents. Third, on narrow **thermal receipts**, GSTIN accuracy dropped to **54.5%**, while **2.5× ROI zoom** lifted it to **63.6%**."

## 2:20 – 2:45 | Scene 5: Real-World `SROIE-25` & Close
* **On screen:** Clean summary card (`GST-32: 0.0% SER`, `Hard-48: 17/17 GSTIN catches`, `SROIE-25 CC-BY-4.0: 24/25 exact, 0/25 silent wrong totals`) + `github.com/pranaysb/patram-guard`.
* **Say:**
  > "Finally, we validated on **25 real-world scanned receipts** from **`ICDAR2019-SROIE` (CC-BY-4.0)**: **24 out of 25** exact totals — **96%** — with **zero silent wrong totals**; the lone miss returned `null` and was safely caught. Everything — our 3-tab audit dashboard, live Streamlit review app, synthetic generator, real traces, and 14 passing unit tests — is reproducible in one command. Thank you!"
