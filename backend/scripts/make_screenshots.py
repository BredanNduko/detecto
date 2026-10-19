"""Render annotated detection images with the REAL detector.

Produces the visual evidence stored in screenshots/. Each image is an actual
inference result: the boxes and labels are drawn by app/services/utils from the
detections the model returned, so nothing here is mocked or hand-drawn.

    python scripts/make_screenshots.py
    python scripts/make_screenshots.py --images DIR --out DIR
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import get_settings  # noqa: E402
from app.services.detector import PersonDetector  # noqa: E402
from app.utils.image_validation import validate_image_bytes  # noqa: E402
from app.utils.preprocessing import annotate_image, prepare_for_inference  # noqa: E402

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent
SAMPLES_DIR = REPO_DIR / "frontend" / "public" / "samples"
OUT_DIR = REPO_DIR / "screenshots"

# Chosen to show one person, a small group and a crowd - the three cases a
# reviewer will want to see bounding-box behaviour for.
DEFAULT_TARGETS = ("single_person_01.jpg", "small_group_03.jpg", "crowd_13_c.jpg")


def main() -> int:
    parser = argparse.ArgumentParser(description="Render annotated detection images.")
    parser.add_argument("--images", type=Path, default=SAMPLES_DIR)
    parser.add_argument("--out", type=Path, default=OUT_DIR)
    parser.add_argument("--targets", nargs="*", default=list(DEFAULT_TARGETS))
    parser.add_argument("--threshold", type=float, default=None)
    args = parser.parse_args()

    settings = get_settings()
    threshold = args.threshold if args.threshold is not None else settings.confidence_threshold

    print(f"Loading detector ({settings.model_path}, conf>={threshold})")
    detector = PersonDetector.load(
        model_path=settings.model_path,
        device=settings.model_device,
        confidence_threshold=threshold,
    )
    args.out.mkdir(parents=True, exist_ok=True)

    written = 0
    for name in args.targets:
        path = args.images / name
        if not path.exists():
            print(f"  SKIP {name}: not found", file=sys.stderr)
            continue

        # Go through the same validation + preprocessing path the API uses.
        validated = validate_image_bytes(path.read_bytes())
        prepared = prepare_for_inference(validated.image, settings.inference_max_dimension)
        result = detector.predict(prepared.array, scale=prepared.scale)

        import base64

        encoded = annotate_image(
            validated.image, [(d.bbox, d.confidence) for d in result.detections]
        )
        stem = path.stem
        target = args.out / f"{stem}_detected.jpg"
        target.write_bytes(base64.b64decode(encoded))

        print(
            f"  {target.name:<34} people={result.count:>2} "
            f"avg_conf={result.average_confidence if result.average_confidence is not None else 'n/a'} "
            f"inference={result.inference_ms:.0f} ms"
        )
        written += 1

    print(f"\nWrote {written} annotated image(s) to {args.out}")
    return 0 if written else 1


if __name__ == "__main__":
    raise SystemExit(main())
