import pytest

from app.domain.movement import analyse, homography, project

SCREEN = [[0, 0], [1, 0], [1, 1], [0, 1]]  # the frame is exactly the pitch: easy to reason about
CALIBRATION = {"points": SCREEN, "reference": "full", "direction": "right"}


def walk(x0, x1, y, seconds):
    n = int(seconds * 10)
    return [[i / 10, x0 + (x1 - x0) * i / n, y, 0.02, 0.1] for i in range(n + 1)]


def test_homography_maps_corners_and_perspective():
    h = homography([[0.3, 0.2], [0.7, 0.2], [0.9, 0.9], [0.1, 0.9]], "football", "full")
    assert project(h, 0.3, 0.2) == pytest.approx((0, 0), abs=1e-6)
    assert project(h, 0.9, 0.9) == pytest.approx((105, 68), abs=1e-6)


def test_wrong_click_order_is_rejected():
    with pytest.raises(ValueError):
        homography([[0, 0], [1, 1], [1, 0], [0, 1]], "football", "full")


def test_distance_zones_and_style():
    result = analyse([walk(0.70, 0.95, 0.15, 90)], "football", CALIBRATION)
    m = result["metrics"]
    assert m["distance_m"] == pytest.approx(26, abs=1)
    assert m["attacking_third"] == 1 and m["left"] == 1
    assert {"Plays high up the pitch", "Favours the left side"} <= {s["label"] for s in result["style"]}


def test_direction_flips_the_reading():
    result = analyse([walk(0.70, 0.95, 0.15, 90)], "football", {**CALIBRATION, "direction": "left"})
    assert result["metrics"]["defensive_third"] == 1 and result["metrics"]["right"] == 1


def test_short_clip_gives_no_style():
    result = analyse([walk(0.7, 0.8, 0.5, 10)], "football", CALIBRATION)
    assert result["style"] == [] and "At least 60 s" in result["note"]


def test_without_calibration_no_distances_are_claimed():
    result = analyse([walk(0.1, 0.9, 0.5, 90)], "football")
    assert result["metrics"] is None and result["style"] == [] and not result["calibrated"]
