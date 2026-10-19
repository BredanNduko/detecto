"""Image preparation and annotation helpers.

Preprocessing is intentionally minimal: convert to RGB and downscale if the
image exceeds ``INFERENCE_MAX_DIMENSION``. Anything more aggressive (contrast
stretching, denoising, letterboxing) tends to *reduce* detection quality, so it
is left out. The scale factor is returned so bounding boxes can be mapped back
to original-image coordinates.
"""

from __future__ import annotations

import base64
import io
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageDraw

# Distinct but unobtrusive accent colours, cycled per detection so adjacent
# people in a crowd remain visually separable.
BOX_COLORS = (
    (29, 78, 216),    # blue
    (16, 185, 129),   # green
    (245, 158, 11),   # amber
    (239, 68, 68),    # red
    (139, 92, 246),   # purple
    (20, 184, 166),   # teal
)


@dataclass(frozen=True)
class PreparedImage:
    """An image ready for inference, plus how to map results back."""

    array: np.ndarray           # RGB, HWC, uint8
    scale: float                # array_dim / original_dim
    original_width: int
    original_height: int
    resized: bool


def prepare_for_inference(image: Image.Image, max_dimension: int) -> PreparedImage:
    """Convert to RGB and downscale so the longest side is <= ``max_dimension``.

    ``scale`` is the factor applied to the original image; dividing a box
    coordinate by it restores the original coordinate space.
    """
    rgb = image.convert("RGB")
    original_width, original_height = rgb.size

    longest = max(original_width, original_height)
    if max_dimension > 0 and longest > max_dimension:
        scale = max_dimension / float(longest)
        new_size = (
            max(1, int(round(original_width * scale))),
            max(1, int(round(original_height * scale))),
        )
        rgb = rgb.resize(new_size, Image.Resampling.LANCZOS)
        resized = True
        # Recompute from the real output size so rounding never misplaces boxes.
        actual_scale = new_size[0] / float(original_width)
    else:
        actual_scale = 1.0
        resized = False

    return PreparedImage(
        array=np.asarray(rgb, dtype=np.uint8),
        scale=actual_scale,
        original_width=original_width,
        original_height=original_height,
        resized=resized,
    )


def clamp_box(
    box: tuple[float, float, float, float], width: int, height: int
) -> list[float]:
    """Clamp a box to the image and return it as a rounded [x1, y1, x2, y2]."""
    x1, y1, x2, y2 = box
    x1 = min(max(0.0, x1), float(width))
    y1 = min(max(0.0, y1), float(height))
    x2 = min(max(0.0, x2), float(width))
    y2 = min(max(0.0, y2), float(height))
    # Normalise in case the model emitted reversed corners.
    if x2 < x1:
        x1, x2 = x2, x1
    if y2 < y1:
        y1, y2 = y2, y1
    return [round(x1, 2), round(y1, 2), round(x2, 2), round(y2, 2)]


def annotate_image(
    image: Image.Image,
    boxes: list[tuple[list[float], float]],
    *,
    jpeg_quality: int = 85,
) -> str:
    """Draw boxes + labels and return a base64 JPEG string.

    ``boxes`` is a list of ``(bbox, confidence)`` in original image coordinates.
    """
    canvas = image.convert("RGB").copy()
    draw = ImageDraw.Draw(canvas)
    # Scale stroke weights so labels stay legible on both small and large images.
    longest = max(canvas.size)
    stroke = max(2, round(longest / 320))
    font_size = max(12, round(longest / 45))

    font = _load_font(font_size)

    for index, (bbox, confidence) in enumerate(boxes):
        color = BOX_COLORS[index % len(BOX_COLORS)]
        x1, y1, x2, y2 = bbox
        draw.rectangle([x1, y1, x2, y2], outline=color, width=stroke)

        label = f"person {confidence:.2f}"
        text_box = draw.textbbox((0, 0), label, font=font)
        text_w = text_box[2] - text_box[0]
        text_h = text_box[3] - text_box[1]
        pad = max(2, stroke)
        # Flip the label inside the box when it would run off the top edge.
        label_y = y1 - text_h - 2 * pad
        if label_y < 0:
            label_y = y1 + pad
        draw.rectangle(
            [x1, label_y, x1 + text_w + 2 * pad, label_y + text_h + 2 * pad],
            fill=color,
        )
        draw.text((x1 + pad, label_y + pad - text_box[1]), label, fill=(255, 255, 255), font=font)

    buffer = io.BytesIO()
    canvas.save(buffer, format="JPEG", quality=jpeg_quality)
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def _load_font(size: int):
    """Best-effort scalable font, falling back to Pillow's bitmap default."""
    from PIL import ImageFont

    for name in ("DejaVuSans.ttf", "LiberationSans-Regular.ttf", "Arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow < 10.1
        return ImageFont.load_default()
