"""Repeatable evaluation harness for Detecto.

Runs the REAL detector over the demo images (or any directory of images) and
exports one row per image plus the aggregate metrics required by the project
brief.

Usage
-----
    cd backend
    python scripts/evaluate.py                 # uses ../frontend/public/samples
    python scripts/evaluate.py --images DIR --out ../evaluation/test_results.csv
    python scripts/evaluate.py --threshold 0.5 --max-dimension 1280

Metrics produced, with the definition stated explicitly so the numbers can be
audited:

  recall_percent            detected_people / ground_truth_people * 100
                            (the brief calls this "detection accuracy"; it is
                            mathematically recall)
  fp_count / fp_rate        predicted boxes that match no ground-truth person,
                            and that count divided by total predicted boxes
  fp_rate_vs_truth          the same false-positive count divided by the
                            ground-truth person count (both denominators are
                            reported because the brief does not specify one)
  avg_inference_ms          mean of the per-image inference timings
  avg_confidence            mean confidence over ALL valid person detections
                            in the run (per-detection averaging)
  reliability_percent       images processed without error / total images * 100
  precision / f1            computed at a fixed IoU matching threshold

Ground truth comes from evaluation/ground_truth.json, which records the
dataset annotation count per file. Every number printed here comes from an
actual inference run; nothing is estimated or filled in.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import platform
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import get_settings  # noqa: E402
from app.services.detector import PersonDetector  # noqa: E402
from app.utils.image_validation import ImageValidationError, validate_image_bytes  # noqa: E402
from app.utils.preprocessing import prepare_for_inference  # noqa: E402

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent
DEFAULT_IMAGES = REPO_DIR / "frontend" / "public" / "samples"
DEFAULT_GROUND_TRUTH = REPO_DIR / "evaluation" / "ground_truth.json"
DEFAULT_OUT = REPO_DIR / "evaluation" / "test_results.csv"

logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")


def load_ground_truth(path: Path) -> dict[str, dict]:
    if not path.exists():
        return {}
    with path.open() as handle:
        return {entry["file"]: entry for entry in json.load(handle)["images"]}


def iou(box_a, box_b) -> float:
    ax1, ay1, ax2, ay2 = box_a
    bx1, by1, bx2, by2 = box_b
    inter_x1, inter_y1 = max(ax1, bx1), max(ay1, by1)
    inter_x2, inter_y2 = min(ax2, bx2), min(ay2, by2)
    inter_w, inter_h = max(0.0, inter_x2 - inter_x1), max(0.0, inter_y2 - inter_y1)
    intersection = inter_w * inter_h
    if intersection <= 0:
        return 0.0
    area_a = max(0.0, ax2 - ax1) * max(0.0, ay2 - ay1)
    area_b = max(0.0, bx2 - bx1) * max(0.0, by2 - by1)
    union = area_a + area_b - intersection
    return intersection / union if union > 0 else 0.0


def match_boxes(predictions, ground_truth_boxes, threshold=0.5):
    """Greedy one-to-one matching by descending IoU. Returns (tp, fp, fn)."""
    used = set()
    true_positives = 0
    for pred in sorted(predictions, key=lambda p: p.confidence, reverse=True):
        best_index, best_iou = -1, threshold
        for index, gt in enumerate(ground_truth_boxes):
            if index in used:
                continue
            score = iou(pred.bbox, gt)
            if score > best_iou:
                best_index, best_iou = index, score
        if best_index >= 0:
            used.add(best_index)
            true_positives += 1
    false_positives = len(predictions) - true_positives
    false_negatives = len(ground_truth_boxes) - true_positives
    return true_positives, false_positives, false_negatives


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate the Detecto detector.")
    parser.add_argument("--images", type=Path, default=DEFAULT_IMAGES)
    parser.add_argument("--ground-truth", type=Path, default=DEFAULT_GROUND_TRUTH)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--model", default=None)
    parser.add_argument("--threshold", type=float, default=None)
    parser.add_argument("--max-dimension", type=int, default=None)
    parser.add_argument(
        "--imgsz",
        type=int,
        default=None,
        help="Model letterbox size. 640 = fast default, 1280 = better crowd recall.",
    )
    parser.add_argument("--iou", type=float, default=0.5, help="IoU threshold for box matching")
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    settings = get_settings()
    threshold = args.threshold if args.threshold is not None else settings.confidence_threshold
    max_dimension = (
        args.max_dimension if args.max_dimension is not None else settings.inference_max_dimension
    )
    image_size = args.imgsz if args.imgsz is not None else settings.inference_image_size

    if not args.images.is_dir():
        print(f"ERROR: image directory not found: {args.images}", file=sys.stderr)
        return 2

    image_paths = sorted(
        p for p in args.images.iterdir() if p.suffix.lower() in {".jpg", ".jpeg", ".png"}
    )
    if args.limit:
        image_paths = image_paths[: args.limit]
    if not image_paths:
        print(f"ERROR: no JPEG/PNG files in {args.images}", file=sys.stderr)
        return 2

    ground_truth = load_ground_truth(args.ground_truth)

    print(f"Loading model: {args.model or settings.model_path}")
    try:
        detector = PersonDetector.load(
            model_path=args.model or settings.model_path,
            device=settings.model_device,
            confidence_threshold=threshold,
            image_size=image_size,
        )
    except Exception as exc:  # noqa: BLE001
        print(f"ERROR: could not load the model: {exc}", file=sys.stderr)
        return 1

    print(f"Model ready in {detector.loaded_wall_ms:.0f} ms\n")

    rows, failures = [], []
    totals = {
        "detected_people": 0,
        "true_people": 0,
        "predicted_boxes": 0,
        "false_positives": 0,
        "true_positives": 0,
        "false_negatives": 0,
        "confidence_sum": 0.0,
        "confidence_count": 0,
        "inference_ms_sum": 0.0,
        "decode_ms_sum": 0.0,
        "total_ms_sum": 0.0,
    }

    print(f"{'image':<26}{'gt':>4}{'pred':>6}{'conf':>8}{'ms':>9}  notes")
    print("-" * 78)

    for path in image_paths:
        started = time.perf_counter()
        try:
            data = path.read_bytes()
            decoded = validate_image_bytes(data)
            decode_ms = (time.perf_counter() - started) * 1000.0
            prepared = prepare_for_inference(decoded.image, max_dimension)
            result = detector.predict(prepared.array, scale=prepared.scale)
        except (ImageValidationError, Exception) as exc:  # noqa: BLE001
            failures.append((path.name, str(exc)))
            print(f"{path.name:<26}{'-':>4}{'FAIL':>6}  {exc}")
            continue

        total_ms = (time.perf_counter() - started) * 1000.0

        entry = ground_truth.get(path.name, {})
        gt_count = entry.get("expected_people")
        gt_boxes = entry.get("boxes", [])
        note = entry.get("note", "")
        if gt_count is None:
            note = (note + " (no ground truth; excluded from recall)").strip()

        true_positives = false_positives = false_negatives = 0
        if gt_boxes:
            true_positives, false_positives, false_negatives = match_boxes(
                result.detections, gt_boxes, args.iou
            )
            totals["true_positives"] += true_positives
            totals["false_positives"] += false_positives
            totals["false_negatives"] += false_negatives
        elif gt_count == 0:
            false_positives = result.count
            totals["false_positives"] += false_positives

        totals["detected_people"] += result.count
        totals["predicted_boxes"] += result.count
        if gt_count is not None:
            totals["true_people"] += gt_count
        totals["inference_ms_sum"] += result.inference_ms
        totals["decode_ms_sum"] += decode_ms
        totals["total_ms_sum"] += total_ms
        for detection in result.detections:
            totals["confidence_sum"] += detection.confidence
            totals["confidence_count"] += 1

        avg_conf = result.average_confidence
        rows.append(
            {
                "image": path.name,
                "ground_truth_people": gt_count if gt_count is not None else "",
                "detected_people": result.count,
                "matched_people": true_positives if gt_boxes else "",
                "false_positives": false_positives,
                "missed_people": false_negatives if gt_boxes else "",
                "average_confidence": round(avg_conf, 4) if avg_conf is not None else "",
                "inference_ms": round(result.inference_ms, 2),
                "decode_ms": round(decode_ms, 2),
                "total_ms": round(total_ms, 2),
                "image_width": result.image_width,
                "image_height": result.image_height,
                "file_size_bytes": len(data),
                "status": "ok",
                "notes": note,
            }
        )

        print(
            f"{path.name:<26}{gt_count if gt_count is not None else '?':>4}"
            f"{result.count:>6}{avg_conf if avg_conf is not None else 0:>8.2f}"
            f"{result.inference_ms:>9.1f}  {note}"
        )

    processed = len(rows)
    total_images = len(image_paths)

    if processed == 0:
        print("\nERROR: no image was processed successfully.", file=sys.stderr)
        return 1

    recall = (
        totals["detected_people"] / totals["true_people"] * 100 if totals["true_people"] else 0.0
    )
    fp_rate = (
        totals["false_positives"] / totals["predicted_boxes"] * 100
        if totals["predicted_boxes"]
        else 0.0
    )
    fp_rate_vs_truth = (
        totals["false_positives"] / totals["true_people"] * 100 if totals["true_people"] else 0.0
    )
    precision = (
        totals["true_positives"] / (totals["true_positives"] + totals["false_positives"]) * 100
        if (totals["true_positives"] + totals["false_positives"])
        else 0.0
    )
    recall_boxes = (
        totals["true_positives"] / (totals["true_positives"] + totals["false_negatives"]) * 100
        if (totals["true_positives"] + totals["false_negatives"])
        else 0.0
    )
    f1 = (2 * precision * recall_boxes / (precision + recall_boxes)) if (precision + recall_boxes) else 0.0

    summary = {
        "run": {
            "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "model": args.model or settings.model_path,
            "confidence_threshold": threshold,
            "inference_max_dimension": max_dimension,
            "inference_image_size": image_size,
            "iou_match_threshold": args.iou,
            "image_directory": str(args.images),
            "python": platform.python_version(),
            "platform": f"{platform.system()} {platform.release()}",
            "machine": platform.machine(),
            "processor": platform.processor() or "unknown",
            "torch_device": settings.model_device or "auto (cpu)",
        },
        "totals": {
            "images_total": total_images,
            "images_processed": processed,
            "images_failed": len(failures),
            "ground_truth_people": totals["true_people"],
            "detected_people": totals["detected_people"],
            "predicted_boxes": totals["predicted_boxes"],
            "matched_people": totals["true_positives"],
            "false_positives": totals["false_positives"],
            "missed_people": totals["false_negatives"],
        },
        "metrics": {
            "recall_percent": round(recall, 2),
            "false_positive_count": totals["false_positives"],
            "fp_rate_percent_of_predictions": round(fp_rate, 2),
            "fp_rate_percent_of_ground_truth": round(fp_rate_vs_truth, 2),
            "average_inference_ms": round(totals["inference_ms_sum"] / processed, 2),
            "average_decode_ms": round(totals["decode_ms_sum"] / processed, 2),
            "average_total_ms": round(totals["total_ms_sum"] / processed, 2),
            "average_confidence": round(
                totals["confidence_sum"] / totals["confidence_count"], 4
            )
            if totals["confidence_count"]
            else 0.0,
            "reliability_percent": round(processed / total_images * 100, 2),
            "precision_percent_iou50": round(precision, 2),
            "recall_percent_iou50": round(recall_boxes, 2),
            "f1_percent_iou50": round(f1, 2),
        },
        "failures": [{"image": name, "error": error} for name, error in failures],
    }

    args.out.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(rows[0].keys())
    with args.out.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    summary_path = args.out.with_name("test_summary.json")
    with summary_path.open("w") as handle:
        json.dump(summary, handle, indent=2)

    print("\n" + "=" * 78)
    print("AGGREGATE RESULTS (from this run only)")
    print("=" * 78)
    print(f"  images processed        : {processed}/{total_images}  (reliability {summary['metrics']['reliability_percent']}%)")
    print(f"  ground-truth people     : {totals['true_people']}")
    print(f"  people detected         : {totals['detected_people']}")
    print(f"  recall (detection acc.) : {summary['metrics']['recall_percent']}%")
    print(f"  false positives         : {totals['false_positives']} "
          f"({summary['metrics']['fp_rate_percent_of_predictions']}% of predictions, "
          f"{summary['metrics']['fp_rate_percent_of_ground_truth']}% of ground truth)")
    print(f"  avg inference time      : {summary['metrics']['average_inference_ms']} ms/image")
    print(f"  avg decode time         : {summary['metrics']['average_decode_ms']} ms/image")
    print(f"  avg confidence          : {summary['metrics']['average_confidence']}")
    print(f"  precision / recall / F1 : {summary['metrics']['precision_percent_iou50']}% / "
          f"{summary['metrics']['recall_percent_iou50']}% / {summary['metrics']['f1_percent_iou50']}% (IoU {args.iou})")
    if failures:
        print(f"  failures                : {failures}")
    print(f"\n  per-image CSV           : {args.out}")
    print(f"  run summary JSON        : {summary_path}")
    print(f"  hardware                : {summary['run']['platform']} / {summary['run']['machine']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
