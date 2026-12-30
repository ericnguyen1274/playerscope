"""Turns tracked image positions into pitch/court positions and a movement-based playing style.

A trajectory sample is [seconds, x, y, width, height] with x,y the player's feet, all as fractions of the frame.
Everything here is an ESTIMATE and assumes a camera that does not move.
"""
import math

FIELD = {"football": (105.0, 68.0), "basketball": (28.0, 15.0)}
GRID = {"football": (21, 14), "basketball": (14, 8)}
MIN_SECONDS = {"football": 60, "basketball": 30}
FAST = {"football": 5.5, "basketball": 4.0}  # m/s
MAX_SPEED = 11.0  # faster than this between samples is treated as a tracking jump

# Rectangles the user can click on screen: (x0, y0, x1, y1) in metres.
REFERENCES = {
    "football": {"full": (0, 0, 105, 68), "left_box": (0, 13.84, 16.5, 54.16), "right_box": (88.5, 13.84, 105, 54.16)},
    "basketball": {"full": (0, 0, 28, 15), "left_key": (0, 5.05, 5.8, 9.95), "right_key": (22.2, 5.05, 28, 9.95)},
}


def _solve(matrix):
    size = len(matrix)
    for col in range(size):
        pivot = max(range(col, size), key=lambda r: abs(matrix[r][col]))
        if abs(matrix[pivot][col]) < 1e-9:
            raise ValueError("The four points are too close together or in a line")
        matrix[col], matrix[pivot] = matrix[pivot], matrix[col]
        for row in range(size):
            if row != col:
                factor = matrix[row][col] / matrix[col][col]
                matrix[row] = [a - factor * b for a, b in zip(matrix[row], matrix[col])]
    return [matrix[i][size] / matrix[i][i] for i in range(size)]


def homography(points, sport, reference):
    """points: four [x, y] screen fractions, clicked top-left, top-right, bottom-right, bottom-left."""
    x0, y0, x1, y1 = REFERENCES[sport][reference]
    target = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    # A valid click order makes a convex, clockwise-on-screen quadrilateral.
    for i in range(4):
        (ax, ay), (bx, by), (cx, cy) = points[i], points[(i + 1) % 4], points[(i + 2) % 4]
        if (bx - ax) * (cy - by) - (by - ay) * (cx - bx) <= 1e-5:
            raise ValueError("Click the corners in order: top-left, top-right, bottom-right, bottom-left")
    rows = []
    for (x, y), (u, v) in zip(points, target):
        rows.append([x, y, 1, 0, 0, 0, -u * x, -u * y, u])
        rows.append([0, 0, 0, x, y, 1, -v * x, -v * y, v])
    return _solve(rows)


def project(h, x, y):
    w = h[6] * x + h[7] * y + 1
    if w <= 1e-9:  # beyond the horizon
        return math.inf, math.inf
    return (h[0] * x + h[1] * y + h[2]) / w, (h[3] * x + h[4] * y + h[5]) / w


def heatmap(points, width, height, cols, rows):
    """Fraction of samples per cell, row by row."""
    cells = [[0] * cols for _ in range(rows)]
    for x, y in points:
        cells[min(rows - 1, max(0, int(y / height * rows)))][min(cols - 1, max(0, int(x / width * cols)))] += 1
    total = len(points) or 1
    return [[round(c / total, 4) for c in row] for row in cells]


def _segments(tracks, h, sport):
    """Each track becomes a smoothed list of (t, X, Y) inside the field."""
    length, width = FIELD[sport]
    out = []
    for track in tracks:
        raw = []
        for t, x, y, *_ in track:
            X, Y = project(h, x, y)
            if -3 <= X <= length + 3 and -3 <= Y <= width + 3:
                raw.append((t, min(length, max(0, X)), min(width, max(0, Y))))
        smooth = []
        for t, _, _ in raw:
            near = [p for p in raw if abs(p[0] - t) <= 0.5]
            smooth.append((t, sum(p[1] for p in near) / len(near), sum(p[2] for p in near) / len(near)))
        if smooth:
            out.append(smooth)
    return out


def analyse(tracks, sport, calibration=None):
    """tracks: list of trajectories that a person mapped to one player."""
    samples = [s for track in tracks for s in track]
    cols, rows = GRID[sport]
    if not calibration:
        return {"calibrated": False, "samples": len(samples), "field": None,
                "heatmap": heatmap([(s[1], s[2]) for s in samples], 1, 1, cols, rows),
                "metrics": None, "style": [], "note": "Screen positions only. Calibrate the camera to get "
                "pitch positions, distance and playing style."}

    length, width = FIELD[sport]
    h = homography(calibration["points"], sport, calibration["reference"])
    attack_right = calibration["direction"] == "right"
    segments = _segments(tracks, h, sport)
    positions = [(x, y) for seg in segments for _, x, y in seg]
    seconds = distance = fast_seconds = 0.0
    speeds = []
    for seg in segments:
        for (t0, x0, y0), (t1, x1, y1) in zip(seg, seg[1:]):
            dt = t1 - t0
            if not 0 < dt <= 1:
                continue
            step = math.hypot(x1 - x0, y1 - y0)
            if step / dt > MAX_SPEED:
                continue
            seconds += dt
            distance += step
            speeds.append(step / dt)
            if step / dt >= FAST[sport]:
                fast_seconds += dt
    grid = heatmap(positions, length, width, cols, rows)
    if not positions or seconds == 0:
        return {"calibrated": True, "samples": 0, "field": [length, width], "heatmap": grid, "metrics": None,
                "style": [], "note": "No tracked positions fall inside the calibrated area."}

    n = len(positions)
    share = lambda test: sum(1 for x, y in positions if test(x, y)) / n
    # Seen along the attacking direction: depth 0 = own goal line, side 0 = the player's left.
    depth = lambda x: x / length if attack_right else 1 - x / length
    side = lambda y: y / width if attack_right else 1 - y / width
    speeds.sort()
    metrics = {
        "tracked_seconds": round(seconds, 1), "distance_m": round(distance), "metres_per_minute": round(distance / seconds * 60),
        "top_speed_kmh": round(speeds[int(0.95 * (len(speeds) - 1))] * 3.6, 1),
        "fast_share": round(fast_seconds / seconds, 3),
        "area_share": round(sum(1 for row in grid for c in row if c >= 0.005) / (cols * rows), 3),
        "left": round(share(lambda x, y: side(y) < 1 / 3), 3), "right": round(share(lambda x, y: side(y) > 2 / 3), 3),
    }
    metrics["centre"] = round(1 - metrics["left"] - metrics["right"], 3)
    pct = lambda v: f"{round(v * 100)}% of tracked time"
    style = []
    tag = lambda label, evidence: style.append({"label": label, "evidence": evidence})

    if sport == "football":
        metrics["defensive_third"] = round(share(lambda x, y: depth(x) < 1 / 3), 3)
        metrics["attacking_third"] = round(share(lambda x, y: depth(x) > 2 / 3), 3)
        metrics["middle_third"] = round(1 - metrics["defensive_third"] - metrics["attacking_third"], 3)
        for key, label in (("attacking_third", "Plays high up the pitch"), ("middle_third", "Operates in midfield"),
                           ("defensive_third", "Stays deep")):
            if metrics[key] >= 0.5:
                tag(label, f"{pct(metrics[key])} in the {key.replace('_', ' ')}")
    else:
        basket = (26.425, 7.5) if attack_right else (1.575, 7.5)
        front = [(x, y) for x, y in positions if depth(x) >= 0.5]
        metrics["frontcourt"] = round(len(front) / n, 3)
        inside = [(x, y) for x, y in front if abs(x - basket[0]) <= 4.3 and abs(y - 7.5) <= 2.45]
        outside = [(x, y) for x, y in front if math.dist((x, y), basket) >= 6.75]
        metrics["paint_share"] = round(len(inside) / len(front), 3) if front else 0
        metrics["perimeter_share"] = round(len(outside) / len(front), 3) if front else 0
        if metrics["paint_share"] >= 0.3:
            tag("Plays inside", f"{round(metrics['paint_share'] * 100)}% of frontcourt time in the paint")
        if metrics["perimeter_share"] >= 0.6:
            tag("Perimeter player", f"{round(metrics['perimeter_share'] * 100)}% of frontcourt time beyond the arc")

    for key in ("left", "right"):
        if metrics[key] >= 0.5:
            tag(f"Favours the {key} side", f"{pct(metrics[key])} in the {key} channel")
    if metrics["centre"] >= 0.6:
        tag("Plays centrally", f"{pct(metrics['centre'])} in the central channel")
    if metrics["area_share"] >= 0.3:
        tag("Covers a wide area", f"Visited {round(metrics['area_share'] * 100)}% of the playing surface")
    elif metrics["area_share"] <= 0.1:
        tag("Holds a zone", f"Stayed within {round(metrics['area_share'] * 100)}% of the playing surface")
    if metrics["fast_share"] >= 0.1:
        tag("High-intensity movement", f"{pct(metrics['fast_share'])} above {round(FAST[sport] * 3.6)} km/h")

    note = "Estimated from movement only. It does not see passes, shots, tackles or the ball."
    if seconds < MIN_SECONDS[sport]:
        style = []
        note = f"Only {round(seconds)} s tracked. At least {MIN_SECONDS[sport]} s is needed to describe a playing style."
    return {"calibrated": True, "samples": n, "field": [length, width], "heatmap": grid, "metrics": metrics,
            "style": style, "note": note}
