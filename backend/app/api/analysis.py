"""Video upload, analysis jobs, identity mapping, calibration and movement results."""
import os
import uuid
from pathlib import Path

from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect
from starlette.responses import FileResponse, JSONResponse
from starlette.routing import Route

from app.core.config import get_settings
from app.core.security import read_token
from app.db.pg import DatabaseError, transaction
from app.domain.movement import REFERENCES, analyse, homography
from app.web import EDITORS, ApiError, route

STORAGE = Path(os.environ.get("STORAGE_DIR") or Path(__file__).resolve().parents[3] / "storage")
MAX_BYTES = int(os.environ.get("MAX_VIDEO_MB", "500")) * 1024 * 1024
JOB = """SELECT j.id,j.status,j.model_name,j.parameters,j.error,j.created_at,j.requested_by,
    m.original_name,m.storage_key,m.content_type,m.id AS media_id
    FROM analysis_jobs j JOIN media_assets m ON m.id=j.media_id"""


def video_type(head):
    if head[4:8] == b"ftyp":
        return (".mov", "video/quicktime") if head[8:10] == b"qt" else (".mp4", "video/mp4")
    if head[:4] == b"\x1a\x45\xdf\xa3":
        return ".webm", "video/webm"
    if head[:4] == b"RIFF" and head[8:12] == b"AVI ":
        return ".avi", "video/x-msvideo"
    return None


def _user(request, db):
    token = request.headers.get("authorization", "").removeprefix("Bearer ")
    subject = read_token(token, get_settings().jwt_secret)
    user = subject and db.one("SELECT id,role FROM users WHERE id=$1 AND is_active", subject)
    if not user:
        raise ApiError(401, "Please sign in")
    return user


def _can_see(user, job):
    return user["role"] in ("admin", "reviewer") or job["requested_by"] == user["id"]


def _job(ctx, lock=False):
    job = ctx.db.one(JOB + " WHERE j.id=$1" + (" FOR UPDATE OF j" if lock else ""), ctx.uid(ctx.params["id"]))
    if not job or not _can_see(ctx.user, job):
        raise ApiError(404, "Video not found")
    return job


def _public(job):
    return {k: v for k, v in job.items() if k not in ("storage_key", "requested_by")}


async def upload(request):
    """The request body is the video file itself; it is streamed to disk, never held in memory."""
    part = None
    try:
        sport = request.query_params.get("sport")
        name = (request.query_params.get("name") or "video")[-150:].replace("\x00", "")

        def who():
            with transaction(get_settings().database_url) as db:
                return _user(request, db)

        user = await run_in_threadpool(who)
        if user["role"] not in EDITORS:
            raise ApiError(403, "Your role does not allow this")
        if sport not in ("football", "basketball"):
            raise ApiError(422, "Choose a sport")
        parameters = {"sport": sport}
        target = request.query_params.get("player_id")
        if target:
            def check():
                with transaction(get_settings().database_url) as db:
                    return db.one("SELECT id FROM players WHERE id=$1 AND sport=$2", str(uuid.UUID(target)), sport)

            try:
                found = await run_in_threadpool(check)
            except ValueError:
                found = None
            if not found:
                raise ApiError(422, "Choose a player of the video's sport")
            parameters["player_id"] = found["id"]
        STORAGE.mkdir(parents=True, exist_ok=True)
        key = uuid.uuid4().hex
        part = STORAGE / f"{key}.part"
        size, head = 0, b""
        with part.open("wb") as file:
            async for chunk in request.stream():
                size += len(chunk)
                if size > MAX_BYTES:
                    raise ApiError(413, f"Video is larger than {MAX_BYTES // 1024 // 1024} MB")
                if len(head) < 12:
                    head += chunk[: 12 - len(head)]
                await run_in_threadpool(file.write, chunk)
        kind = video_type(head)
        if not kind:
            raise ApiError(415, "Not a supported video (MP4, MOV, WebM or AVI)")
        final = STORAGE / (key + kind[0])

        def save():
            with transaction(get_settings().database_url) as db:
                media = db.one("INSERT INTO media_assets(uploaded_by,kind,storage_key,original_name,content_type,size_bytes)"
                               " VALUES($1,'video',$2,$3,$4,$5) RETURNING id", user["id"], final.name, name, kind[1], size)
                job = db.one("INSERT INTO analysis_jobs(media_id,requested_by,parameters) VALUES($1,$2,$3) RETURNING id",
                             media["id"], user["id"], parameters)
                db.query("INSERT INTO audit_logs(actor_id,action,entity_type,entity_id) VALUES($1,'upload','video',$2)",
                         user["id"], job["id"])
                part.rename(final)
                return job

        return JSONResponse(await run_in_threadpool(save), status_code=201)
    except ApiError as error:
        return JSONResponse({"error": error.message}, status_code=error.status)
    except DatabaseError:
        return JSONResponse({"error": "Could not save the video"}, status_code=500)
    except ClientDisconnect:
        return JSONResponse({"error": "Upload interrupted"}, status_code=400)
    finally:
        if part:
            part.unlink(missing_ok=True)


def video(request):
    try:
        with transaction(get_settings().database_url) as db:
            user = _user(request, db)
            job = db.one(JOB + " WHERE j.id=$1", str(uuid.UUID(request.path_params["id"])))
    except ApiError as error:
        return JSONResponse({"error": error.message}, status_code=error.status)
    except ValueError:
        job = None
    if not job or not _can_see(user, job) or not (STORAGE / job["storage_key"]).is_file():
        return JSONResponse({"error": "Video not found"}, status_code=404)
    return FileResponse(STORAGE / job["storage_key"], media_type=job["content_type"])


def jobs(ctx):
    rows = ctx.db.query(JOB + " WHERE ($1 OR j.requested_by=$2) AND ($3::text IS NULL OR j.parameters->>'player_id'=$3) "
                        "ORDER BY j.created_at DESC LIMIT 100",
                        ctx.user["role"] in ("admin", "reviewer"), ctx.user["id"], ctx.query.get("player"))
    return [_public(r) for r in rows]


def job_detail(ctx):
    job = _job(ctx)
    tracks = ctx.db.query(
        "SELECT t.track_id,t.player_id,p.full_name AS player,t.trajectory FROM player_tracking t "
        "LEFT JOIN players p ON p.id=t.player_id WHERE t.job_id=$1 "
        "ORDER BY jsonb_array_length(t.trajectory) DESC, t.track_id", job["id"])
    target = job["parameters"].get("player_id")
    named = target and ctx.db.one("SELECT full_name FROM players WHERE id=$1", target)
    return {**_public(job), "tracks": tracks, "target": named and {"id": target, "name": named["full_name"]}}


def calibrate(ctx):
    job = _job(ctx, lock=True)
    sport = job["parameters"]["sport"]
    reference = ctx.choice("reference", tuple(REFERENCES[sport]))
    direction = ctx.choice("direction", ("left", "right"))
    points = ctx.body.get("points")
    try:
        points = [[float(x), float(y)] for x, y in points]
        assert len(points) == 4 and all(0 <= v <= 1 for p in points for v in p)
        homography(points, sport, reference)
    except ValueError as error:
        raise ApiError(422, str(error)) from None
    except (TypeError, AssertionError):
        raise ApiError(422, "Click exactly four corners on the video") from None
    parameters = {**job["parameters"], "calibration": {"points": points, "reference": reference, "direction": direction}}
    ctx.db.query("UPDATE analysis_jobs SET parameters=$2 WHERE id=$1", job["id"], parameters)
    ctx.audit("calibrate", "video", job["id"], parameters["calibration"])
    return {"ok": True}


def map_track(ctx):
    job = _job(ctx)
    try:
        track = int(ctx.params["track"])
    except ValueError:
        raise ApiError(404, "Track not found") from None
    player_id = ctx.body.get("player_id") or None
    if player_id:
        player_id = ctx.uid(player_id, "player_id")
        if not ctx.db.one("SELECT 1 AS ok FROM players WHERE id=$1 AND sport=$2", player_id, job["parameters"]["sport"]):
            raise ApiError(422, "Choose a player of the video's sport")
    row = ctx.db.one("UPDATE player_tracking SET player_id=$3, mapped_by=$4 WHERE job_id=$1 AND track_id=$2 RETURNING id",
                     job["id"], track, player_id, ctx.user["id"] if player_id else None)
    if not row:
        raise ApiError(404, "Track not found")
    ctx.audit("map_identity", "video", job["id"], {"track": track, "player_id": player_id})
    return {"ok": True}


def _movement(ctx, job, player_id):
    rows = ctx.db.query("SELECT trajectory FROM player_tracking WHERE job_id=$1 AND player_id=$2", job["id"], player_id)
    if not rows:
        return None
    return analyse([r["trajectory"] for r in rows], job["parameters"]["sport"], job["parameters"].get("calibration"))


def job_movement(ctx):
    job = _job(ctx)
    result = _movement(ctx, job, ctx.uid(ctx.params["player"]))
    if not result:
        raise ApiError(404, "No track is mapped to this player")
    return result


def player_movement(ctx):
    """One result per video. Videos are not merged, because each has its own camera."""
    player_id = ctx.uid(ctx.params["id"])
    rows = ctx.db.query(
        JOB + " WHERE ($1 OR j.requested_by=$2) AND EXISTS (SELECT 1 FROM player_tracking t WHERE t.job_id=j.id "
        "AND t.player_id=$3) ORDER BY j.created_at DESC LIMIT 5",
        ctx.user["role"] in ("admin", "reviewer"), ctx.user["id"], player_id)
    return [{"job_id": j["id"], "video": j["original_name"], **_movement(ctx, j, player_id)} for j in rows]


def retry(ctx):
    job = _job(ctx, lock=True)
    if job["status"] != "failed":
        raise ApiError(409, "Only failed analyses can be retried")
    ctx.db.query("UPDATE analysis_jobs SET status='queued', error=NULL, finished_at=NULL WHERE id=$1", job["id"])
    return {"ok": True}


def remove(ctx):
    job = _job(ctx, lock=True)
    if ctx.user["role"] != "admin" and job["requested_by"] != ctx.user["id"]:
        raise ApiError(403, "Only the uploader or an admin can delete a video")
    if job["status"] == "processing":
        raise ApiError(409, "The video is being analysed. Try again when it finishes.")
    ctx.db.query("DELETE FROM analysis_jobs WHERE id=$1", job["id"])
    ctx.db.query("DELETE FROM media_assets WHERE id=$1", job["media_id"])
    ctx.audit("delete", "video", job["id"])
    (STORAGE / job["storage_key"]).unlink(missing_ok=True)
    return {"ok": True}


routes = [
    Route("/api/v1/analysis/videos", upload, methods=["POST"]),
    Route("/api/v1/analysis/jobs/{id}/video", video),
    route("/api/v1/analysis/jobs", "GET", jobs),
    route("/api/v1/analysis/jobs/{id}", "GET", job_detail),
    route("/api/v1/analysis/jobs/{id}", "DELETE", remove, EDITORS),
    route("/api/v1/analysis/jobs/{id}/retry", "POST", retry, EDITORS),
    route("/api/v1/analysis/jobs/{id}/calibration", "PUT", calibrate, EDITORS),
    route("/api/v1/analysis/jobs/{id}/tracks/{track}/player", "PUT", map_track, EDITORS),
    route("/api/v1/analysis/jobs/{id}/players/{player}", "GET", job_movement),
    route("/api/v1/players/{id}/movement", "GET", player_movement),
]
