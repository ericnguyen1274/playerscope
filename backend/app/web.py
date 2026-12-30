"""Request handling: one transaction per request, authentication, errors."""
import json
import uuid
from datetime import date, datetime

from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse
from starlette.routing import Route

from app.core.config import get_settings
from app.core.security import read_token
from app.db.pg import DatabaseError, transaction

EDITORS = ("admin", "reviewer", "scout")


class ApiError(Exception):
    def __init__(self, status, message, fields=None):
        self.status, self.message, self.fields = status, message, fields


class Context:
    def __init__(self, request, db, body):
        self.db, self.body, self.user = db, body, None
        self.query, self.params = request.query_params, request.path_params
        self.client = request.client.host if request.client else "?"

    def text(self, key, required=False, limit=120):
        value = self.body.get(key)
        if value is None or (isinstance(value, str) and not value.strip()):
            if required:
                raise ApiError(422, "Please check the form", {key: "Required"})
            return None
        if not isinstance(value, str) or len(value.strip()) > limit:
            raise ApiError(422, "Please check the form", {key: f"Text of at most {limit} characters"})
        return value.strip()

    def uid(self, value, key="id"):
        try:
            return str(uuid.UUID(str(value)))
        except ValueError:
            raise ApiError(422, "Please check the form", {key: "Select a valid item"}) from None

    def day(self, key, required=False):
        value = self.text(key, required)
        if value is None:
            return None
        try:
            return date.fromisoformat(value).isoformat()
        except ValueError:
            raise ApiError(422, "Please check the form", {key: "Invalid date"}) from None

    def moment(self, key):
        try:
            return datetime.fromisoformat(self.text(key, True)).isoformat()
        except ValueError:
            raise ApiError(422, "Please check the form", {key: "Invalid date and time"}) from None

    def choice(self, key, options, required=True):
        value = self.text(key, required)
        if value is not None and value not in options:
            raise ApiError(422, "Please check the form", {key: "Invalid choice"})
        return value

    def audit(self, action, entity, entity_id, changes=None):
        self.db.query("INSERT INTO audit_logs(actor_id,action,entity_type,entity_id,changes) VALUES($1,$2,$3,$4,$5)",
                      self.user["id"] if self.user else None, action, entity, entity_id, changes or {})


_CONFLICTS = {
    "uq_users_email": "That email is already registered",
    "uq_submission_active": "You already have a submission for this player and match",
}


def _database_error(error):
    if error.code == "23505":
        return 409, _CONFLICTS.get(error.constraint, "This record already exists")
    if error.code.startswith(("22", "23")):
        return 422, "Some values are out of range or do not belong together"
    if error.code.startswith("08"):
        return 503, "Database unavailable"
    print("database error:", error)
    return 500, "Server error"


def route(path, method, handler, roles=None, public=False, created=False):
    def work(request, body):
        settings = get_settings()
        with transaction(settings.database_url) as db:
            ctx = Context(request, db, body)
            if not public:
                header = request.headers.get("authorization", "")
                subject = read_token(header.removeprefix("Bearer "), settings.jwt_secret)
                ctx.user = subject and db.one(
                    "SELECT id,email,full_name,role FROM users WHERE id=$1 AND is_active", subject)
                if not ctx.user:
                    raise ApiError(401, "Please sign in")
                if roles and ctx.user["role"] not in roles:
                    raise ApiError(403, "Your role does not allow this")
            return handler(ctx)

    async def endpoint(request):
        try:
            body = {}
            if method in ("POST", "PUT"):
                raw = await request.body()
                if len(raw) > 100_000:
                    raise ApiError(413, "Request too large")
                try:
                    body = json.loads(raw or b"{}")
                except ValueError:
                    raise ApiError(400, "Invalid JSON") from None
                if not isinstance(body, dict):
                    raise ApiError(400, "Expected a JSON object")
            # The response is built after work() returns, i.e. after COMMIT.
            result = await run_in_threadpool(work, request, body)
            return JSONResponse(result, status_code=201 if created else 200)
        except ApiError as error:
            return JSONResponse({"error": error.message, "fields": error.fields}, status_code=error.status)
        except DatabaseError as error:
            status, message = _database_error(error)
            return JSONResponse({"error": message, "fields": None}, status_code=status)

    return Route(path, endpoint, methods=[method])
