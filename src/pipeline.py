"""PatramGuard: 4-Stage Zero-Silent-Errors Pipeline for Patram 1.5.

Stage 0: Deterministic Image Quality Gate (OpenCV)
Stage 1: Patram 1.5 Primary Structured Extraction (OCR 3.0 JSON + native abstention)
Stage 2: Independent Cross-Check & OCR Markdown Grounding (Patram 1.5)
Stage 3: Deterministic Indian GST, Arithmetic & Cross-Field Invariant Rules
Stage 4: Calibrated Trust Scorer & Selective Abstention Policy
"""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from .backends import PatramBackend
from .quality_gate import analyze_image_quality
from .schemas import (
    CRITICAL_FIELDS,
    Decision,
    ExtractionResult,
    FieldVerdict,
    GuardReport,
)
from .validators import check_grounding, validate_extraction


def _values_agree(field_name: str, a: Any, b: Any, tol: float = 0.5) -> bool:
    """Compare two extracted values with type-appropriate normalization."""
    if a is None or b is None:
        return False
    if field_name in {"subtotal", "cgst", "sgst", "igst", "total_amount"}:
        try:
            return abs(float(a) - float(b)) <= tol
        except (TypeError, ValueError):
            return False
    na = re.sub(r"[^a-z0-9]", "", str(a).lower())
    nb = re.sub(r"[^a-z0-9]", "", str(b).lower())
    if not na or not nb:
        return False
    return na == nb


class PatramGuard:
    """Zero-silent-errors verification & selective abstention wrapper around Patram 1.5."""

    def __init__(
        self,
        backend: PatramBackend,
        expected_doc_type: str = "tax_invoice",
        accept_threshold: float = 0.80,
        enable_dual_prompt: bool = True,
        enable_grounding: bool = True,
        enable_rules: bool = True,
        enable_quality_gate: bool = True,
        enable_skew_veto: bool = True,
        skew_veto_deg: float = 8.0,
        math_tolerance: float = 1.0,
    ):
        self.backend = backend
        self.expected_doc_type = expected_doc_type
        self.accept_threshold = accept_threshold
        self.enable_dual_prompt = enable_dual_prompt
        self.enable_grounding = enable_grounding
        self.enable_rules = enable_rules
        self.enable_quality_gate = enable_quality_gate
        self.enable_skew_veto = enable_skew_veto
        self.skew_veto_deg = skew_veto_deg
        self.math_tolerance = math_tolerance

    def run(self, image_path: str | Path, doc_id: str = "") -> GuardReport:
        t0 = time.perf_counter()
        trace: List[str] = []

        # Stage 0: Deterministic Image Quality Gate
        quality = analyze_image_quality(image_path)
        trace.append(
            f"stage0_quality(score={quality.quality_score:.2f},passed={quality.passed},"
            f"issues={quality.issues})"
        )

        # Short-circuit severe garbage images so VLM cannot hallucinate on blank/defocused scans
        if self.enable_quality_gate and not quality.passed:
            empty_ext = ExtractionResult(
                doc_type="unreadable",
                abstained_fields=list(CRITICAL_FIELDS),
                backend=self.backend.name,
            )
            verdicts = {
                f: FieldVerdict(
                    field_name=f,
                    value=None,
                    decision=Decision.REJECT_RESCAN,
                    trust_score=0.0,
                    reasons=["stage0_severe_quality_failure"] + list(quality.issues),
                    signals={"quality": quality.quality_score},
                )
                for f in CRITICAL_FIELDS
            }
            trace.append("short_circuit_reject_rescan")
            return GuardReport(
                doc_id=doc_id,
                image_path=str(image_path),
                doc_decision=Decision.REJECT_RESCAN,
                doc_trust_score=0.0,
                quality=quality,
                primary_extraction=empty_ext,
                verify_extraction=None,
                field_verdicts=verdicts,
                rule_issues=list(quality.issues),
                total_latency_ms=(time.perf_counter() - t0) * 1000.0,
                stage_trace=trace,
            )

        # Stage 1: Primary Patram 1.5 Extraction (OCR 3.0 JSON + native abstention)
        primary = self.backend.extract_primary(image_path, doc_id=doc_id)
        trace.append(
            f"stage1_primary(backend={primary.backend},abstained={primary.abstained_fields})"
        )

        # Stage 2: Independent Cross-Check & OCR Markdown Grounding
        verify: Optional[ExtractionResult] = None
        if self.enable_dual_prompt:
            verify = self.backend.extract_verify(image_path, doc_id=doc_id)
            trace.append(f"stage2_verify(abstained={verify.abstained_fields})")

        markdown = primary.raw_markdown
        if self.enable_grounding and not markdown:
            markdown = self.backend.extract_markdown(image_path, doc_id=doc_id)
            primary.raw_markdown = markdown
            trace.append(f"stage2_grounding_md(chars={len(markdown)})")

        # Stage 3: Deterministic Domain & Cross-Field Rules
        field_issues: Dict[str, List[str]] = {}
        doc_issues: List[str] = []
        if self.enable_rules:
            field_issues, doc_issues = validate_extraction(
                primary,
                expected_doc_type=self.expected_doc_type,
                tolerance=self.math_tolerance,
            )
            trace.append(f"stage3_rules(doc_issues={len(doc_issues)})")

        # Stage 4: Calibrated Trust Scoring & Selective Abstention
        verdicts: Dict[str, FieldVerdict] = {}
        primary_abstained = set(primary.abstained_fields or [])
        verify_abstained = set(verify.abstained_fields or []) if verify else set()

        for fname in CRITICAL_FIELDS:
            val = primary.get_field(fname)
            reasons: List[str] = []
            signals: Dict[str, float] = {}

            # Signal 1: Quality score
            q_sig = quality.quality_score if self.enable_quality_gate else 1.0
            signals["quality"] = round(q_sig, 4)
            if self.enable_quality_gate and quality.issues:
                reasons.extend(quality.issues)

            # Signal 2: Native abstention
            abstained = (fname in primary_abstained) or (val is None)
            if fname in primary_abstained:
                reasons.append("patram_primary_abstained")
            elif val is None:
                reasons.append("value_missing")
            signals["not_abstained"] = 0.0 if abstained else 1.0

            # Signal 3: Dual-prompt agreement
            if self.enable_dual_prompt and verify is not None:
                v_val = verify.get_field(fname)
                if fname in verify_abstained or v_val is None:
                    agree_sig = 0.0
                    reasons.append("patram_verify_abstained")
                elif _values_agree(fname, val, v_val):
                    agree_sig = 1.0
                else:
                    agree_sig = 0.0
                    reasons.append(f"dual_prompt_disagreement(primary={val},verify={v_val})")
            else:
                agree_sig = 1.0
            signals["dual_agreement"] = agree_sig

            # Signal 4: Deterministic domain rule pass
            f_rule_errs = field_issues.get(fname, [])
            rule_sig = 0.0 if f_rule_errs else 1.0
            signals["rules_passed"] = rule_sig
            reasons.extend(f_rule_errs)

            # Signal 5: Grounding in OCR 3.0 Markdown
            if self.enable_grounding:
                ground_sig = check_grounding(fname, val, markdown)
                if val is not None and ground_sig < 0.6:
                    reasons.append(f"weak_ocr_grounding({ground_sig:.2f})")
            else:
                ground_sig = 1.0
            signals["grounding"] = round(ground_sig, 4)

            # Signal 5b: Geometric skew risk on unchecksummed free-text fields
            # Empirically motivated by real Patram 1.5 rotated-scan prefix truncation
            # ('Kaveri' -> 'Veri', 'Malabar' -> 'Bar') appearing across all prompt passes.
            skew_veto_hit = False
            if (
                self.enable_skew_veto
                and fname in {"vendor_name", "invoice_number"}
                and abs(quality.skew_angle_deg) > self.skew_veto_deg
            ):
                skew_veto_hit = True
                reasons.append(f"skew_risk_requires_deskew(angle={quality.skew_angle_deg:.1f}deg)")

            # Weighted calibrated trust score
            trust = (
                0.15 * q_sig
                + 0.25 * signals["not_abstained"]
                + 0.25 * agree_sig
                + 0.25 * rule_sig
                + 0.10 * ground_sig
            )

            # Hard safety veto: never AUTO_ACCEPT if abstained, rule failed, disagreed, or skew-risky
            hard_veto = (
                abstained
                or skew_veto_hit
                or (self.enable_rules and not rule_sig)
                or (self.enable_dual_prompt and agree_sig < 1.0)
                or (self.enable_grounding and ground_sig < 0.5)
            )
            if hard_veto:
                trust = min(trust, 0.55)

            if fname == "doc_type" and f_rule_errs and "mismatch" in " ".join(f_rule_errs):
                decision = Decision.REJECT_RESCAN
            elif (not hard_veto) and trust >= self.accept_threshold:
                decision = Decision.AUTO_ACCEPT
            else:
                decision = Decision.ABSTAIN_REVIEW

            verdicts[fname] = FieldVerdict(
                field_name=fname,
                value=val,
                decision=decision,
                trust_score=round(trust, 4),
                reasons=sorted(set(reasons)),
                signals=signals,
            )

        # Document-level decision rolls up from field verdicts
        trust_scores = [v.trust_score for v in verdicts.values()]
        doc_trust = sum(trust_scores) / len(trust_scores) if trust_scores else 0.0

        if verdicts["doc_type"].decision == Decision.REJECT_RESCAN:
            doc_decision = Decision.REJECT_RESCAN
        elif all(v.decision == Decision.AUTO_ACCEPT for v in verdicts.values()):
            doc_decision = Decision.AUTO_ACCEPT
        else:
            doc_decision = Decision.ABSTAIN_REVIEW

        total_ms = (time.perf_counter() - t0) * 1000.0 + primary.latency_ms + (
            verify.latency_ms if verify else 0.0
        )
        trace.append(
            f"stage4_verdict(doc_decision={doc_decision.value},trust={doc_trust:.3f})"
        )

        return GuardReport(
            doc_id=doc_id,
            image_path=str(image_path),
            doc_decision=doc_decision,
            doc_trust_score=round(doc_trust, 4),
            quality=quality,
            primary_extraction=primary,
            verify_extraction=verify,
            field_verdicts=verdicts,
            rule_issues=doc_issues,
            total_latency_ms=round(total_ms, 2),
            stage_trace=trace,
        )
