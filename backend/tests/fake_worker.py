"""TEST ONLY: runs the real queue code with invented detections instead of YOLO."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ai-engine"))
from worker import run_next


def detector():
    frame = [0]

    def detect(_image):
        i = frame[0]
        frame[0] += 1
        x = 0.55 + 0.3 * ((i % 300) / 300)
        yield "person", 0.9, [x, 0.15, x + 0.04, 0.35], 1
        yield "person", 0.8, [0.2, 0.5 + 0.001 * (i % 100), 0.24, 0.7 + 0.001 * (i % 100)], 2
        yield "sports ball", 0.4, [0.5, 0.5, 0.51, 0.52], None

    return detect


while run_next(os.environ["DATABASE_URL"], detector, "test-stand-in"):
    pass
