# Evaluation notes

How the numbers in `README.md` were produced, and what would make them invalid.

## What was actually run

Two complete evaluation runs over the 12 bundled demo images:

| Run | Command | Model | conf | imgsz |
|---|---|---|---|---|
| A | `python scripts/evaluate.py --imgsz 640` | `yolov8n.pt` | 0.5 | 640 |
| B | `python scripts/evaluate.py --imgsz 1280 --out ../evaluation/test_results_imgsz1280.csv` | `yolov8n.pt` | 0.5 | 1280 |

Both runs wrote a per-image CSV. `evaluation/test_summary.json` holds **Run A** (the
shipped default configuration), because `--out` also decides where the summary is
written and Run A was re-run last. Run B's per-image results are in
`test_results_imgsz1280.csv`; its aggregates are recorded in `README.md` section 14.
Re-run either command to reproduce its numbers.

## Hardware and software

Recorded in `test_summary.json` under `run`:

- OS: Linux 6.18.15, x86_64
- CPU inference only (`test_summary.json` reports `torch_device: "auto (cpu)"`)
- Python 3.12.3
- `torch 2.14.1+cpu`, `ultralytics 8.4.176`

Timing figures are only comparable on the same hardware and the same `imgsz`.
A GPU run or a different `imgsz` will produce different milliseconds.

## Ground truth

Generated from the source dataset's own annotation file:

```bash
python scripts/make_ground_truth.py --annotations /path/to/instances_val2017.json
```

Rules applied:

1. Only `category_id` matching `person` is counted.
2. Only instances with `iscrowd = 0` are counted as individuals.
3. Crowd-labelled regions are excluded from the denominator, and the excluded count
   is written into the image's `note` field rather than being silently dropped.
4. COCO stores boxes as `[x, y, width, height]`; they are converted to
   `[x1, y1, x2, y2]` to match the API's format.

Totals: 47 ground-truth people across 12 images (39 of them in the three 13-person
crowd images).

## Metric definitions

- **Recall** = detected people ÷ ground-truth people × 100.
- **False positives** = predicted boxes matching no ground-truth person at IoU ≥ 0.5,
  using greedy one-to-one matching in descending confidence order. On zero-person
  images every prediction is a false positive.
- **FP rate, two denominators** = FP ÷ predictions, and FP ÷ ground-truth people.
- **Average inference time** = mean of model-call durations, excluding decode,
  preprocessing, annotation and HTTP.
- **Average confidence** = mean over all valid person detections (per-detection
  averaging, applied consistently in the API, the tests and here).
- **Reliability** = images processed without error ÷ total images × 100.

## Results summary

| Metric | Target | Run A (640) | Run B (1280) |
|---|---|---|---|
| Recall | ≥ 85% | 72.34% | 82.98% |
| False positives | ≤ 10% | 20.59% / 14.89% | 15.38% / 12.77% |
| Average inference | ≤ 1.5 s | 218.93 ms | 510.75 ms |
| Average confidence | ≥ 0.7 | 0.7111 | 0.7011 |
| Reliability | 100% | 100% | 100% |
| Precision @IoU0.5 | — | 79.41% | 84.62% |
| F1 @IoU0.5 | — | 66.67% | 76.74% |

**Recall and false-positive targets are not met by `yolov8n`.** The shortfall is
concentrated in the three crowd images, which hold 39 of 47 ground-truth people.

## Observations worth keeping

- **Warm-up dominates the first image.** `crowd_13_a.jpg` (the first alphabetically)
  took 1406 ms at imgsz 640 while every other image took 88–162 ms. Lazy graph
  initialisation, not the image content, explains it. Excluding the first image,
  mean inference at imgsz 640 is roughly 110 ms.
- **More resolution is not monotonically better.** `small_group_03.jpg` goes 3 GT →
  2 detected at imgsz 640 → 1 detected at imgsz 1280.
- **`imgsz 1280` over-counts once** (`crowd_13_c.jpg`: 14 predicted vs 13 annotated).
- **All zero-person images stayed at zero** in both runs — no false positives on the
  five no-people images at either resolution. The false positives all come from
  counting errors on populated images.
- **Confidence margin is thin.** 0.7111 vs a 0.7 target. A slightly different
  threshold or a GPU/CPU difference could flip this; it should not be treated as a
  comfortable pass.

## Reproducing

```bash
cd backend
source .venv/bin/activate
python scripts/make_ground_truth.py --annotations /path/to/instances_val2017.json
python scripts/evaluate.py --imgsz 640
python scripts/evaluate.py --imgsz 1280 --out ../evaluation/test_results_imgsz1280.csv
```

## What would invalidate these numbers

- Changing `CONFIDENCE_THRESHOLD`, `IMGSZ` or `INFERENCE_MAX_DIMENSION` without
  re-running.
- Substituting images in `frontend/public/samples/` while keeping the old
  `ground_truth.json` — the counts would no longer correspond to the files.
- Comparing these milliseconds against a GPU run or a different machine.

## Not measured

- Video or multi-frame throughput (no video path exists in this build).
- Unique-individual counting (requires tracking, which is not implemented).
- Behaviour under concurrent requests.
