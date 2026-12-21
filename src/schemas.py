"""Shared data models for PatramGuard (Track 3: Zero Silent Errors)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class Decision(str, Enum):
    """Per-field or per-document selective prediction decision."""

    AUTO_ACCEPT = "AUTO_ACCEPT"
    ABSTAIN_REVIEW = "ABSTAIN_REVIEW"
    REJECT_RESCAN = "REJECT_RESCAN"


CRITICAL_FIELDS: tuple[str, ...] = (
    "doc_type",
    "vendor_name",
    "gstin",
    "invoice_number",
    "invoice_date",
    "subtotal",
    "cgst",
    "sgst",
    "igst",
    "total_amount",
)


@dataclass
class LineItem:
    description: str
    qty: float
    unit_price: float
    amount: float

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class QualityReport:
    """Deterministic Stage 0 image quality diagnostics."""

    width: int
    height: int
    blur_score: float
    contrast_std: float
    mean_brightness: float
    ink_ratio: float
    skew_angle_deg: float
    quality_score: float  # [0, 1]
    passed: bool
    issues: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ExtractionResult:
    """Raw structured output returned by a Patram 1.5 backend pass."""

    doc_type: Optional[str] = None
    vendor_name: Optional[str] = None
    gstin: Optional[str] = None
    invoice_number: Optional[str] = None
    invoice_date: Optional[str] = None
    currency: Optional[str] = "INR"
    subtotal: Optional[float] = None
    cgst: Optional[float] = None
    sgst: Optional[float] = None
    igst: Optional[float] = None
    total_amount: Optional[float] = None
    line_items: List[Dict[str, Any]] = field(default_factory=list)
    abstained_fields: List[str] = field(default_factory=list)
    raw_markdown: str = ""
    raw_response: str = ""
    latency_ms: float = 0.0
    backend: str = "unknown"

    def get_field(self, name: str) -> Any:
        return getattr(self, name, None)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ExtractionResult":
        allowed = {f for f in cls.__dataclass_fields__}
        filtered = {k: v for k, v in data.items() if k in allowed}
        return cls(**filtered)


@dataclass
class FieldVerdict:
    """Trust score and decision for a single extracted field."""

    field_name: str
    value: Any
    decision: Decision
    trust_score: float  # [0, 1]
    reasons: List[str] = field(default_factory=list)
    signals: Dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["decision"] = self.decision.value
        return d


@dataclass
class GuardReport:
    """Complete PatramGuard audit report for one document."""

    doc_id: str
    image_path: str
    doc_decision: Decision
    doc_trust_score: float
    quality: QualityReport
    primary_extraction: ExtractionResult
    verify_extraction: Optional[ExtractionResult]
    field_verdicts: Dict[str, FieldVerdict]
    rule_issues: List[str]
    total_latency_ms: float
    stage_trace: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "doc_id": self.doc_id,
            "image_path": self.image_path,
            "doc_decision": self.doc_decision.value,
            "doc_trust_score": round(self.doc_trust_score, 4),
            "quality": self.quality.to_dict(),
            "primary_extraction": self.primary_extraction.to_dict(),
            "verify_extraction": (
                self.verify_extraction.to_dict() if self.verify_extraction else None
            ),
            "field_verdicts": {k: v.to_dict() for k, v in self.field_verdicts.items()},
            "rule_issues": self.rule_issues,
            "total_latency_ms": round(self.total_latency_ms, 2),
            "stage_trace": self.stage_trace,
        }
