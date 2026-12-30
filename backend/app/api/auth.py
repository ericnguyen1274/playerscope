import re
import time

from app.core.config import get_settings
from app.core.security import create_token, hash_password, verify_password
from app.web import ApiError, route

_failures: dict[str, list[float]] = {}  # per process; enough for a single local server


def _token(user_id):
    settings = get_settings()
    return create_token(user_id, settings.jwt_secret, settings.token_minutes)


def register(ctx):
    email = ctx.text("email", True, 254).lower()
    name = ctx.text("full_name", True)
    password = ctx.body.get("password")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ApiError(422, "Please check the form", {"email": "Invalid email"})
    if not isinstance(password, str) or not 10 <= len(password) <= 128:
        raise ApiError(422, "Please check the form", {"password": "10 to 128 characters"})
    ctx.db.query("SELECT pg_advisory_xact_lock(727102)")
    first = not ctx.db.one("SELECT 1 AS ok FROM users LIMIT 1")
    user = ctx.db.one("INSERT INTO users(email,password_hash,full_name,role) VALUES($1,$2,$3,$4) "
                      "RETURNING id,email,full_name,role", email, hash_password(password), name,
                      "admin" if first else "scout")
    ctx.db.query("INSERT INTO scouts(user_id) VALUES($1)", user["id"])
    ctx.audit("register", "user", user["id"])
    return {"token": _token(user["id"]), "user": user}


def login(ctx):
    email = (ctx.text("email", True, 254)).lower()
    now = time.monotonic()
    key = f"{ctx.client}|{email}"
    recent = [t for t in _failures.get(key, []) if now - t < 300]
    if len(recent) >= 5:
        raise ApiError(429, "Too many attempts. Wait five minutes.")
    user = ctx.db.one("SELECT id,email,full_name,role,password_hash FROM users "
                      "WHERE lower(email)=$1 AND is_active", email)
    password = ctx.body.get("password")
    if not user or not isinstance(password, str) or not verify_password(password, user.pop("password_hash")):
        _failures[key] = [*recent, now]
        raise ApiError(401, "Wrong email or password")
    _failures.pop(key, None)
    return {"token": _token(user["id"]), "user": user}


def me(ctx):
    return ctx.user


routes = [
    route("/api/v1/auth/register", "POST", register, public=True, created=True),
    route("/api/v1/auth/login", "POST", login, public=True),
    route("/api/v1/auth/me", "GET", me),
]
