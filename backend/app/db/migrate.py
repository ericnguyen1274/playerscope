"""Applies database/migrations_sql/NNNN_*.sql once each, in order, inside one transaction."""
from pathlib import Path

from app.db.pg import transaction

DIRECTORY = Path(__file__).resolve().parents[3] / "database" / "migrations_sql"


def migrate(url):
    with transaction(url) as db:
        db.query("SELECT pg_advisory_xact_lock(727100)")
        db.query("CREATE TABLE IF NOT EXISTS alembic_version (version_num varchar(32) PRIMARY KEY)")
        row = db.one("SELECT version_num FROM alembic_version")
        current = row["version_num"] if row else "0000"
        for path in sorted(DIRECTORY.glob("*.sql")):
            version = path.name.split("_")[0]
            if version > current:
                db.script(path.read_text(encoding="utf-8"))
                db.query("DELETE FROM alembic_version")
                db.query("INSERT INTO alembic_version VALUES ($1)", version)
