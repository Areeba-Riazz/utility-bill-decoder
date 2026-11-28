"""
imaging.py — Bill image preprocessing and tile generation.

Steps:
1. Open with Pillow → EXIF transpose → convert to RGB
2. Deskew (if ENABLE_DESKEW): OpenCV Hough-based angle estimation; only rotate if |angle| 0.5°–15°
3. Resize: long side ≤ IMAGE_MAX_SIDE_PX; upscale if long side < 1400px
4. Light CLAHE contrast normalization (no binarization)
5. Encode as PNG (lossless)
6. make_tiles: overlapping half-crops for the repair pass

Corrupt/unsupported images → BillImageError (never crashes the batch).
"""
from __future__ import annotations

import io
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from billdecoder.errors import BillImageError

logger = logging.getLogger("billdecoder.imaging")

_SUPPORTED_SUFFIXES = {".png", ".jpg", ".jpeg"}


@dataclass
class Tile:
    label: str        # "top", "bottom", "left", "right"
    data: bytes
    mime_type: str    # "image/png"


def _open_image(path: Path):
    """Open and EXIF-transpose an image. Returns a PIL Image."""
    try:
        from PIL import Image, ImageOps
        img = Image.open(path)
        img = ImageOps.exif_transpose(img)
        return img.convert("RGB")
    except Exception as exc:
        raise BillImageError(f"Cannot open image {path}: {exc}") from exc


def _deskew(img, max_angle: float = 15.0, min_angle: float = 0.5):
    """
    Estimate and correct small rotation using OpenCV Hough lines.

    Only rotates if |angle| is between min_angle and max_angle degrees.
    Returns original image on any failure.
    """
    try:
        import cv2
        import numpy as np
        from PIL import Image

        arr = np.array(img)
        gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
        # Threshold
        _, thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
        # Hough line transform
        lines = cv2.HoughLinesP(
            thresh, 1, np.pi / 180, threshold=100,
            minLineLength=arr.shape[1] // 5, maxLineGap=20
        )
        if lines is None or len(lines) < 5:
            return img

        angles = []
        for line in lines:
            x1, y1, x2, y2 = line[0]
            angle = np.degrees(np.arctan2(y2 - y1, x2 - x1))
            if abs(angle) < 45:  # near horizontal
                angles.append(angle)

        if not angles:
            return img

        median_angle = float(np.median(angles))
        if not (min_angle <= abs(median_angle) <= max_angle):
            return img

        logger.debug(f"Deskewing by {median_angle:.2f}°")
        img_rotated = img.rotate(-median_angle, expand=True, fillcolor=(255, 255, 255))
        return img_rotated

    except Exception as exc:
        logger.debug(f"Deskew failed (non-fatal): {exc}")
        return img


def _resize(img, max_side: int = 2400, min_side: int = 1400, upscale_factor: float = 1.5):
    """
    Resize image so long side ≤ max_side.
    Upscale if long side < min_side (by upscale_factor, capped at max_side).
    """
    from PIL import Image

    w, h = img.size
    long_side = max(w, h)

    if long_side < min_side:
        factor = min(upscale_factor, max_side / long_side)
        new_w = int(w * factor)
        new_h = int(h * factor)
        img = img.resize((new_w, new_h), Image.LANCZOS)
    elif long_side > max_side:
        factor = max_side / long_side
        new_w = int(w * factor)
        new_h = int(h * factor)
        img = img.resize((new_w, new_h), Image.LANCZOS)

    return img


def _clahe_normalize(img):
    """
    Apply CLAHE contrast-limited adaptive histogram equalization per channel.
    Light normalization only — does NOT binarize.
    """
    try:
        import cv2
        import numpy as np
        from PIL import Image

        arr = np.array(img)
        # Work in LAB for better results
        lab = cv2.cvtColor(arr, cv2.COLOR_RGB2LAB)
        l, a, b = cv2.split(lab)
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        l_eq = clahe.apply(l)
        lab_eq = cv2.merge([l_eq, a, b])
        rgb = cv2.cvtColor(lab_eq, cv2.COLOR_LAB2RGB)
        return Image.fromarray(rgb)
    except Exception as exc:
        logger.debug(f"CLAHE failed (non-fatal): {exc}")
        return img


def _to_png_bytes(img) -> bytes:
    """Encode PIL image as PNG bytes."""
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=False)
    return buf.getvalue()


def preprocess(
    path: str | Path,
    deskew: bool = True,
    max_side: int = 2400,
) -> tuple[bytes, str]:
    """
    Load, preprocess, and return (png_bytes, mime_type) for a bill image.

    Raises BillImageError on corrupt/unsupported files.
    """
    p = Path(path)
    if p.suffix.lower() not in _SUPPORTED_SUFFIXES:
        raise BillImageError(
            f"Unsupported image format: {p.suffix!r}. Supported: {_SUPPORTED_SUFFIXES}"
        )

    img = _open_image(p)

    if deskew:
        img = _deskew(img)

    img = _resize(img, max_side=max_side)
    img = _clahe_normalize(img)

    png_bytes = _to_png_bytes(img)
    logger.debug(f"Preprocessed {p.name}: {img.size[0]}×{img.size[1]} px, {len(png_bytes)//1024} KB")
    return png_bytes, "image/png"


def make_tiles(image_bytes: bytes, upscale: float = 1.3) -> list[Tile]:
    """
    Produce 4 overlapping crops of the bill for the repair pass.

    Each tile is upscaled for better text visibility.
    Labels: "top", "bottom", "left", "right"
    """
    try:
        from PIL import Image

        img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
        w, h = img.size
        tiles = []

        crop_defs = [
            ("top",    (0, 0, w, int(h * 0.55))),
            ("bottom", (0, int(h * 0.45), w, h)),
            ("left",   (0, 0, int(w * 0.55), h)),
            ("right",  (int(w * 0.45), 0, w, h)),
        ]

        for label, box in crop_defs:
            crop = img.crop(box)
            cw, ch = crop.size
            new_w = int(cw * upscale)
            new_h = int(ch * upscale)
            crop_up = crop.resize((new_w, new_h), Image.LANCZOS)
            tile_bytes = _to_png_bytes(crop_up)
            tiles.append(Tile(label=label, data=tile_bytes, mime_type="image/png"))

        return tiles
    except Exception as exc:
        logger.warning(f"make_tiles failed (returning empty): {exc}")
        return []
