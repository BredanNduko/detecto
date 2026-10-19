"""Detector unit tests.

These use a fake model object instead of ultralytics, so they run in
milliseconds and never download weights. The fake mimics the only parts of the
Ultralytics Results API the detector touches: ``.boxes`` with ``.cls``,
``.conf`` and ``.xyxy``.
"""

from __future__ import annotations

import numpy as np
import pytest

from app.services.detector import Detection, PersonDetector, StubDetector
from app.utils.preprocessing import prepare_for_inference


class _Tensor(list):
    """Minimal stand-in for a torch tensor: supports indexing and .tolist()."""

    def tolist(self):
        return list(self)


class _Box:
    def __init__(self, cls_id, conf, xyxy):
        self.cls = _Tensor([cls_id])
        self.conf = _Tensor([conf])
        self.xyxy = _Tensor([_Tensor(xyxy)])


class _Result:
    def __init__(self, boxes):
        self.boxes = boxes


class FakeModel:
    """Returns a canned list of boxes and records the kwargs it was called with."""

    def __init__(self, boxes=None):
        self.boxes = boxes or []
        self.calls = []

    def predict(self, **kwargs):
        self.calls.append(kwargs)
        return [_Result(self.boxes)]


def make_image(width=640, height=480):
    return np.zeros((height, width, 3), dtype=np.uint8)


def make_detector(boxes, threshold=0.5, person_class_id=0):
    model = FakeModel(boxes)
    return (
        PersonDetector(
            model,
            confidence_threshold=threshold,
            person_class_id=person_class_id,
            device=None,
            names={0: "person", 2: "car"},
        ),
        model,
    )


def test_detects_people_with_expected_fields():
    detector, _ = make_detector([_Box(0, 0.94, [120, 80, 240, 390])])
    result = detector.predict(make_image())

    assert result.count == 1
    detection = result.detections[0]
    assert detection.class_name == "person"
    assert detection.class_id == 0
    assert detection.confidence == pytest.approx(0.94)
    assert detection.bbox == [120.0, 80.0, 240.0, 390.0]
    assert result.average_confidence == pytest.approx(0.94)


def test_bbox_has_exactly_four_coordinates():
    detector, _ = make_detector([_Box(0, 0.9, [1, 2, 3, 4])])
    bbox = detector.predict(make_image()).detections[0].bbox
    assert len(bbox) == 4


def test_non_person_classes_are_filtered_out():
    """A car and a cat must never appear in a person-count system."""
    detector, _ = make_detector(
        [
            _Box(0, 0.91, [10, 10, 50, 50]),
            _Box(2, 0.99, [60, 60, 120, 120]),   # car
            _Box(15, 0.88, [130, 130, 180, 180]),  # cat
        ]
    )
    result = detector.predict(make_image())
    assert result.count == 1
    assert all(d.class_id == 0 and d.class_name == "person" for d in result.detections)


def test_confidence_threshold_is_applied():
    detector, _ = make_detector(
        [_Box(0, 0.95, [0, 0, 10, 10]), _Box(0, 0.42, [20, 20, 40, 40])],
        threshold=0.5,
    )
    result = detector.predict(make_image())
    assert result.count == 1
    assert result.detections[0].confidence == pytest.approx(0.95)


def test_threshold_is_forwarded_to_the_model():
    detector, model = make_detector([], threshold=0.77)
    detector.predict(make_image())
    assert model.calls[0]["conf"] == pytest.approx(0.77)
    assert model.calls[0]["classes"] == [0]


def test_no_people_gives_zero_count_and_null_confidence():
    """The zero-detection contract: count 0, empty list, None average.

    None (not 0.0) so a genuine low-confidence average is never confused with
    'nothing was detected'.
    """
    detector, _ = make_detector([])
    result = detector.predict(make_image())
    assert result.count == 0
    assert result.detections == []
    assert result.average_confidence is None


def test_average_confidence_is_per_detection():
    detector, _ = make_detector(
        [_Box(0, 0.90, [0, 0, 10, 10]), _Box(0, 0.80, [20, 20, 30, 30])]
    )
    result = detector.predict(make_image())
    assert result.average_confidence == pytest.approx(0.85)


def test_detections_are_sorted_by_confidence_descending():
    detector, _ = make_detector(
        [
            _Box(0, 0.61, [0, 0, 10, 10]),
            _Box(0, 0.97, [20, 20, 30, 30]),
            _Box(0, 0.75, [40, 40, 50, 50]),
        ]
    )
    confidences = [d.confidence for d in detector.predict(make_image()).detections]
    assert confidences == sorted(confidences, reverse=True)


def test_boxes_are_mapped_back_after_downscaling():
    """A box found on a downscaled array must be reported in original pixels."""
    full = make_image(1280, 720)
    prepared = prepare_for_inference(_pil_from_array(full), max_dimension=640)
    assert prepared.resized is True
    assert prepared.scale == pytest.approx(0.5)

    detector, _ = make_detector([_Box(0, 0.9, [10, 20, 110, 220])])
    result = detector.predict(prepared.array, scale=prepared.scale)

    # 10/0.5 = 20, 20/0.5 = 40, 110/0.5 = 220, 220/0.5 = 440
    assert result.detections[0].bbox == [20.0, 40.0, 220.0, 440.0]
    assert result.image_width == 1280
    assert result.image_height == 720


def test_boxes_are_clamped_to_image_bounds():
    detector, _ = make_detector([_Box(0, 0.9, [-50, -50, 700, 600])])
    bbox = detector.predict(make_image(640, 480)).detections[0].bbox
    assert bbox == [0.0, 0.0, 640.0, 480.0]


def test_reversed_corner_box_is_normalised():
    detector, _ = make_detector([_Box(0, 0.9, [200, 200, 50, 50])])
    bbox = detector.predict(make_image()).detections[0].bbox
    assert bbox == [50.0, 50.0, 200.0, 200.0]


def test_inference_time_is_reported():
    detector, _ = make_detector([_Box(0, 0.9, [0, 0, 10, 10])])
    assert detector.predict(make_image()).inference_ms >= 0.0


def test_empty_array_raises():
    detector, _ = make_detector([])
    with pytest.raises(ValueError):
        detector.predict(np.zeros((0, 0, 3), dtype=np.uint8))


def test_stub_detector_respects_threshold():
    stub = StubDetector(
        [
            Detection("person", 0, 0.9, [0, 0, 10, 10]),
            Detection("person", 0, 0.2, [10, 10, 20, 20]),
        ],
        confidence_threshold=0.5,
    )
    result = stub.predict(make_image())
    assert result.count == 1


def _pil_from_array(array):
    from PIL import Image

    return Image.fromarray(array)
