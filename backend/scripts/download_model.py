"""Download the pretrained YOLO weights declared by MODEL_PATH.

Run this once before starting the API on a machine where Ultralytics cannot
reach the internet during startup, or to bake the weights into a deployment
image. The API also downloads them automatically on first use.

    python scripts/download_model.py
    python scripts/download_model.py --model yolov8s.pt
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Allow running as a plain script: python scripts/download_model.py
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import get_settings  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Download Detecto model weights.")
    parser.add_argument(
        "--model",
        default=None,
        help="Model name or path (defaults to MODEL_PATH in backend/.env).",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-download even if the file already exists.",
    )
    args = parser.parse_args()

    settings = get_settings()
    model_name = args.model or settings.model_path
    target = Path(model_name)

    if target.exists() and not args.force:
        size_mb = target.stat().st_size / (1024 * 1024)
        print(f"Already present: {target} ({size_mb:.1f} MB). Use --force to re-download.")
        return 0

    try:
        from ultralytics import YOLO
    except ImportError:
        print(
            "ERROR: ultralytics is not installed.\n"
            "Install PyTorch (CPU build) first, then the requirements:\n"
            "  pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu\n"
            "  pip install -r requirements.txt",
            file=sys.stderr,
        )
        return 2

    print(f"Downloading/loading weights: {model_name}")
    try:
        # Constructing YOLO() fetches well-known weights into the working directory.
        model = YOLO(model_name)
    except Exception as exc:  # noqa: BLE001
        print(
            f"ERROR: could not obtain '{model_name}': {exc}\n"
            "If this machine is offline, copy the .pt file here manually from a "
            "machine that has it, or download it from the Ultralytics assets "
            "release page and place it beside backend/.",
            file=sys.stderr,
        )
        return 1

    names = getattr(model, "names", {}) or {}
    person_index = settings.person_class_id
    print("Weights ready.")
    print(f"  classes in model : {len(names)}")
    print(f"  class {person_index}       : {names.get(person_index, 'unknown')}")
    print(f"  task             : {getattr(model, 'task', 'detect')}")
    if names.get(person_index, "").lower() != "person":
        print(
            f"WARNING: PERSON_CLASS_ID={person_index} is not 'person' in this model. "
            "Adjust PERSON_CLASS_ID in backend/.env.",
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
