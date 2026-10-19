"""Build evaluation/ground_truth.json from the COCO val2017 annotations.

Ground truth is not typed by hand: it is extracted from the source dataset's own
annotation file, so every expected count and box can be traced back to COCO.

    python scripts/make_ground_truth.py --annotations /path/to/instances_val2017.json

Only non-crowd ("iscrowd" = 0) person instances are used. Crowd-labelled
regions are not individual people, so including them would corrupt the recall
denominator. Crowd box counts are recorded separately in each entry's note.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent
SAMPLES_DIR = REPO_DIR / "frontend" / "public" / "samples"
DEFAULT_OUT = REPO_DIR / "evaluation" / "ground_truth.json"
# Searched in order; the first existing file is used when --annotations is not
# given, so the script works wherever the archive was unpacked.
ANNOTATION_CANDIDATES = (
    Path("/tmp/annotations/instances_val2017.json"),
    BACKEND_DIR / "data" / "instances_val2017.json",
    Path.home() / "annotations" / "instances_val2017.json",
    Path("/home/user/annotations/instances_val2017.json"),
    REPO_DIR / "evaluation" / "instances_val2017.json",
)
DEFAULT_ANNOTATIONS = next(
    (p for p in ANNOTATION_CANDIDATES if p.exists()), ANNOTATION_CANDIDATES[0]
)

# Shipped sample file -> COCO val2017 image id. Chosen to span the range the
# brief asks for: none, one, small groups, crowds, occlusion, varied resolution.
SAMPLE_TO_COCO_ID = {
    "single_person_01.jpg": 7088,
    "two_people_01.jpg": 11051,
    "two_people_02.jpg": 139,
    "small_group_03.jpg": 8021,
    "crowd_13_a.jpg": 4134,
    "crowd_13_b.jpg": 5001,
    "crowd_13_c.jpg": 18380,
    "no_people_01.jpg": 285,
    "no_people_02.jpg": 2157,
    "no_people_03.jpg": 20247,
    "no_people_04.jpg": 39769,
    "no_people_05.jpg": 6818,
}

NOTES = {
    "single_person_01.jpg": "Single person, dim indoor lighting",
    "two_people_01.jpg": "Two people, large in frame",
    "two_people_02.jpg": "Two people, outdoor scene",
    "small_group_03.jpg": "Three people, partial occlusion",
    "crowd_13_a.jpg": "Dense crowd, many small instances",
    "crowd_13_b.jpg": "Crowd with heavy occlusion",
    "crowd_13_c.jpg": "Street crowd, mixed scales",
    "no_people_01.jpg": "No people (interior)",
    "no_people_02.jpg": "No people (animals only)",
    "no_people_03.jpg": "No people (objects)",
    "no_people_04.jpg": "No people (pets)",
    "no_people_05.jpg": "No people (still life)",
}


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate ground_truth.json from COCO annotations.")
    parser.add_argument(
        "--annotations",
        type=Path,
        default=None,
        help="Path to instances_val2017.json (auto-detected when omitted)",
    )
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()

    if args.annotations is None:
        args.annotations = DEFAULT_ANNOTATIONS

    if not args.annotations.exists():
        print(
            f"ERROR: annotations not found at {args.annotations}\n"
            "Download them with:\n"
            "  curl -O http://images.cocodataset.org/annotations/annotations_trainval2017.zip\n"
            "  unzip annotations_trainval2017.zip annotations/instances_val2017.json",
            file=sys.stderr,
        )
        return 2

    with args.annotations.open() as handle:
        coco = json.load(handle)

    category_names = {c["id"]: c["name"] for c in coco["categories"]}
    person_category = next(c["id"] for c in coco["categories"] if c["name"] == "person")
    image_info = {i["id"]: i for i in coco["images"]}

    wanted_ids = set(SAMPLE_TO_COCO_ID.values())
    boxes: dict[int, list] = {image_id: [] for image_id in wanted_ids}
    crowd_counts: dict[int, int] = {image_id: 0 for image_id in wanted_ids}

    for annotation in coco["annotations"]:
        image_id = annotation["image_id"]
        if image_id not in wanted_ids:
            continue
        if annotation["category_id"] != person_category:
            continue
        if annotation.get("iscrowd"):
            crowd_counts[image_id] += 1
            continue
        x, y, w, h = annotation["bbox"]
        # COCO stores [x, y, width, height]; Detectoro uses [x1, y1, x2, y2].
        boxes[image_id].append([round(x, 2), round(y, 2), round(x + w, 2), round(y + h, 2)])
    del category_names  # only person matters here

    entries = []
    missing = []
    for filename, image_id in SAMPLE_TO_COCO_ID.items():
        if not (SAMPLES_DIR / filename).exists():
            missing.append(filename)
        info = image_info.get(image_id, {})
        image_boxes = boxes.get(image_id, [])
        note = NOTES.get(filename, "")
        if crowd_counts.get(image_id):
            note = f"{note} | {crowd_counts[image_id]} crowd-labelled region(s) excluded from the count"
        entries.append(
            {
                "file": filename,
                "coco_image_id": image_id,
                "coco_url": f"http://images.cocodataset.org/val2017/{image_id:012d}.jpg",
                "expected_people": len(image_boxes),
                "image_width": info.get("width"),
                "image_height": info.get("height"),
                "boxes": image_boxes,
                "note": note,
            }
        )

    payload = {
        "source": "COCO val2017 (instances_val2017.json)",
        "license_note": (
            "COCO images are used under the dataset's terms; see "
            "https://cocodataset.org/#termsofuse . Annotations are used only to "
            "compute evaluation metrics for this academic project."
        ),
        "counting_rule": "Person instances with iscrowd=0 only.",
        "images": entries,
    }

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w") as handle:
        json.dump(payload, handle, indent=2)

    print(f"Wrote {args.out}")
    for entry in entries:
        print(
            f"  {entry['file']:<24} people={entry['expected_people']:>3} "
            f"boxes={len(entry['boxes']):>3}  {entry['image_width']}x{entry['image_height']}"
        )
    if missing:
        print(f"\nWARNING: these sample files are not present: {missing}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
