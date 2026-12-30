"""Processes queued videos: YOLO11 detection + ByteTrack. Run one worker per database."""
import os
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import cv2

from app.db.pg import DatabaseError, transaction

STORAGE = Path(os.environ.get("STORAGE_DIR") or ROOT / "storage")
MODEL = os.environ.get("YOLO_MODEL", "yolo11n.pt")
CONFIDENCE = float(os.environ.get("YOLO_CONFIDENCE", "0.25"))
SAMPLE_FPS = 10
MAX_SECONDS = int(os.environ.get("MAX_VIDEO_SECONDS", "900"))
CLASSES = {0: "person", 32: "sports ball"}  # COCO ids. COCO cannot tell players from referees or staff.


def yolo_detector():
    """A fresh model per video, so tracker IDs do not leak between videos."""
    from ultralytics import YOLO

    model = YOLO(MODEL)

    def detect(frame):
        result = model.track(frame, persist=True, tracker="bytetrack.yaml", classes=list(CLASSES),
                             conf=CONFIDENCE, verbose=False)[0]
        boxes = result.boxes
        ids = boxes.id.int().tolist() if boxes.id is not None else [None] * len(boxes)
        for xyxyn, cls, conf, track in zip(boxes.xyxyn.tolist(), boxes.cls.int().tolist(), boxes.conf.tolist(), ids):
            yield CLASSES[cls], conf, xyxyn, track

    return detect


def process(url, job, detect):
    capture = cv2.VideoCapture(str(STORAGE / job["storage_key"]))
    fps = capture.get(cv2.CAP_PROP_FPS)
    width, height = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH)), int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
    if not capture.isOpened() or width <= 0:
        raise ValueError("The video could not be read")
    if not 1 <= fps <= 240:  # some containers report nonsense
        fps = 25.0
    total = max(0, int(capture.get(cv2.CAP_PROP_FRAME_COUNT)))
    stride = max(1, round(fps / SAMPLE_FPS))
    tracks, rows, index, reported = {}, [], 0, time.monotonic()
    while capture.grab():
        if index / fps > MAX_SECONDS:
            raise ValueError(f"Video is longer than {MAX_SECONDS // 60} minutes")
        if index % stride == 0:
            ok, frame = capture.retrieve()
            if ok:
                for name, conf, (x1, y1, x2, y2), track in detect(frame):
                    box = [round(v, 4) for v in (x1, y1, x2, y2)]
                    rows.append({"frame_index": index, "object_class": name, "confidence": round(conf, 3),
                                 "bbox": box, "track_id": track})
                    if name == "person" and track is not None:
                        tracks.setdefault(track, []).append(
                            [round(index / fps, 2), round((x1 + x2) / 2, 4), box[3], round(x2 - x1, 4), round(y2 - y1, 4)])
            if total and time.monotonic() - reported > 2:
                reported = time.monotonic()
                with transaction(url) as db:
                    db.query("UPDATE analysis_jobs SET parameters=parameters||$2 WHERE id=$1",
                             job["id"], {"progress": min(99, round(100 * index / total))})
        index += 1
    capture.release()
    if index == 0:
        raise ValueError("The video has no readable frames")

    info = {"progress": 100, "fps": round(fps, 2), "width": width, "height": height,
            "duration": round(index / fps, 1), "sample_fps": round(fps / stride, 2), "confidence": CONFIDENCE}
    kept = {t: points for t, points in tracks.items() if len(points) >= 5}  # drop flickers
    with transaction(url) as db:
        db.query("DELETE FROM detection_results WHERE job_id=$1", job["id"])
        db.query("DELETE FROM player_tracking WHERE job_id=$1", job["id"])
        for start in range(0, len(rows), 1000):
            db.query("INSERT INTO detection_results(job_id,frame_index,object_class,confidence,bbox,track_id) "
                     "SELECT $1,frame_index,object_class,confidence,bbox,track_id FROM jsonb_to_recordset($2) AS "
                     "r(frame_index int,object_class text,confidence real,bbox jsonb,track_id int)",
                     job["id"], rows[start:start + 1000])
        for track, points in kept.items():
            db.query("INSERT INTO player_tracking(job_id,track_id,trajectory) VALUES($1,$2,$3)", job["id"], track, points)
        db.query("UPDATE analysis_jobs SET status='completed', parameters=parameters||$2, finished_at=now() WHERE id=$1",
                 job["id"], info)


def run_next(url, make_detector, model_name=MODEL):
    """Claims and processes one job. Returns False when the queue is empty."""
    with transaction(url) as db:
        job = db.one("UPDATE analysis_jobs SET status='processing', model_name=$1 WHERE id=(SELECT id FROM analysis_jobs "
                     "WHERE status='queued' ORDER BY created_at LIMIT 1 FOR UPDATE SKIP LOCKED) RETURNING id,media_id",
                     model_name)
        if job:
            job["storage_key"] = db.one("SELECT storage_key FROM media_assets WHERE id=$1", job["media_id"])["storage_key"]
    if not job:
        return False
    try:
        process(url, job, make_detector())
    except Exception as error:  # a bad video must not stop the worker
        traceback.print_exc()
        with transaction(url) as db:
            db.query("UPDATE analysis_jobs SET status='failed', error=$2, finished_at=now() WHERE id=$1",
                     job["id"], str(error).replace("\x00", "")[:500])
    return True


def main():
    url = os.environ["DATABASE_URL"]
    requeued = False
    while True:
        try:
            if not requeued:  # jobs interrupted by a restart
                with transaction(url) as db:
                    db.query("UPDATE analysis_jobs SET status='queued' WHERE status='processing'")
                requeued = True
            if not run_next(url, yolo_detector):
                time.sleep(3)
        except DatabaseError as error:
            print("waiting for the database:", error)
            time.sleep(3)


if __name__ == "__main__":
    main()
