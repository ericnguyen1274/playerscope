"""TEST ONLY: writes a plain animated clip."""
import sys

import cv2
import numpy as np

writer = cv2.VideoWriter(sys.argv[1], cv2.VideoWriter_fourcc(*"VP80"), 10, (640, 360))
assert writer.isOpened()
for i in range(700):
    frame = np.full((360, 640, 3), (60, 90, 30), np.uint8)
    cv2.circle(frame, (360 + i % 200, 120), 12, (255, 255, 255), -1)
    writer.write(frame)
writer.release()
