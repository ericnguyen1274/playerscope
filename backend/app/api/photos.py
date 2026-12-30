"""Player photographs: type checked by content, stored on disk under a generated name."""
import uuid

from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect
from starlette.responses import FileResponse, JSONResponse
from starlette.routing import Route

from app.api.analysis import STORAGE, _user
from app.core.config import get_settings
from app.db.pg import DatabaseError, transaction
from app.web import EDITORS, ApiError

MAX_BYTES = 5 * 1024 * 1024


def image_type(data):
    if data[:3] == b"\xff\xd8\xff":
        return ".jpg", "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png", "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp", "image/webp"
    return None


def _save(request, data, kind):
    with transaction(get_settings().database_url) as db:
        user = _user(request, db)
        if user["role"] not in EDITORS:
            raise ApiError(403, "Your role does not allow this")
        player = db.one("SELECT id,photo_media_id FROM players WHERE id=$1 FOR UPDATE",
                        str(uuid.UUID(request.path_params["id"])))
        if not player:
            raise ApiError(404, "Player not found")
        key = uuid.uuid4().hex + kind[0]
        media = db.one("INSERT INTO media_assets(uploaded_by,kind,storage_key,original_name,content_type,size_bytes,player_id)"
                       " VALUES($1,'player_photo',$2,'photo',$3,$4,$5) RETURNING id",
                       user["id"], key, kind[1], len(data), player["id"])
        db.query("UPDATE players SET photo_media_id=$2 WHERE id=$1", player["id"], media["id"])
        old = player["photo_media_id"] and db.one("DELETE FROM media_assets WHERE id=$1 RETURNING storage_key",
                                                  player["photo_media_id"])
        db.query("INSERT INTO audit_logs(actor_id,action,entity_type,entity_id) VALUES($1,'photo','player',$2)",
                 user["id"], player["id"])
        STORAGE.mkdir(parents=True, exist_ok=True)
        (STORAGE / key).write_bytes(data)
    if old:
        (STORAGE / old["storage_key"]).unlink(missing_ok=True)


async def upload(request):
    try:
        data = bytearray()
        async for chunk in request.stream():
            data += chunk
            if len(data) > MAX_BYTES:
                raise ApiError(413, "Photo is larger than 5 MB")
        kind = image_type(bytes(data[:12]))
        if not kind:
            raise ApiError(415, "Use a JPEG, PNG or WebP photo")
        await run_in_threadpool(_save, request, bytes(data), kind)
        return JSONResponse({"ok": True}, status_code=201)
    except ApiError as error:
        return JSONResponse({"error": error.message}, status_code=error.status)
    except ValueError:
        return JSONResponse({"error": "Player not found"}, status_code=404)
    except (DatabaseError, OSError):
        return JSONResponse({"error": "Could not save the photo"}, status_code=500)
    except ClientDisconnect:
        return JSONResponse({"error": "Upload interrupted"}, status_code=400)


def view(request):
    try:
        with transaction(get_settings().database_url) as db:
            _user(request, db)
            media = db.one("SELECT m.storage_key,m.content_type FROM players p JOIN media_assets m "
                           "ON m.id=p.photo_media_id WHERE p.id=$1", str(uuid.UUID(request.path_params["id"])))
    except ApiError as error:
        return JSONResponse({"error": error.message}, status_code=error.status)
    except ValueError:
        media = None
    if not media or not (STORAGE / media["storage_key"]).is_file():
        return JSONResponse({"error": "No photo"}, status_code=404)
    return FileResponse(STORAGE / media["storage_key"], media_type=media["content_type"])


routes = [Route("/api/v1/players/{id}/photo", upload, methods=["POST"]),
          Route("/api/v1/players/{id}/photo", view, methods=["GET"])]
