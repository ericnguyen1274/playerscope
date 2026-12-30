from pathlib import Path

from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from app.api import analysis, auth, catalog, dashboard, history, insight, online, photos, submissions
from app.core.config import get_settings
from app.db.pg import DatabaseError, transaction

DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"


def health(request):
    try:
        with transaction(get_settings().database_url) as db:
            revision = db.one("SELECT version_num FROM alembic_version")["version_num"]
    except (DatabaseError, TypeError):
        return JSONResponse({"status": "degraded", "database": "unavailable"}, status_code=503)
    return JSONResponse({"status": "ok", "database": "ok", "revision": revision})


app = Starlette(routes=[
    Route("/api/v1/health", health),
    *auth.routes, *catalog.routes, *submissions.routes, *dashboard.routes, *analysis.routes, *insight.routes, *photos.routes, *online.routes, *history.routes,
    Mount("/", StaticFiles(directory=DIST, html=True)),
])
