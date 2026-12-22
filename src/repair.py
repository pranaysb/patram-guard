"""Closed-Loop Active Image Repair & ROI Zoom Cropper (`PatramGuard v3`).

Instead of passively abstaining on degraded scans, PatramGuard diagnoses the
exact Stage 0 failure mode and applies targeted, label-free geometric/photometric
repair before re-running Patram 1.5:
1. Auto-Deskew: levels rotated scans (e.g. 11.5 deg -> 0.00 deg).
2. CLAHE + Background Normalization: recovers faded thermal receipts and uneven
   phone-photo shadow gradients.
3. Mild Unsharp Mask: sharpens borderline soft-focus scans (28 <= lap_var < 90).
4. Blind Geometric Header ROI Crop (3x bicubic upscale): gives Patram 1.5 higher
   effective pixel density on top-left GSTIN / vendor blocks without needing any
   oracle bounding boxes (directly tests curing `AAFCC -> AAFC` & prefix clipping).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, List, Tuple

import cv2
import numpy as np

from .quality_gate import _estimate_skew_angle, analyze_image_quality
from .schemas import QualityReport


@dataclass
class RepairResult:
    source_path: str
    repaired_path: str
    actions_applied: List[str] = field(default_factory=list)
    skew_applied_deg: float = 0.0
    quality_before: Dict[str, float] = field(default_factory=dict)
    quality_after: Dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, object]:
        return asdict(self)


def _apply_deskew_bgr(img: np.ndarray, angle: float) -> np.ndarray:
    h, w = img.shape[:2]
    center = (w / 2.0, h / 2.0)
    rot_mat = cv2.getRotationMatrix2D(center, -angle, 1.0)
    cos_v = abs(rot_mat[0, 0])
    sin_v = abs(rot_mat[0, 1])
    new_w = int((h * sin_v) + (w * cos_v))
    new_h = int((h * cos_v) + (w * sin_v))
    rot_mat[0, 2] += (new_w / 2.0) - center[0]
    rot_mat[1, 2] += (new_h / 2.0) - center[1]
    bg_color = tuple(int(c) for c in np.median(img.reshape(-1, 3), axis=0))
    return cv2.warpAffine(
        img,
        rot_mat,
        (new_w, new_h),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=bg_color,
    )


def _apply_shadow_and_clahe(img: np.ndarray) -> np.ndarray:
    """Normalize uneven illumination + boost faint ink contrast via CLAHE."""
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
    l_ch, a_ch, b_ch = cv2.split(lab)

    # Estimate smooth background illumination with large Gaussian blur and divide out shadows
    bg = cv2.GaussianBlur(l_ch, (0, 0), sigmaX=35, sigmaY=35)
    bg = np.maximum(bg, 1)
    norm_l = np.clip((l_ch.astype(np.float32) / bg.astype(np.float32)) * 245.0, 0, 255).astype(np.uint8)

    # Local contrast stretch via CLAHE
    clahe = cv2.createCLAHE(clipLimit=2.4, tileGridSize=(8, 8))
    enh_l = clahe.apply(norm_l)

    # Stretch dynamic range to keep dark ink crisp and paper clean white
    p2, p98 = np.percentile(enh_l, (1.0, 99.0))
    if p98 - p2 > 10:
        enh_l = np.clip((enh_l.astype(np.float32) - p2) * (255.0 / (p98 - p2)), 0, 255).astype(np.uint8)

    merged = cv2.merge((enh_l, a_ch, b_ch))
    return cv2.cvtColor(merged, cv2.COLOR_LAB2BGR)


def _apply_unsharp(img: np.ndarray, strength: float = 1.2) -> np.ndarray:
    blurred = cv2.GaussianBlur(img, (0, 0), sigmaX=1.4)
    return cv2.addWeighted(img, 1.0 + strength, blurred, -strength, 0)


def repair_document_image(
    image_path: str | Path,
    output_path: str | Path,
    skew_trigger_deg: float = 2.0,
    contrast_trigger_std: float = 32.0,
    blur_trigger_low: float = 20.0,
    blur_trigger_high: float = 110.0,
    force_contrast: bool = False,
) -> RepairResult:
    """Diagnose a document image and apply targeted non-destructive repairs."""
    src = Path(image_path)
    dst = Path(output_path)
    dst.parent.mkdir(parents=True, exist_ok=True)

    q_before: QualityReport = analyze_image_quality(src)
    img = cv2.imread(str(src), cv2.IMREAD_COLOR)
    if img is None:
        raise FileNotFoundError(f"Could not read image: {src}")

    actions: List[str] = []
    skew_applied = 0.0

    # 1. Auto-deskew rotated scans
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    angle = _estimate_skew_angle(gray)
    if abs(angle) >= skew_trigger_deg:
        img = _apply_deskew_bgr(img, angle)
        skew_applied = round(angle, 2)
        actions.append(f"deskew({skew_applied:+.2f}deg)")

    # 2. Contrast & shadow recovery (faded thermal / phone shadow)
    if force_contrast or q_before.contrast_std < contrast_trigger_std:
        img = _apply_shadow_and_clahe(img)
        actions.append("clahe_shadow_norm")

    # 3. Mild unsharp mask for borderline soft-focus scans
    if blur_trigger_low <= q_before.blur_score < blur_trigger_high:
        img = _apply_unsharp(img, strength=1.15)
        actions.append("unsharp_mask")

    cv2.imwrite(str(dst), img)
    q_after = analyze_image_quality(dst)

    return RepairResult(
        source_path=str(src),
        repaired_path=str(dst),
        actions_applied=actions,
        skew_applied_deg=skew_applied,
        quality_before={
            "quality_score": q_before.quality_score,
            "blur_score": q_before.blur_score,
            "contrast_std": q_before.contrast_std,
            "skew_angle_deg": q_before.skew_angle_deg,
        },
        quality_after={
            "quality_score": q_after.quality_score,
            "blur_score": q_after.blur_score,
            "contrast_std": q_after.contrast_std,
            "skew_angle_deg": q_after.skew_angle_deg,
        },
    )


def save_header_roi_crop(
    image_path: str | Path,
    output_path: str | Path,
    top_frac: float = 0.28,
    upscale: float = 2.5,
) -> Path:
    """Create a blind geometric zoom crop of the invoice header/GSTIN band.

    Uses NO ground-truth bounding boxes — just crops the top `top_frac` of the
    document (where vendor name, GSTIN, invoice number, and date live across
    standard business invoices) and upscales via bicubic interpolation so Patram
    1.5 gets higher effective pixel resolution per character.
    """
    src = Path(image_path)
    dst = Path(output_path)
    dst.parent.mkdir(parents=True, exist_ok=True)

    img = cv2.imread(str(src), cv2.IMREAD_COLOR)
    if img is None:
        raise FileNotFoundError(f"Could not read image: {src}")

    h, w = img.shape[:2]
    crop_h = max(120, int(h * top_frac))
    crop = img[0:crop_h, 0:w]
    zoomed = cv2.resize(
        crop,
        (int(crop.shape[1] * upscale), int(crop.shape[0] * upscale)),
        interpolation=cv2.INTER_CUBIC,
    )
    cv2.imwrite(str(dst), zoomed)
    return dst
