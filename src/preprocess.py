"""Stage 0 Preprocessing: Automatic Document Deskew.

Corrects rotated scans detected by `quality_gate.analyze_image_quality()`.
Motivated by our empirical finding on real `bharatgenai/Patram1.5-7B` traces:
under an 11.5-degree rotation, Patram's patch encoder clipped leading characters
of left-aligned free-text fields (e.g., 'Kaveri' -> 'Veri', 'Malabar' -> 'Bar')
consistently across all prompt passes.
"""

from __future__ import annotations

from pathlib import Path
from typing import Tuple

import cv2
import numpy as np

from .quality_gate import _estimate_skew_angle


def deskew_image(
    image_path: str | Path,
    output_path: str | Path | None = None,
    min_angle_deg: float = 1.5,
) -> Tuple[np.ndarray, float]:
    """Deskew a document image if estimated skew exceeds `min_angle_deg`.

    Returns:
        (corrected_bgr_image, applied_angle_deg)
    """
    img = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
    if img is None:
        raise FileNotFoundError(f"Could not read image: {image_path}")

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    angle = _estimate_skew_angle(gray)

    if abs(angle) < min_angle_deg:
        if output_path is not None:
            Path(output_path).parent.mkdir(parents=True, exist_ok=True)
            cv2.imwrite(str(output_path), img)
        return img, 0.0

    # OpenCV minAreaRect angle sign convention: rotate by -angle to level text
    h, w = img.shape[:2]
    center = (w / 2.0, h / 2.0)
    rot_mat = cv2.getRotationMatrix2D(center, -angle, 1.0)
    cos_v = abs(rot_mat[0, 0])
    sin_v = abs(rot_mat[0, 1])
    new_w = int((h * sin_v) + (w * cos_v))
    new_h = int((h * cos_v) + (w * sin_v))
    rot_mat[0, 2] += (new_w / 2.0) - center[0]
    rot_mat[1, 2] += (new_h / 2.0) - center[1]

    # Sample border color from image median (keeps paper tone natural)
    bg_color = tuple(int(c) for c in np.median(img.reshape(-1, 3), axis=0))
    deskewed = cv2.warpAffine(
        img,
        rot_mat,
        (new_w, new_h),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=bg_color,
    )

    if output_path is not None:
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(output_path), deskewed)

    return deskewed, round(angle, 2)
