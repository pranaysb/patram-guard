"""Interactive drag-and-drop Streamlit review UI for PatramGuard.

Run locally with:
    streamlit run app.py

Supports:
- Cached CPU replay (any of the 32 GST benchmark docs, zero GPU required!)
- Live unseen-document upload via Hugging Face (`bharatgenai/Patram1.5-7B`) or vLLM
- Stage 0 quality diagnostics + optional closed-loop CLAHE / auto-deskew preview
- Downloadable JSON audit report for Human-in-the-Loop (HITL) review queues
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402

from src.backends import HuggingFacePatramBackend, ReplayBackend, VLLMPatramBackend  # noqa: E402
from src.pipeline import PatramGuard  # noqa: E402
from src.repair import repair_document_image  # noqa: E402

st.set_page_config(page_title="PatramGuard — Zero Silent Errors", layout="wide")
st.title("PatramGuard — Zero Silent Errors for Indian Document AI")
st.caption("4-Stage Verification, Closed-Loop Auto-Repair & Deterministic GST Invariants around **BharatGen Patram 1.5-7B**")

mode = st.sidebar.selectbox("Backend", ["Replay (CPU, instant)", "vLLM Endpoint (live)", "Hugging Face GPU (live)"])
auto_repair = st.sidebar.checkbox("Apply closed-loop auto-repair (deskew / CLAHE)", value=True)
expected_doc = st.sidebar.text_input("Expected Document Type", value="tax_invoice")

if mode.startswith("Replay"):
    labels = [json.loads(l) for l in (ROOT / "data" / "labels.jsonl").read_text().splitlines() if l.strip()]
    doc_ids = [r["doc_id"] for r in labels]
    chosen_id = st.sidebar.selectbox("Select benchmark document", doc_ids, index=23)
    rec = next(r for r in labels if r["doc_id"] == chosen_id)
    img_path = ROOT / rec["image_path"]
    backend = ReplayBackend(ROOT / "results" / "patram_traces.jsonl")
    run_clicked = True
else:
    uploaded = st.file_uploader("Upload an invoice / receipt image (PNG or JPG)", type=["png", "jpg", "jpeg"])
    vllm_url = st.sidebar.text_input("vLLM Base URL", value="http://127.0.0.1:8000/v1") if "vLLM" in mode else ""
    run_clicked = st.button("Run PatramGuard Audit") and uploaded is not None
    if uploaded is None:
        st.info("Upload a document image to audit, or switch Backend to **Replay (CPU, instant)** in the sidebar.")
        st.stop()
    tmp_file = tempfile.NamedTemporaryFile(delete=False, suffix=Path(uploaded.name).suffix)
    tmp_file.write(uploaded.read())
    tmp_file.close()
    img_path = Path(tmp_file.name)
    chosen_id = Path(uploaded.name).stem
    backend = (
        VLLMPatramBackend(base_url=vllm_url)
        if "vLLM" in mode
        else HuggingFacePatramBackend()
    )

if run_clicked:
    col1, col2 = st.columns([1, 1.35])
    with col1:
        st.subheader("Original Input")
        st.image(str(img_path), use_container_width=True)
        if auto_repair:
            rep_tmp = Path(tempfile.mkdtemp()) / "repaired.png"
            rep_res = repair_document_image(img_path, rep_tmp)
            if rep_res.actions_applied:
                st.subheader(f"Auto-Repaired ({', '.join(rep_res.actions_applied)})")
                st.image(str(rep_tmp), use_container_width=True)
                st.caption(
                    f"Contrast: {rep_res.quality_before['contrast_std']} -> {rep_res.quality_after['contrast_std']} | "
                    f"Skew: {rep_res.quality_before['skew_angle_deg']}° -> {rep_res.quality_after['skew_angle_deg']}°"
                )

    guard = PatramGuard(backend, expected_doc_type=expected_doc, enable_skew_veto=True, skew_veto_deg=8.0)
    report = guard.run(img_path, doc_id=chosen_id)

    with col2:
        st.subheader("Audit Verdict")
        color = {"AUTO_ACCEPT": "green", "ABSTAIN_REVIEW": "orange", "REJECT_RESCAN": "red"}[report.doc_decision.value]
        st.markdown(f"### :{color}[{report.doc_decision.value}] &nbsp; (Doc Trust: `{report.doc_trust_score:.3f}`)")
        st.caption(
            f"Stage 0 Quality: `passed={report.quality.passed}`, `score={report.quality.quality_score:.2f}`, "
            f"`blur={report.quality.blur_score}`, `contrast={report.quality.contrast_std}`, `skew={report.quality.skew_angle_deg}°`"
        )
        rows = [
            {
                "Field": f,
                "Value": str(v.value),
                "Decision": v.decision.value,
                "Trust": round(v.trust_score, 2),
                "Reasons": ", ".join(v.reasons) if v.reasons else "—",
            }
            for f, v in report.field_verdicts.items()
        ]
        st.dataframe(rows, use_container_width=True, hide_index=True)
        st.download_button(
            "Download JSON Audit Report",
            data=json.dumps(report.to_dict(), indent=2),
            file_name=f"{chosen_id}_audit.json",
            mime="application/json",
        )
