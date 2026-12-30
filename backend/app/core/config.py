import os
import secrets
from dataclasses import dataclass
from functools import lru_cache


@dataclass(frozen=True)
class Settings:
    database_url: str
    jwt_secret: str
    token_minutes: int


@lru_cache
def get_settings() -> Settings:
    secret = os.environ.get("JWT_SECRET", "")
    if not secret:
        secret = secrets.token_urlsafe(48)
        print("JWT_SECRET not set: using a random one, so restarting signs everyone out.")
    elif len(secret) < 32:
        raise RuntimeError("JWT_SECRET must be at least 32 characters")
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not set (see .env.example)")
    return Settings(url, secret, int(os.environ.get("TOKEN_MINUTES", "480")))
