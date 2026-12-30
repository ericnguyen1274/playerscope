"""Migrate the database, then serve the API and the built frontend on one port."""
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import uvicorn

from app.core.config import get_settings
from app.db.migrate import migrate
from app.db.pg import DatabaseError
from app.db.seed import seed

url = get_settings().database_url
for attempt in range(30):
    try:
        migrate(url)
        break
    except DatabaseError as error:
        if not error.code.startswith("08") or attempt == 29:
            raise
        time.sleep(1)

seed(url)
uvicorn.run("app.main:app", host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", "8000")))
