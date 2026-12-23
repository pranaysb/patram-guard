"""Build the polished 1080p Demo Video (`docs/PatramGuard_Demo_Video.mp4`).

1. Renders 8 crisp 1920x1080 slides using Google Chrome headless + real repo visuals
   (`benchmark_plot.png`, `calibration_plot.png`, `v3_layouts_plot.png`, before/after
   CLAHE images, 2.5x ROI crop, real invoices).
2. Syncs every slide cleanly to Pranay's recorded voiceover pauses via `ffmpeg`
   with H.264 (`yuv420p`) + AAC 192k for universal YouTube / Loom / browser playback.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
AUDIO = ROOT / "WhatsApp Audio 2026-12-23 at 6.35.04 PM.mp4"
SLIDES_DIR = Path("/tmp/pg_video_slides")
OUT_MP4 = ROOT / "docs" / "PatramGuard_Demo_Video.mp4"

BASE_CSS = """
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    width: 1920px; height: 1080px; overflow: hidden;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    background: radial-gradient(circle at 18% 18%, #162447 0%, #0b1020 62%, #070b16 100%);
    color: #eef2ff; padding: 58px 72px; display: flex; flex-direction: column;
  }
  .tag { display: inline-block; font-size: 18px; font-weight: 700; letter-spacing: 0.08em; text-transform: uppercase;
         color: #34d399; background: rgba(16,185,129,0.14); border: 1px solid rgba(16,185,129,0.38);
         padding: 8px 18px; border-radius: 999px; margin-bottom: 18px; width: fit-content; }
  h1 { font-size: 62px; line-height: 1.08; letter-spacing: -0.025em; margin-bottom: 16px; }
  h2 { font-size: 44px; line-height: 1.12; letter-spacing: -0.02em; margin-bottom: 12px; }
  .sub { font-size: 27px; color: #9aa7c7; line-height: 1.4; max-width: 1500px; }
  .card { background: rgba(18,26,48,0.92); border: 1px solid #26365e; border-radius: 20px; padding: 28px; }
  .green { color: #34d399; } .amber { color: #fbbf24; } .red { color: #f87171; } .blue { color: #38bdf8; }
  .footer { margin-top: auto; display: flex; justify-content: space-between; font-size: 18px; color: #64748b; border-top: 1px solid #1f2d4f; padding-top: 16px; }
  code { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; background: #172342; padding: 3px 9px; border-radius: 7px; color: #7dd3fc; font-size: 0.92em; }
"""


def wrap(inner: str, footer_left: str = "PatramGuard · Track 3: Zero Silent Errors", footer_right: str = "bharatgenai/Patram1.5-7B · 105 Evaluated Docs") -> str:
    return f"""<!doctype html><html><head><meta charset="utf-8"/><style>{BASE_CSS}</style></head><body>
{inner}
<div class="footer"><span>{footer_left}</span><span>{footer_right}</span></div>
</body></html>"""


def build_slides() -> list[tuple[Path, float]]:
    SLIDES_DIR.mkdir(parents=True, exist_ok=True)
    r = str(ROOT)

    slides_html: list[tuple[str, str, float]] = [
        # 1. Title & Hook (0.0 -> 9.3s)
        ("s1_title", wrap(f"""
          <div style="flex:1;display:flex;flex-direction:column;justify-content:center;gap:14px;">
            <div class="tag">Patram Innovision Hackathon &middot; Track 3: Zero Silent Errors</div>
            <h1 style="font-size:88px;">PatramGuard</h1>
            <div class="sub" style="font-size:34px;color:#cbd5e1;max-width:1300px;">
              Verification, Closed-Loop Auto-Repair &amp; Selective Abstention<br/>
              around <span class="blue" style="font-weight:700;">BharatGen Patram 1.5-7B</span>
            </div>
            <div style="display:flex;gap:22px;margin-top:34px;">
              <div class="card" style="padding:22px 34px;"><div style="font-size:48px;font-weight:800;" class="green">0.0%</div><div style="color:#9aa7c7;font-size:19px;">Silent Error Rate (GST-32)</div></div>
              <div class="card" style="padding:22px 34px;"><div style="font-size:48px;font-weight:800;" class="blue">105</div><div style="color:#9aa7c7;font-size:19px;">Real Patram 1.5 Docs</div></div>
              <div class="card" style="padding:22px 34px;"><div style="font-size:48px;font-weight:800;" class="green">17 / 17</div><div style="color:#9aa7c7;font-size:19px;">GSTIN Errors Caught</div></div>
              <div class="card" style="padding:22px 34px;"><div style="font-size:48px;font-weight:800;" class="amber">24 / 25</div><div style="color:#9aa7c7;font-size:19px;">Real SROIE Receipts (0% silent err)</div></div>
            </div>
          </div>
        """), 9.3),

        # 2. Problem (9.3 -> 19.0s)
        ("s2_problem", wrap(f"""
          <div class="tag">The Problem</div>
          <h2>Silent errors are far costlier than admitting uncertainty</h2>
          <div class="sub" style="margin-bottom:26px;">In Indian GST paperwork, a human review costs <span class="green">seconds</span>. A silent wrong GSTIN or fabricated total causes <span class="red">wrong filings &amp; tax penalties</span>.</div>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:34px;flex:1;align-items:center;">
            <div class="card" style="text-align:center;padding:18px;">
              <img src="file://{r}/data/images/doc_001_clean.png" style="height:560px;border-radius:10px;background:#fff;"/>
              <div style="margin-top:12px;font-size:22px;font-weight:700;" class="green">Clean Invoice &rarr; AUTO_ACCEPT</div>
            </div>
            <div class="card" style="text-align:center;padding:18px;">
              <img src="file://{r}/data/images/doc_019_low_contrast.png" style="height:560px;border-radius:10px;background:#fff;"/>
              <div style="margin-top:12px;font-size:22px;font-weight:700;" class="amber">Faded / Corrupted &rarr; REPAIR or ABSTAIN</div>
            </div>
          </div>
        """), 9.7),

        # 3. 4-Stage Architecture (19.0 -> 45.6s)
        ("s3_arch", wrap("""
          <div class="tag">Architecture &middot; Patram Reads, Code Verifies</div>
          <h2>Patram 1.5 does 100% of document reading &mdash; zero external OCR</h2>
          <div class="sub" style="margin-bottom:32px;">Every stage separates VLM perception from deterministic verification &amp; policy routing:</div>
          <div style="display:grid;grid-template-columns:repeat(5,1fr);gap:20px;margin-top:18px;flex:1;align-items:stretch;">
            <div class="card" style="border-top:5px solid #38bdf8;display:flex;flex-direction:column;gap:14px;">
              <div style="font-size:18px;color:#38bdf8;font-weight:800;">STAGE 0</div>
              <div style="font-size:28px;font-weight:700;">Quality Gate &amp; Repair</div>
              <div style="font-size:20px;color:#9aa7c7;line-height:1.45;">OpenCV checks blur, contrast, blank pages &amp; skew. Runs CLAHE &amp; auto-deskew before VLM reads.</div>
            </div>
            <div class="card" style="border-top:5px solid #34d399;display:flex;flex-direction:column;gap:14px;">
              <div style="font-size:18px;color:#34d399;font-weight:800;">STAGE 1 &middot; PATRAM</div>
              <div style="font-size:28px;font-weight:700;">OCR 3.0 JSON</div>
              <div style="font-size:20px;color:#9aa7c7;line-height:1.45;">Primary structured extraction with explicit native <code>abstained_fields</code>. 100% parse success.</div>
            </div>
            <div class="card" style="border-top:5px solid #34d399;display:flex;flex-direction:column;gap:14px;">
              <div style="font-size:18px;color:#34d399;font-weight:800;">STAGE 2 &middot; PATRAM</div>
              <div style="font-size:28px;font-weight:700;">Audit + Grounding</div>
              <div style="font-size:20px;color:#9aa7c7;line-height:1.45;">Independent second audit prompt + OCR Markdown grounding check. Adaptive skip saves 16.3% latency.</div>
            </div>
            <div class="card" style="border-top:5px solid #fbbf24;display:flex;flex-direction:column;gap:14px;">
              <div style="font-size:18px;color:#fbbf24;font-weight:800;">STAGE 3 &middot; RULES</div>
              <div style="font-size:28px;font-weight:700;">GST Invariants</div>
              <div style="font-size:20px;color:#9aa7c7;line-height:1.45;">Mod-36 GSTIN check digit, <code>CGST==SGST XOR IGST</code>, line-item &amp; total math conservation.</div>
            </div>
            <div class="card" style="border-top:5px solid #f472b6;display:flex;flex-direction:column;gap:14px;">
              <div style="font-size:18px;color:#f472b6;font-weight:800;">STAGE 4 &middot; POLICY</div>
              <div style="font-size:28px;font-weight:700;">Trust Decision</div>
              <div style="font-size:20px;color:#cbd5e1;line-height:1.6;">
                <span class="green">&#9679; AUTO_ACCEPT</span><br/>
                <span class="amber">&#9679; ABSTAIN_REVIEW</span><br/>
                <span class="red">&#9679; REJECT_RESCAN</span>
              </div>
            </div>
          </div>
          <div class="card" style="margin-top:24px;padding:18px 28px;font-size:21px;color:#cbd5e1;display:flex;justify-content:space-between;">
            <span>One-command CPU replay: <code>python3 scripts/eval.py --backend replay --cache results/patram_traces.jsonl</code></span>
            <span class="green" style="font-weight:700;">&lt; 1 second &middot; 14 / 14 tests passing</span>
          </div>
        """), 26.6),

        # 4. Real GST-32 Results & Plots (45.6 -> 83.2s)
        ("s4_gst32", wrap(f"""
          <div class="tag">Real bharatgenai/Patram1.5-7B Results &middot; Kaggle 2&times;T4 GPU</div>
          <h2>GST-32 Benchmark: Silent Error Rate <span class="red">10.0%</span> &rarr; <span class="green">0.0%</span> (0 / 320 fields)</h2>
          <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:16px;margin:14px 0 20px;">
            <div class="card" style="padding:18px 24px;"><div style="font-size:42px;font-weight:800;" class="green">0.0%</div><div style="font-size:18px;color:#9aa7c7;">Silent Error Rate (was 10.0%, 32 errs)</div></div>
            <div class="card" style="padding:18px 24px;"><div style="font-size:42px;font-weight:800;" class="green">100.0%</div><div style="font-size:18px;color:#9aa7c7;">Selective Accuracy @ 75.0% Coverage</div></div>
            <div class="card" style="padding:18px 24px;"><div style="font-size:42px;font-weight:800;" class="green">0.0%</div><div style="font-size:18px;color:#9aa7c7;">Bad-Doc Leakage (was 100% naive)</div></div>
            <div class="card" style="padding:18px 24px;"><div style="font-size:42px;font-weight:800;" class="blue">10.01 pp</div><div style="font-size:18px;color:#9aa7c7;">Bootstrap 95% CI [6.88, 13.44]</div></div>
          </div>
          <div style="display:grid;grid-template-columns:1.72fr 1fr;gap:22px;flex:1;align-items:center;">
            <img src="file://{r}/results/benchmark_plot.png" style="width:100%;max-height:530px;object-fit:contain;background:#fff;border-radius:14px;padding:8px;"/>
            <img src="file://{r}/results/calibration_plot.png" style="width:100%;max-height:530px;object-fit:contain;background:#fff;border-radius:14px;padding:8px;"/>
          </div>
        """), 37.6),

        # 5. Closed-Loop CLAHE Recovery (83.2 -> 95.2s)
        ("s5_clahe", wrap(f"""
          <div class="tag">v3 Discovery 1 &middot; Closed-Loop Auto-Repair</div>
          <h2>CLAHE + Shadow Normalization: <span class="green">2 / 2 (100%)</span> Unreadable Scans Recovered</h2>
          <div class="sub" style="margin-bottom:22px;"><code>doc_019_low_contrast</code> &middot; Contrast jumped <span class="amber">8.46 &rarr; 51.23</span> &middot; Exact GSTIN &amp; exact total <span class="green">INR 55,365.60</span> restored!</div>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:34px;flex:1;align-items:center;">
            <div class="card" style="text-align:center;padding:18px;">
              <img src="file://{r}/data/images/doc_019_low_contrast.png" style="height:560px;border-radius:10px;background:#fff;"/>
              <div style="margin-top:12px;font-size:22px;font-weight:700;" class="red">BEFORE: contrast 8.46 &rarr; REJECT_RESCAN</div>
            </div>
            <div class="card" style="text-align:center;padding:18px;border-color:#10b981;">
              <img src="file://{r}/results_v3/previews/doc_019_low_contrast_repaired.png" style="height:560px;border-radius:10px;background:#fff;"/>
              <div style="margin-top:12px;font-size:22px;font-weight:700;" class="green">AFTER CLAHE: contrast 51.23 &rarr; Exact INR 55,365.60</div>
            </div>
          </div>
        """), 12.0),

        # 6. Decoder Bug Proof & 17/17 GSTIN (95.2 -> 111.4s)
        ("s6_roi", wrap(f"""
          <div class="tag">v3 Discovery 2 &middot; Tokenizer / Decoder Limit Proven</div>
          <h2>2.5&times; Header Zoom Still Dropped <code>C</code> in <code>AAFCC</code> &rarr; Rules Are Essential</h2>
          <div style="display:grid;grid-template-columns:1.1fr 1fr;gap:32px;flex:1;align-items:center;margin-top:12px;">
            <div class="card" style="text-align:center;padding:22px;">
              <img src="file://{r}/results_v3/previews/doc_005_clean_roi.png" style="width:100%;max-height:460px;object-fit:contain;border-radius:10px;background:#fff;"/>
              <div style="margin-top:18px;font-size:24px;">
                Ground Truth: <code class="green">33AAFCC2345L1ZR</code> (15 chars)<br/>
                <div style="margin-top:8px;">Patram 1.5 (even 2.5&times; zoom): <code class="red">33AAFC2345L1ZR</code> (14 chars)</div>
              </div>
            </div>
            <div style="display:flex;flex-direction:column;gap:22px;">
              <div class="card" style="border-left:6px solid #f87171;">
                <div style="font-size:22px;color:#9aa7c7;">2.5&times; ROI Recovery on <code>AAFCC &rarr; AAFC</code></div>
                <div style="font-size:58px;font-weight:800;" class="red">0 / 4</div>
                <div style="font-size:20px;color:#cbd5e1;">Proves a <strong>decoder/tokenizer bug</strong>, not vision resolution!</div>
              </div>
              <div class="card" style="border-left:6px solid #10b981;">
                <div style="font-size:22px;color:#9aa7c7;">Stage 3 GSTIN Catch Rate (all 80 GST docs)</div>
                <div style="font-size:58px;font-weight:800;" class="green">17 / 17 (100%)</div>
                <div style="font-size:20px;color:#cbd5e1;">11 / 11 OCR errors + 6 / 6 tampered GSTINs caught.</div>
              </div>
            </div>
          </div>
        """), 16.2),

        # 7. Hard-48 Across 4 Layouts (111.4 -> 123.7s)
        ("s7_hard48", wrap(f"""
          <div class="tag">v3 Discovery 3 &middot; Hard-48 Multi-Layout Benchmark</div>
          <h2>Thermal receipts dropped to <span class="amber">54.5%</span> GSTIN &rarr; 2.5&times; ROI lifted to <span class="green">63.6%</span></h2>
          <div class="sub" style="margin-bottom:20px;">4 distinct Indian invoice layouts: <code>corporate_boxed</code> (100%), <code>tally_dense</code> (100%), <code>minimal_saas</code> (83.3% &rarr; 91.7% repaired), <code>thermal_receipt</code> (54.5% &rarr; 63.6% ROI).</div>
          <div style="flex:1;display:flex;align-items:center;justify-content:center;">
            <img src="file://{r}/results_v3/v3_layouts_plot.png" style="width:100%;max-height:600px;object-fit:contain;background:#fff;border-radius:16px;padding:12px;"/>
          </div>
        """), 12.3),

        # 8. Real-World SROIE-25 & Close (123.7 -> 142.83s)
        ("s8_close", wrap("""
          <div class="tag">Real-World Generalization &amp; Reproducibility</div>
          <h1>ICDAR2019-SROIE (CC-BY-4.0): <span class="green">24 / 25 (96%)</span> Exact Totals</h1>
          <div class="sub" style="margin-bottom:28px;"><strong>Zero silent wrong totals (0 / 25)</strong> on real-world scanned receipts &mdash; the lone miss (<code>idx=17</code>) returned <code>null</code> and was safely caught by abstention.</div>
          <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:24px;margin-bottom:32px;">
            <div class="card" style="padding:28px;border-top:5px solid #10b981;">
              <div style="font-size:20px;color:#9aa7c7;">GST-32 Main Ablation</div>
              <div style="font-size:48px;font-weight:800;margin:8px 0;" class="green">0.0% SER</div>
              <div style="font-size:20px;color:#cbd5e1;">100% selective accuracy &middot; 0% bad-doc leakage &middot; 10.01 pp CI</div>
            </div>
            <div class="card" style="padding:28px;border-top:5px solid #38bdf8;">
              <div style="font-size:20px;color:#9aa7c7;">Hard-48 (4 Layouts)</div>
              <div style="font-size:48px;font-weight:800;margin:8px 0;" class="blue">17 / 17</div>
              <div style="font-size:20px;color:#cbd5e1;">GSTIN errors caught &middot; CLAHE 2/2 recovered &middot; -16.3% adaptive latency</div>
            </div>
            <div class="card" style="padding:28px;border-top:5px solid #fbbf24;">
              <div style="font-size:20px;color:#9aa7c7;">SROIE-25 Real Receipts</div>
              <div style="font-size:48px;font-weight:800;margin:8px 0;" class="amber">0 / 25 Err</div>
              <div style="font-size:20px;color:#cbd5e1;">96% exact totals &middot; 9/25 repaired safely &middot; CC-BY-4.0 public data</div>
            </div>
          </div>
          <div class="card" style="padding:26px 34px;display:flex;justify-content:space-between;align-items:center;">
            <div>
              <div style="font-size:26px;font-weight:700;">Everything reproducible in one command</div>
              <div style="font-size:20px;color:#9aa7c7;margin-top:6px;">3-tab audit dashboard &middot; Live Streamlit app &middot; Real Patram 1.5 traces &middot; 14 / 14 passing tests</div>
            </div>
            <div style="text-align:right;font-size:26px;font-weight:700;" class="blue">github.com/pranaysb/patram-guard<br/><span style="font-size:20px;color:#34d399;">Thank you!</span></div>
          </div>
        """), 19.2),
    ]

    out: list[tuple[Path, float]] = []
    for name, html, dur in slides_html:
        hp = SLIDES_DIR / f"{name}.html"
        pp = SLIDES_DIR / f"{name}.png"
        hp.write_text(html, encoding="utf-8")
        subprocess.run(
            [
                CHROME,
                "--headless",
                "--disable-gpu",
                "--hide-scrollbars",
                "--window-size=1920,1080",
                f"--screenshot={pp}",
                f"file://{hp}",
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        print(f"Rendered {pp.name} ({pp.stat().st_size // 1024} KB) [{dur:.1f}s]", flush=True)
        out.append((pp, dur))
    return out


def assemble_video(slides: list[tuple[Path, float]]) -> None:
    OUT_MP4.parent.mkdir(parents=True, exist_ok=True)
    concat_file = SLIDES_DIR / "concat.txt"
    lines = []
    for png, dur in slides:
        lines.append(f"file '{png}'")
        lines.append(f"duration {dur:.3f}")
    # Repeat last frame per ffmpeg concat demuxer spec
    lines.append(f"file '{slides[-1][0]}'")
    concat_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

    # Universal YouTube/Loom/HackerEarth MP4 (H.264 yuv420p + AAC 192k, trimmed to exact audio length)
    cmd = [
        "ffmpeg",
        "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", str(concat_file),
        "-i", str(AUDIO),
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "20",
        "-r", "24",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        "-movflags", "+faststart",
        "-shortest",
        str(OUT_MP4),
    ]
    print("Running ffmpeg ...", flush=True)
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f"Done! Video saved -> {OUT_MP4} ({OUT_MP4.stat().st_size // 1024} KB)", flush=True)


if __name__ == "__main__":
    if not AUDIO.exists():
        raise FileNotFoundError(f"Audio not found: {AUDIO}")
    slides = build_slides()
    assemble_video(slides)
