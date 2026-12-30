# AI engine

`worker.py` takes queued videos, runs YOLO11 with ByteTrack on about 10 frames per second and stores
detections and tracks. It never assigns identities: a person maps each tracking ID to a player.

- Settings: `YOLO_MODEL` (default `yolo11n.pt`; `yolo11s.pt` or `yolo11m.pt` are more accurate and slower,
  `yolov8n.pt` also works), `YOLO_CONFIDENCE`, `MAX_VIDEO_SECONDS`.
- The first video needs internet access to download the model.
- The stock COCO model detects "person" and "sports ball". It does not separate referees, and it often
  misses a small or fast ball. No goals, passes or shots are detected.
- Ultralytics is licensed AGPL-3.0, or commercially. Check this before offering the product to others.

Status: the queue and storage logic is tested with a stand-in detector. Real YOLO inference has not been run.
