"""21-Beat Light-White Keynote Demo Video v3 (`docs/PatramGuard_Demo_Video_v3.mp4`).

Improvements over v2:
1. Splices Pranay's clean new take (`WhatsApp Audio 2026-12-23 at 9.14.56 PM.mp4`)
   in place of the old numbers paragraph (45.60s -> 83.25s), loudness-matched with
   smooth micro-fades for a seamless join.
2. Dedicated highlight frame for EVERY stage: Stage 0 -> 1 -> 2 -> 3 -> 4 (fixes
   Stage 3 highlighting timing!).
3. Zero dark terminal walls — replaced with crisp, light-white executive cards!
4. Keeps `PatramGuard_Demo_Video.mp4` and `PatramGuard_Demo_Video_v2.mp4` untouched.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
AUDIO_MAIN = ROOT / "WhatsApp Audio 2026-12-23 at 6.35.04 PM.mp4"
AUDIO_PATCH = ROOT / "WhatsApp Audio 2026-12-23 at 9.14.56 PM.mp4"
WORK = Path("/tmp/pg_keynote_v3")
OUT_MP4 = ROOT / "docs" / "PatramGuard_Demo_Video_v3.mp4"
SPLICED_AUDIO = WORK / "spliced_audio.m4a"
XFADE = 0.36

CSS = """
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    width: 1920px; height: 1080px; overflow: hidden;
    font-family: -apple-system, BlinkMacSystemFont, "SF Pro Display", "Segoe UI", Roboto, sans-serif;
    background: linear-gradient(155deg, #ffffff 0%, #f8fafc 65%, #f1f5f9 100%);
    color: #0f172a; padding: 62px 84px; display: flex; flex-direction: column;
  }
  .kicker { font-size: 16px; font-weight: 700; letter-spacing: 0.14em; text-transform: uppercase; color: #059669; margin-bottom: 16px; }
  .center { flex: 1; display: flex; flex-direction: column; justify-content: center; align-items: center; text-align: center; }
  .giant { font-size: 150px; font-weight: 800; letter-spacing: -0.04em; line-height: 0.98; }
  .big { font-size: 74px; font-weight: 800; letter-spacing: -0.03em; line-height: 1.08; }
  .med { font-size: 46px; font-weight: 700; letter-spacing: -0.02em; line-height: 1.15; }
  .sub { font-size: 28px; color: #475569; margin-top: 16px; line-height: 1.4; }
  .green { color: #059669; } .blue { color: #1d4ed8; } .amber { color: #d97706; } .red { color: #dc2626; } .muted { color: #64748b; }
  .card { background: #fff; border: 1px solid #e2e8f0; border-radius: 20px; padding: 30px; box-shadow: 0 12px 32px rgba(15,23,42,0.06); }
  .dim { opacity: 0.22; filter: grayscale(1); }
  .active-stage { border: 2.5px solid #059669 !important; box-shadow: 0 18px 40px rgba(5,150,105,0.16) !important; transform: translateY(-8px); }
  table { width: 100%; border-collapse: collapse; font-size: 24px; }
  th { text-align: left; padding: 18px 20px; background: #f8fafc; color: #475569; font-size: 17px; text-transform: uppercase; letter-spacing: 0.06em; border-bottom: 2px solid #e2e8f0; }
  td { padding: 20px; border-bottom: 1px solid #f1f5f9; }
  tr.hl td { background: #ecfdf5; font-weight: 700; color: #064e3b; }
  .win { background: #fff; border-radius: 18px; overflow: hidden; box-shadow: 0 20px 52px rgba(15,23,42,0.12); border: 1px solid #e2e8f0; }
  .winbar { background: #f1f5f9; border-bottom: 1px solid #e2e8f0; padding: 13px 20px; display: flex; align-items: center; gap: 9px; }
  .dot { width: 12px; height: 12px; border-radius: 50%; }
  .wintitle { color: #475569; font-size: 15px; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; margin-left: 10px; }
  .foot { margin-top: auto; display: flex; justify-content: space-between; font-size: 16px; color: #94a3b8; }
  .badge { display: inline-block; padding: 6px 16px; border-radius: 999px; font-size: 16px; font-weight: 700; background: #ecfdf5; color: #047857; border: 1px solid #a7f3d0; }
"""


def page(body: str) -> str:
    return f"""<!doctype html><html><head><meta charset="utf-8"/><style>{CSS}</style></head><body>
{body}
<div class="foot"><span>PatramGuard · Track 3: Zero Silent Errors</span><span>BharatGen Patram 1.5-7B</span></div>
</body></html>"""


def chrome_shot(hp: Path, pp: Path) -> None:
    subprocess.run(
        [CHROME, "--headless", "--disable-gpu", "--hide-scrollbars", "--window-size=1920,1080", f"--screenshot={pp}", f"file://{hp}"],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


def splice_audio() -> float:
    WORK.mkdir(parents=True, exist_ok=True)
    # Part 1: 0.00 -> 45.60s | Patch: 0.80 -> 25.45s (24.65s) | Part 3: 83.25 -> end
    p1 = WORK / "a_part1.wav"
    p2 = WORK / "a_part2.wav"
    p3 = WORK / "a_part3.wav"

    subprocess.run(
        ["ffmpeg", "-y", "-i", str(AUDIO_MAIN), "-ss", "0", "-to", "45.60", "-af", "afade=t=out:st=45.54:d=0.06", "-ar", "48000", "-ac", "1", str(p1)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(AUDIO_PATCH), "-ss", "0.80", "-to", "25.45", "-af", "afade=t=in:st=0:d=0.06,afade=t=out:st=24.59:d=0.06", "-ar", "48000", "-ac", "1", str(p2)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(AUDIO_MAIN), "-ss", "83.25", "-af", "afade=t=in:st=0:d=0.06", "-ar", "48000", "-ac", "1", str(p3)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )

    lst = WORK / "audio_concat.txt"
    lst.write_text(f"file '{p1}'\nfile '{p2}'\nfile '{p3}'\n", encoding="utf-8")
    subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-c:a", "aac", "-b:a", "192k", str(SPLICED_AUDIO)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    dur_str = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(SPLICED_AUDIO)],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    dur = float(dur_str)
    print(f"Spliced seamless audio -> {SPLICED_AUDIO} ({dur:.2f}s)", flush=True)
    return dur


def pipeline_frame(active: int, headline: str, detail: str) -> str:
    stages = [
        ("STAGE 0", "Quality & Repair", "OpenCV blur, skew & CLAHE"),
        ("STAGE 1", "Patram JSON", "OCR 3.0 + native abstention"),
        ("STAGE 2", "Audit + Ground", "2nd pass + Markdown check"),
        ("STAGE 3", "GST Rules", "Mod-36 + math conservation"),
        ("STAGE 4", "Trust Verdict", "ACCEPT · REVIEW · REJECT"),
    ]
    cards = []
    for i, (tag, title, desc) in enumerate(stages):
        cls = "card"
        if i == active:
            cls += " active-stage"
        elif i > active:
            cls += " dim"
        color = "#059669" if i <= active else "#94a3b8"
        cards.append(
            f'<div class="{cls}" style="border-top:5px solid {color};">'
            f'<div style="font-size:15px;font-weight:800;color:{color};letter-spacing:0.08em;margin-bottom:14px;">{tag}</div>'
            f'<div style="font-size:29px;font-weight:700;margin-bottom:10px;">{title}</div>'
            f'<div style="font-size:20px;color:#475569;line-height:1.45;">{desc}</div>'
            f'</div>'
        )
    return page(f"""
      <div class="kicker">Architecture &middot; Stage {active} of 4</div>
      <div class="med" style="margin-bottom:8px;">{headline}</div>
      <div class="sub" style="margin-top:0;margin-bottom:48px;">{detail}</div>
      <div style="display:grid;grid-template-columns:repeat(5,1fr);gap:20px;margin:auto 0;">
        {''.join(cards)}
      </div>
    """)


def build() -> None:
    total_audio_dur = splice_audio()
    r = str(ROOT)

    dash_png = WORK / "dash_tab1_real.png"
    chrome_shot(ROOT / "results" / "demo_dashboard.html", dash_png)

    # Exact timing aligned to spliced audio:
    #   Part 1: 0.00 -> 45.60s
    #   Patch : 45.60 -> 70.25s (24.65s)
    #   Part 3: 70.25 -> ~129.8s (59.57s)
    # Compensate +XFADE per cut so cumulative visual cuts land cleanly on audio beats.
    beats: list[tuple[str, str, float]] = [
        # Part 1 (0 -> 45.6s)
        ("b01_brand", page("""
          <div class="center">
            <div class="kicker">Patram Innovision Hackathon &middot; Track 3</div>
            <div class="giant">PatramGuard</div>
            <div class="sub" style="font-size:32px;">Zero Silent Errors for Indian Document AI</div>
          </div>
        """), 4.2),
        ("b02_model", page("""
          <div class="center">
            <div class="kicker">Powered By</div>
            <div class="big blue">BharatGen Patram 1.5-7B</div>
            <div class="sub" style="font-size:30px;">Verification &middot; Closed-Loop Auto-Repair &middot; Selective Abstention</div>
          </div>
        """), 5.5),
        ("b03_abstain", page("""
          <div class="center">
            <div class="kicker">The Core Trade-off</div>
            <div class="giant green">Seconds</div>
            <div class="sub" style="font-size:34px;">Cost of flagging an uncertain invoice for human review</div>
          </div>
        """), 4.1),
        ("b04_penalty", page(f"""
          <div class="center">
            <div class="kicker" style="color:#dc2626;">The Silent Error Cost</div>
            <div class="big red" style="margin-bottom:28px;">Wrong GST filings &amp; tax penalties.</div>
            <div style="display:flex;gap:34px;align-items:center;">
              <img src="file://{r}/data/images/doc_001_clean.png" style="height:440px;border-radius:12px;border:1px solid #e2e8f0;box-shadow:0 12px 30px rgba(0,0,0,0.08);"/>
              <div style="font-size:44px;color:#94a3b8;">vs</div>
              <img src="file://{r}/data/images/doc_019_low_contrast.png" style="height:440px;border-radius:12px;border:1px solid #e2e8f0;box-shadow:0 12px 30px rgba(0,0,0,0.08);"/>
            </div>
          </div>
        """), 6.0),
        ("b05_zero_ocr", page("""
          <div class="center">
            <div class="kicker">Design Principle</div>
            <div class="giant"><span class="green">100%</span> Patram 1.5</div>
            <div class="sub" style="font-size:34px;">Every page read natively &mdash; <strong>zero external OCR</strong></div>
          </div>
        """), 5.1),
        # Dedicated progressive highlights for EVERY stage (0, 1, 2, 3, 4)!
        ("b06_s0", pipeline_frame(0, "Stage 0: Quality Gate &amp; Auto-Repair", "Checks blur, contrast, blank pages &amp; skew. Runs CLAHE &amp; auto-deskew."), 4.9),
        ("b07_s1", pipeline_frame(1, "Stage 1: Structured JSON + Native Abstention", "OCR 3.0 prompt hits 32/32 (100%) valid JSON parse."), 4.6),
        ("b08_s2", pipeline_frame(2, "Stage 2: Audit Pass + Markdown Grounding", "Independent cross-check. Adaptive skip cuts 16.3% latency."), 4.6),
        ("b09_s3", pipeline_frame(3, "Stage 3: Deterministic Indian GST Rules", "Official mod-36 check digit, tax exclusivity &amp; math conservation."), 4.9),
        ("b10_s4", pipeline_frame(4, "Stage 4: Calibrated Trust Verdict", "Routes every field to AUTO_ACCEPT, ABSTAIN_REVIEW, or REJECT_RESCAN."), 4.9),

        # Patch (45.60 -> 70.25s = 24.65s) — NO dark terminals, pure crisp white cards!
        ("b11_kaggle_card", page("""
          <div class="center">
            <div class="kicker">Verified Real Inference &middot; Kaggle 2&times; Tesla T4 GPU</div>
            <div class="big" style="margin-bottom:36px;"><span class="blue">105</span> Real Documents Evaluated</div>
            <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:28px;width:100%;max-width:1540px;">
              <div class="card" style="padding:36px;border-top:5px solid #059669;">
                <div class="muted" style="font-size:18px;font-weight:700;">GST-32</div>
                <div class="big green" style="margin:10px 0;">32 docs</div>
                <div style="font-size:21px;color:#475569;">5-system ablation &middot; 320 fields</div>
              </div>
              <div class="card" style="padding:36px;border-top:5px solid #1d4ed8;">
                <div class="muted" style="font-size:18px;font-weight:700;">Hard-48</div>
                <div class="big blue" style="margin:10px 0;">48 docs</div>
                <div style="font-size:21px;color:#475569;">4 distinct layouts + repair</div>
              </div>
              <div class="card" style="padding:36px;border-top:5px solid #d97706;">
                <div class="muted" style="font-size:18px;font-weight:700;">SROIE-25</div>
                <div class="big amber" style="margin:10px 0;">25 docs</div>
                <div style="font-size:21px;color:#475569;">Real scanned receipts (CC-BY-4.0)</div>
              </div>
            </div>
            <div style="margin-top:34px;" class="badge">Reproducible on CPU in under 1 second</div>
          </div>
        """), 7.8),
        ("b12_ser", page("""
          <div class="center">
            <div class="kicker">GST-32 Main Result &middot; 320 Fields</div>
            <div class="giant"><span class="red">10.0%</span> <span style="color:#94a3b8;">&rarr;</span> <span class="green">0.0%</span></div>
            <div class="sub" style="font-size:34px;">Silent Error Rate &mdash; <strong>zero wrong fields out of 320</strong></div>
          </div>
        """), 9.2),
        ("b13_table", page("""
          <div class="kicker">Verified Ablation Summary &middot; Real Patram 1.5-7B</div>
          <div class="med" style="margin-bottom:28px;">Every stage drives Silent Errors steadily to zero</div>
          <div class="card" style="padding:0;overflow:hidden;margin:auto 0;">
            <table>
              <thead><tr><th>System</th><th>Coverage</th><th>Selective Acc</th><th>Silent Error Rate</th><th>Bad-Doc Leakage</th></tr></thead>
              <tbody>
                <tr><td>A: Naive Patram</td><td>100.0%</td><td>90.0%</td><td class="red">10.0% (32)</td><td class="red">100.0%</td></tr>
                <tr><td>B: Native Abstention</td><td>87.5%</td><td>97.9%</td><td class="amber">1.9% (6)</td><td class="amber">57.1%</td></tr>
                <tr><td>C: Rules + Quality</td><td>76.2%</td><td>99.2%</td><td class="amber">0.6% (2)</td><td class="green">0.0%</td></tr>
                <tr><td>D: PatramGuard v1</td><td>75.9%</td><td>99.6%</td><td class="amber">0.3% (1)</td><td class="green">0.0%</td></tr>
                <tr class="hl"><td>E: PatramGuard v2</td><td>75.0%</td><td>100.0%</td><td>0.0% (0 / 320)</td><td>0.0%</td></tr>
              </tbody>
            </table>
          </div>
        """), 8.8),

        # Part 3 (70.25 -> ~129.8s)
        ("b14_clahe", page(f"""
          <div class="kicker">v3 Closed-Loop Repair &middot; 2 / 2 (100%) Recovered</div>
          <div class="med" style="margin-bottom:22px;">CLAHE lifted contrast <span class="amber">8.5 &rarr; 51.4</span> &amp; restored exact <span class="green">INR 55,365.60</span></div>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:34px;flex:1;align-items:center;">
            <div class="card" style="padding:16px;text-align:center;"><img src="file://{r}/data/images/doc_019_low_contrast.png" style="height:560px;border-radius:10px;"/><div style="font-size:22px;font-weight:700;margin-top:10px;" class="red">BEFORE &middot; contrast 8.46</div></div>
            <div class="card" style="padding:16px;text-align:center;border-color:#059669;"><img src="file://{r}/results_v3/previews/doc_019_low_contrast_repaired.png" style="height:560px;border-radius:10px;"/><div style="font-size:22px;font-weight:700;margin-top:10px;" class="green">AFTER &middot; contrast 51.23</div></div>
          </div>
        """), 12.2),
        ("b15_roi", page(f"""
          <div class="kicker">Real Failure Discovery &middot; Decoder Limit</div>
          <div class="med" style="margin-bottom:22px;">Even at <strong>2.5&times; zoom</strong>, Patram dropped C in AAFCC (0 / 4 recovered)</div>
          <div class="card" style="flex:1;display:flex;flex-direction:column;justify-content:center;align-items:center;gap:22px;">
            <img src="file://{r}/results_v3/previews/doc_005_clean_roi.png" style="max-width:100%;max-height:430px;object-fit:contain;border-radius:10px;"/>
            <div style="font-size:30px;">Ground truth: <strong class="green">33AAFCC2345L1ZR</strong> &nbsp;&nbsp; vs &nbsp;&nbsp; Patram 1.5: <strong class="red">33AAFC2345L1ZR</strong></div>
          </div>
        """), 8.1),
        ("b16_17", page("""
          <div class="center">
            <div class="kicker">Why Deterministic Rules Are Essential</div>
            <div class="giant green">17 / 17</div>
            <div class="sub" style="font-size:34px;">Corrupted &amp; tampered GSTINs caught across all <strong>80 GST documents</strong> (100%)</div>
          </div>
        """), 8.8),
        ("b17_layouts", page(f"""
          <div class="kicker">Hard-48 &middot; 4 Distinct Indian Invoice Layouts</div>
          <div class="med" style="margin-bottom:18px;">Thermal receipts dropped to <span class="amber">54.5%</span> &rarr; 2.5&times; ROI lifted to <span class="green">63.6%</span></div>
          <div style="flex:1;display:flex;align-items:center;justify-content:center;">
            <img src="file://{r}/results_v3/v3_layouts_plot.png" style="width:100%;max-height:660px;object-fit:contain;border-radius:16px;border:1px solid #e2e8f0;background:#fff;padding:12px;box-shadow:0 16px 40px rgba(15,23,42,0.06);"/>
          </div>
        """), 12.6),
        ("b18_sroie", page("""
          <div class="center">
            <div class="kicker">Real-World Public Benchmark &middot; ICDAR2019-SROIE (CC-BY-4.0)</div>
            <div class="giant blue">24 / 25 <span style="font-size:78px;" class="green">(96%)</span></div>
            <div class="sub" style="font-size:34px;">Exact totals &middot; <strong>0 / 25 silent wrong totals</strong> (lone miss returned null)</div>
          </div>
        """), 10.0),
        ("b19_outro", page(f"""
          <div class="kicker">105 Real Patram 1.5 Docs &middot; 14 / 14 Tests Passing</div>
          <div class="med" style="margin-bottom:18px;">3-Tab Audit Dashboard &middot; Live Streamlit App &middot; <span class="blue">github.com/pranaysb/patram-guard</span></div>
          <div style="flex:1;display:flex;align-items:center;justify-content:center;">
            <div class="win" style="width:100%;">
              <div class="winbar"><span class="dot" style="background:#ef4444"></span><span class="dot" style="background:#f59e0b"></span><span class="dot" style="background:#10b981"></span><span class="wintitle">results/demo_dashboard.html</span></div>
              <img src="file://{dash_png}" style="width:100%;max-height:620px;object-fit:cover;object-position:top;display:block;"/>
            </div>
          </div>
        """), 10.6),
    ]

    pngs: list[tuple[Path, float]] = []
    for name, html, dur in beats:
        hp = WORK / f"{name}.html"
        pp = WORK / f"{name}.png"
        hp.write_text(html, encoding="utf-8")
        chrome_shot(hp, pp)
        pngs.append((pp, dur))
    print(f"Rendered {len(pngs)} crisp light-white slides!", flush=True)

    fps = 30
    clips: list[Path] = []
    for i, (pp, dur) in enumerate(pngs):
        cp = WORK / f"c_{i:02d}.mp4"
        subprocess.run(
            [
                "ffmpeg", "-y", "-loop", "1", "-framerate", str(fps), "-i", str(pp),
                "-t", f"{dur:.3f}",
                "-vf", "scale=1920:1080:flags=lanczos,format=yuv420p",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-r", str(fps),
                str(cp),
            ],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        clips.append(cp)

    inputs = []
    for cp in clips:
        inputs += ["-i", str(cp)]
    inputs += ["-i", str(SPLICED_AUDIO)]

    parts = []
    prev = "[0:v]"
    offset = pngs[0][1] - XFADE
    for i in range(1, len(clips)):
        lbl = f"[v{i}]"
        trans = "smoothleft" if i in (5, 6, 7, 8, 9) else "fade"
        parts.append(f"{prev}[{i}:v]xfade=transition={trans}:duration={XFADE}:offset={offset:.3f}{lbl}")
        prev = lbl
        offset += pngs[i][1] - XFADE

    parts.append(
        f"{prev}drawbox=x=0:y=1074:w=1920:h=6:color=0xe2e8f0@1:t=fill,"
        f"drawbox=x=0:y=1074:w='1920*min(t/{total_audio_dur:.2f},1)':h=6:color=0x059669@1:t=fill[vfinal]"
    )

    subprocess.run(
        [
            "ffmpeg", "-y", *inputs,
            "-filter_complex", ";".join(parts),
            "-map", "[vfinal]", "-map", f"{len(clips)}:a",
            "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k",
            "-movflags", "+faststart",
            "-shortest",
            str(OUT_MP4),
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    print(f"DONE! Saved keynote v3 -> {OUT_MP4} ({OUT_MP4.stat().st_size // 1024} KB)", flush=True)


if __name__ == "__main__":
    build()
