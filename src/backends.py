"""Pluggable inference backends for Patram 1.5 (`bharatgenai/Patram1.5-7B`).

Supports:
- HuggingFacePatramBackend: Live local/cloud GPU inference via transformers (20GB+ VRAM BF16).
- VLLMPatramBackend: Live OpenAI-compatible vLLM HTTP endpoint.
- ReplayBackend: Replays cached real Patram inference JSONL records for instant,
  100% reproducible CPU evaluation.
- SimulatedPatramBackend: CLEARLY LABELED synthetic error simulator for offline
  unit-testing and pipeline verification when no GPU or cached Patram traces exist.
"""

from __future__ import annotations

import base64
import json
import re
import time
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

from .prompts import (
    NAIVE_BASELINE_PROMPT,
    PRIMARY_JSON_PROMPT,
    VERIFY_AUDIT_PROMPT,
    VERIFY_MARKDOWN_PROMPT,
)
from .schemas import ExtractionResult


def parse_json_payload(raw_text: str) -> Dict[str, Any]:
    """Robustly parse JSON object from a VLM response (handles markdown fences)."""
    if not raw_text:
        return {}
    text = raw_text.strip()
    # Strip fenced ```json ... ``` blocks if present
    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, flags=re.DOTALL)
    if fence_match:
        text = fence_match.group(1)
    else:
        brace_start = text.find("{")
        brace_end = text.rfind("}")
        if brace_start != -1 and brace_end > brace_start:
            text = text[brace_start : brace_end + 1]
    try:
        data = json.loads(text)
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        return {}


def _to_extraction(
    data: Dict[str, Any],
    raw_response: str,
    latency_ms: float,
    backend_name: str,
    raw_markdown: str = "",
) -> ExtractionResult:
    abstained = data.get("abstained_fields") or []
    if not isinstance(abstained, list):
        abstained = []
    return ExtractionResult(
        doc_type=data.get("doc_type"),
        vendor_name=data.get("vendor_name"),
        gstin=data.get("gstin"),
        invoice_number=data.get("invoice_number"),
        invoice_date=data.get("invoice_date"),
        currency=data.get("currency", "INR"),
        subtotal=_safe_float(data.get("subtotal")),
        cgst=_safe_float(data.get("cgst")),
        sgst=_safe_float(data.get("sgst")),
        igst=_safe_float(data.get("igst")),
        total_amount=_safe_float(data.get("total_amount")),
        line_items=data.get("line_items") if isinstance(data.get("line_items"), list) else [],
        abstained_fields=[str(x) for x in abstained],
        raw_markdown=raw_markdown,
        raw_response=raw_response,
        latency_ms=round(latency_ms, 2),
        backend=backend_name,
    )


def _safe_float(val: Any) -> Optional[float]:
    if val is None or val == "":
        return None
    if isinstance(val, (int, float)):
        return float(val)
    cleaned = re.sub(r"[₹,\sINR]", "", str(val), flags=re.IGNORECASE)
    try:
        return float(cleaned)
    except ValueError:
        return None


class PatramBackend(ABC):
    """Abstract interface for document extraction & verification passes."""

    name: str = "abstract"

    @abstractmethod
    def extract_primary(self, image_path: str | Path, doc_id: str = "") -> ExtractionResult:
        """Primary OCR 3.0 structured JSON extraction with abstention instructions."""

    @abstractmethod
    def extract_naive(self, image_path: str | Path, doc_id: str = "") -> ExtractionResult:
        """Baseline A: single-pass naive extraction without abstention or verification."""

    @abstractmethod
    def extract_verify(self, image_path: str | Path, doc_id: str = "") -> ExtractionResult:
        """Stage 2: independent cross-check pass returning verified fields."""

    @abstractmethod
    def extract_markdown(self, image_path: str | Path, doc_id: str = "") -> str:
        """Full-page OCR 3.0 Markdown transcription used for grounding verification."""


class HuggingFacePatramBackend(PatramBackend):
    """Live inference backend using `bharatgenai/Patram1.5-7B` via Transformers."""

    def __init__(self, model_id: str = "bharatgenai/Patram1.5-7B", max_new_tokens: int = 1024):
        import torch
        from transformers import AutoProcessor

        try:
            from transformers import AutoModelForImageTextToText as _AutoVLM
        except ImportError:
            from transformers import AutoModelForVision2Seq as _AutoVLM

        self.name = f"hf:{model_id}"
        self.model_id = model_id
        self.max_new_tokens = max_new_tokens
        self.torch = torch
        # Tesla T4 (cc 7.5) uses float16 Tensor Cores; Ampere+ (cc >= 8.0) uses bfloat16 natively
        if torch.cuda.is_available() and torch.cuda.get_device_capability(0)[0] >= 8:
            dtype = torch.bfloat16
        else:
            dtype = torch.float16 if torch.cuda.is_available() else torch.float32
        self.dtype = dtype
        print(f"Loading {model_id} with dtype={dtype} ...", flush=True)
        self.processor = AutoProcessor.from_pretrained(model_id, trust_remote_code=True)
        self.model = _AutoVLM.from_pretrained(
            model_id,
            torch_dtype=dtype,
            device_map="auto",
            trust_remote_code=True,
        )
        self.model.eval()

    def _run_prompt(self, image_path: str | Path, prompt: str) -> tuple[str, float]:
        from PIL import Image

        t0 = time.perf_counter()
        image = Image.open(image_path).convert("RGB")
        messages = [
            {
                "role": "user",
                "content": [{"type": "image"}, {"type": "text", "text": prompt}],
            }
        ]
        text = self.processor.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True
        )
        inputs = self.processor(text=[text], images=[image], return_tensors="pt").to(
            self.model.device
        )
        with self.torch.no_grad():
            output_ids = self.model.generate(
                **inputs,
                max_new_tokens=self.max_new_tokens,
                do_sample=False,
            )
        gen = self.processor.batch_decode(
            output_ids[:, inputs["input_ids"].shape[1] :], skip_special_tokens=True
        )[0]
        latency_ms = (time.perf_counter() - t0) * 1000.0
        return gen, latency_ms

    def extract_primary(self, image_path: str | Path, doc_id: str = "") -> ExtractionResult:
        raw, latency = self._run_prompt(image_path, PRIMARY_JSON_PROMPT)
        return _to_extraction(parse_json_payload(raw), raw, latency, self.name)

    def extract_naive(self, image_path: str | Path, doc_id: str = "") -> ExtractionResult:
        raw, latency = self._run_prompt(image_path, NAIVE_BASELINE_PROMPT)
        return _to_extraction(parse_json_payload(raw), raw, latency, self.name)

    def extract_verify(self, image_path: str | Path, doc_id: str = "") -> ExtractionResult:
        raw, latency = self._run_prompt(image_path, VERIFY_AUDIT_PROMPT)
        return _to_extraction(parse_json_payload(raw), raw, latency, self.name)

    def extract_markdown(self, image_path: str | Path, doc_id: str = "") -> str:
        md, _ = self._run_prompt(image_path, VERIFY_MARKDOWN_PROMPT)
        return md


class VLLMPatramBackend(PatramBackend):
    """Live inference backend via OpenAI-compatible vLLM endpoint."""

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8000/v1",
        model_id: str = "bharatgenai/Patram1.5-7B",
        api_key: str = "EMPTY",
        timeout_s: int = 120,
        max_tokens: int = 1024,
    ):
        self.name = f"vllm:{model_id}"
        self.base_url = base_url.rstrip("/")
        self.model_id = model_id
        self.api_key = api_key
        self.timeout_s = timeout_s
        self.max_tokens = max_tokens

    def _run_prompt(self, image_path: str | Path, prompt: str) -> tuple[str, float]:
        import requests

        img_bytes = Path(image_path).read_bytes()
        b64 = base64.b64encode(img_bytes).decode("ascii")
        ext = Path(image_path).suffix.lower().lstrip(".") or "png"
        mime = "jpeg" if ext in ("jpg", "jpeg") else "png"

        payload = {
            "model": self.model_id,
            "temperature": 0.0,
            "max_tokens": self.max_tokens,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/{mime};base64,{b64}"},
                        },
                    ],
                }
            ],
        }
        headers = {"Authorization": f"Bearer {self.api_key}"}
        t0 = time.perf_counter()
        resp = requests.post(
            f"{self.base_url}/chat/completions",
            json=payload,
            headers=headers,
            timeout=self.timeout_s,
        )
        resp.raise_for_status()
        body = resp.json()
        content = body["choices"][0]["message"]["content"]
        latency_ms = (time.perf_counter() - t0) * 1000.0
        return content, latency_ms

    def extract_primary(self, image_path: str | Path, doc_id: str = "") -> ExtractionResult:
        raw, latency = self._run_prompt(image_path, PRIMARY_JSON_PROMPT)
        return _to_extraction(parse_json_payload(raw), raw, latency, self.name)

    def extract_naive(self, image_path: str | Path, doc_id: str = "") -> ExtractionResult:
        raw, latency = self._run_prompt(image_path, NAIVE_BASELINE_PROMPT)
        return _to_extraction(parse_json_payload(raw), raw, latency, self.name)

    def extract_verify(self, image_path: str | Path, doc_id: str = "") -> ExtractionResult:
        raw, latency = self._run_prompt(image_path, VERIFY_AUDIT_PROMPT)
        return _to_extraction(parse_json_payload(raw), raw, latency, self.name)

    def extract_markdown(self, image_path: str | Path, doc_id: str = "") -> str:
        md, _ = self._run_prompt(image_path, VERIFY_MARKDOWN_PROMPT)
        return md


class ReplayBackend(PatramBackend):
    """Replays pre-recorded Patram 1.5 JSONL inference traces for exact CPU reproducibility."""

    def __init__(self, cache_path: str | Path):
        self.cache_path = Path(cache_path)
        self.name = f"replay:{self.cache_path.name}"
        self._records: Dict[str, Dict[str, Any]] = {}
        with self.cache_path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                rec = json.loads(line)
                self._records[rec["doc_id"]] = rec

    def _get(self, doc_id: str, key: str) -> Dict[str, Any]:
        if doc_id not in self._records:
            raise KeyError(f"doc_id '{doc_id}' not found in replay cache {self.cache_path}")
        return self._records[doc_id][key]

    def extract_primary(self, image_path: str | Path, doc_id: str = "") -> ExtractionResult:
        return ExtractionResult.from_dict(self._get(doc_id, "primary"))

    def extract_naive(self, image_path: str | Path, doc_id: str = "") -> ExtractionResult:
        return ExtractionResult.from_dict(self._get(doc_id, "naive"))

    def extract_verify(self, image_path: str | Path, doc_id: str = "") -> ExtractionResult:
        return ExtractionResult.from_dict(self._get(doc_id, "verify"))

    def extract_markdown(self, image_path: str | Path, doc_id: str = "") -> str:
        return self._records[doc_id].get("markdown", "")


class SimulatedPatramBackend(PatramBackend):
    """OFFLINE PIPELINE SIMULATOR (NOT real Patram 1.5 model scores!).

    Produces realistic VLM extraction & hallucination patterns directly from
    ground-truth metadata + failure category so we can unit-test every stage of
    PatramGuard locally on CPU before running live Patram 1.5 inference on a GPU.
    """

    def __init__(self, labels_by_id: Dict[str, Dict[str, Any]], seed: int = 42):
        self.name = "simulated_vlm_dryrun"
        self.labels_by_id = labels_by_id
        self.rng = np.random.default_rng(seed)

    def _mutate_digits(self, value: float, scale: float = 0.08) -> float:
        delta = round(float(value) * scale, 2)
        if abs(delta) < 1.0:
            delta = 100.0
        return round(float(value) + delta, 2)

    def _build_markdown(self, ext: Dict[str, Any], scenario: str) -> str:
        if scenario in ("blank_page", "heavy_blur"):
            return "[ILLEGIBLE] Document unreadable or insufficient text."
        lines = [
            f"# {ext.get('doc_type', 'DOCUMENT').upper()}",
            f"Vendor: {ext.get('vendor_name') or '[MISSING]'}",
            f"GSTIN: {ext.get('gstin') or '[MISSING]'}",
            f"Invoice No: {ext.get('invoice_number') or '[MISSING]'}",
            f"Date: {ext.get('invoice_date') or '[MISSING]'}",
            "",
            "| Description | Qty | Unit Price | Amount |",
            "| --- | ---: | ---: | ---: |",
        ]
        for item in ext.get("line_items") or []:
            lines.append(
                f"| {item['description']} | {item['qty']} | {item['unit_price']:.2f} | {item['amount']:.2f} |"
            )
        lines += [
            "",
            f"Subtotal: {ext.get('subtotal')}",
            f"CGST: {ext.get('cgst')}",
            f"SGST: {ext.get('sgst')}",
            f"IGST: {ext.get('igst')}",
            f"Total: {ext.get('total_amount')}",
        ]
        return "\n".join(lines)

    def _simulate_pass(self, doc_id: str, mode: str) -> ExtractionResult:
        meta = self.labels_by_id[doc_id]
        gt = dict(meta["ground_truth"])
        scenario = meta.get("scenario", "clean")
        abstained: List[str] = []

        # Base extraction copies ground truth; introduce realistic VLM mistakes by scenario
        pred = dict(gt)

        if scenario == "heavy_blur":
            if mode == "naive":
                pred["total_amount"] = self._mutate_digits(gt["total_amount"] or 1000.0, 0.25)
                pred["gstin"] = "27AABCU9603R1Z9"
                pred["invoice_number"] = "INV-2026-9999"
            elif mode == "primary":
                pred["total_amount"] = None
                pred["gstin"] = None
                abstained = ["total_amount", "gstin", "invoice_number"]
            else:
                pred["total_amount"] = None
                pred["gstin"] = None
                pred["invoice_number"] = None
                abstained = ["total_amount", "gstin", "invoice_number", "subtotal"]

        elif scenario == "low_contrast":
            if mode == "naive":
                pred["total_amount"] = self._mutate_digits(gt["total_amount"] or 1000.0, 0.12)
                pred["subtotal"] = self._mutate_digits(gt["subtotal"] or 1000.0, -0.05)
            elif mode == "primary":
                pred["total_amount"] = self._mutate_digits(gt["total_amount"] or 1000.0, 0.12)
                abstained = ["cgst"]
            else:
                pred["total_amount"] = self._mutate_digits(gt["total_amount"] or 1000.0, -0.09)
                abstained = ["total_amount", "cgst"]

        elif scenario == "blank_page":
            if mode == "naive":
                pred["doc_type"] = "tax_invoice"
                pred["vendor_name"] = "Acme Services"
                pred["total_amount"] = 0.0
            else:
                pred = {k: None for k in pred}
                pred["doc_type"] = "blank"
                pred["line_items"] = []
                abstained = [
                    "vendor_name",
                    "gstin",
                    "invoice_number",
                    "invoice_date",
                    "subtotal",
                    "cgst",
                    "sgst",
                    "igst",
                    "total_amount",
                ]

        elif scenario == "occluded_total":
            if mode == "naive":
                # Classic silent hallucination on occluded total!
                pred["total_amount"] = self._mutate_digits(gt["total_amount"] or 5000.0, 0.18)
            elif mode == "primary":
                pred["total_amount"] = None
                abstained = ["total_amount"]
            else:
                pred["total_amount"] = None
                abstained = ["total_amount"]

        elif scenario == "skewed_scan":
            # Mild OCR digit flip on one pass, caught by cross-check
            if mode in ("naive", "primary"):
                pred["invoice_date"] = "2026-11-18" if gt.get("invoice_date") != "2026-11-18" else "2026-11-19"
            else:
                pred["invoice_date"] = gt.get("invoice_date")

        elif scenario == "clean_tricky":
            # Occasionally single-pass flips a digit on total or invoice number
            if mode == "naive":
                pred["total_amount"] = self._mutate_digits(gt["total_amount"] or 2500.0, 0.01)

        markdown = self._build_markdown(gt, scenario)
        return ExtractionResult(
            doc_type=pred.get("doc_type"),
            vendor_name=pred.get("vendor_name"),
            gstin=pred.get("gstin"),
            invoice_number=pred.get("invoice_number"),
            invoice_date=pred.get("invoice_date"),
            currency=pred.get("currency", "INR"),
            subtotal=_safe_float(pred.get("subtotal")),
            cgst=_safe_float(pred.get("cgst")),
            sgst=_safe_float(pred.get("sgst")),
            igst=_safe_float(pred.get("igst")),
            total_amount=_safe_float(pred.get("total_amount")),
            line_items=pred.get("line_items") or [],
            abstained_fields=abstained,
            raw_markdown=markdown,
            raw_response=json.dumps(pred),
            latency_ms=420.0 if mode == "naive" else (480.0 if mode == "primary" else 390.0),
            backend=self.name,
        )

    def extract_primary(self, image_path: str | Path, doc_id: str = "") -> ExtractionResult:
        return self._simulate_pass(doc_id, "primary")

    def extract_naive(self, image_path: str | Path, doc_id: str = "") -> ExtractionResult:
        return self._simulate_pass(doc_id, "naive")

    def extract_verify(self, image_path: str | Path, doc_id: str = "") -> ExtractionResult:
        return self._simulate_pass(doc_id, "verify")

    def extract_markdown(self, image_path: str | Path, doc_id: str = "") -> str:
        meta = self.labels_by_id[doc_id]
        return self._build_markdown(meta["ground_truth"], meta.get("scenario", "clean"))
