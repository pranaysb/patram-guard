"""Stage 0: Deterministic Image Quality Gate.

Catches unreadable, blurred, blank, faded, low-resolution, or severely skewed
document scans *before* VLM hallucinations can become silent errors.
"""

from __future__ import annotations

from pathlib import Path
from typing import List

import cv2
import numpy as np

from .schemas import QualityReport


def _estimate_skew_angle(gray: np.ndarray) -> float:
    """Estimate dominant text skew angle in degrees using minAreaRect on ink pixels."""
    # Invert so text is bright foreground
    inv = cv2.bitwise_not(gray)
    _, thresh = cv2.threshold(inv, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
    coords = np.column_stack(np.where(thresh > 0))
    if coords.shape[0] < 500:
        return 0.0
    # Subsample for speed on large images
    if coords.shape[0] > 20000:
        rng = np.random.default_rng(0)
        idx = rng.choice(coords.shape[0], 20000, replace=False)
        coords = coords[idx]
    angle = cv2.minAreaRect(coords.astype(np.float32))[-1]
    if angle < -45:
        angle = 90 + angle
    elif angle > 45:
        angle = angle - 90
    return float(angle)


def analyze_image_quality(
    image_path: str | Path,
    min_width: int = 500,
    min_height: int = 500,
    min_blur_score: float = 55.0,
    min_contrast_std: float = 20.0,
    min_ink_ratio: float = 0.008,
    max_skew_deg: float = 8.0,
) -> QualityReport:
    """Analyze document image quality and return a structured diagnostic report."""
    path = Path(image_path)
    img = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    if img is None:
        return QualityReport(
            width=0,
            height=0,
            blur_score=0.0,
            contrast_std=0.0,
            mean_brightness=0.0,
            ink_ratio=0.0,
            skew_angle_deg=0.0,
            quality_score=0.0,
            passed=False,
            issues=["unreadable_image_file"],
        )

    height, width = img.shape[:2]
    blur_score = float(cv2.Laplacian(img, cv2.CV_64F).var())
    contrast_std = float(np.std(img))
    mean_brightness = float(np.mean(img))

    # Ink ratio: fraction of pixels significantly darker than background median
    bg_median = float(np.median(img))
    ink_ratio = float(np.mean(img < (bg_median - 30.0)))

    skew_angle = _estimate_skew_angle(img)

    issues: List[str] = []
    penalties = 0.0

    if width < min_width or height < min_height:
        issues.append(f"low_resolution({width}x{height})")
        penalties += 0.35

    if ink_ratio < min_ink_ratio:
        issues.append(f"blank_or_empty_page(ink={ink_ratio:.4f})")
        penalties += 0.85

    if blur_score < min_blur_score:
        # Scale penalty sharply for very blurry scans
        severity = max(0.0, min(1.0, (min_blur_score - blur_score) / min_blur_score))
        issues.append(f"blurry_scan(lap_var={blur_score:.1f})")
        penalties += 0.35 + 0.35 * severity

    if contrast_std < min_contrast_std:
        issues.append(f"low_contrast(std={contrast_std:.1f})")
        penalties += 0.45

    if mean_brightness < 80.0:
        issues.append(f"underexposed(mean={mean_brightness:.1f})")
        penalties += 0.25
    elif mean_brightness > 251.5 and ink_ratio < 0.015:
        issues.append(f"overexposed_or_washed_out(mean={mean_brightness:.1f})")
        penalties += 0.35

    if abs(skew_angle) > max_skew_deg:
        issues.append(f"high_skew(angle={skew_angle:.1f}deg)")
        penalties += 0.20

    quality_score = max(0.0, min(1.0, 1.0 - penalties))
    # Hard reject only on severe quality failures (blank, unreadable, extreme blur/fade)
    severe = (
        ink_ratio < min_ink_ratio
        or blur_score < 28.0
        or contrast_std < 13.0
        or width < 320
        or height < 320
    )
    passed = not severe

    return QualityReport(
        width=width,
        height=height,
        blur_score=round(blur_score, 2),
        contrast_std=round(contrast_std, 2),
        mean_brightness=round(mean_brightness, 2),
        ink_ratio=round(ink_ratio, 5),
        skew_angle_deg=round(skew_angle, 2),
        quality_score=round(quality_score, 4),
        passed=passed,
        issues=issues,
    )
