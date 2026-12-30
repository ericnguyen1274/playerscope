"""Loads preset seasons and the league catalogue. Safe to run on every start."""
import json
from pathlib import Path

from app.db.pg import transaction

CATALOGUE = Path(__file__).resolve().parents[1] / "data" / "catalogue.json"


def seed(url):
    catalogue = json.loads(CATALOGUE.read_text(encoding="utf-8"))
    with transaction(url) as db:
        db.query("SELECT pg_advisory_xact_lock(727101)")
        for year in range(2022, 2029):
            db.query("INSERT INTO seasons(label,starts_on,ends_on) VALUES($1,$2,$3) ON CONFLICT (label) DO NOTHING",
                     f"{year}/{(year + 1) % 100:02d}", f"{year}-07-01", f"{year + 1}-06-30")
            db.query("INSERT INTO seasons(label,starts_on,ends_on) VALUES($1,$2,$3) ON CONFLICT (label) DO NOTHING",
                     str(year), f"{year}-01-01", f"{year}-12-31")
        # Installations from before roles could be managed: the oldest account becomes admin.
        db.query("UPDATE users SET role='admin' WHERE id=(SELECT id FROM users WHERE is_active ORDER BY created_at LIMIT 1) "
                 "AND NOT EXISTS (SELECT 1 FROM users WHERE role='admin')")
        seasons = {r["label"]: r["id"] for r in db.query("SELECT id,label FROM seasons")}
        for country in catalogue["countries"]:
            for league in country["leagues"]:
                competition = db.one(
                    "INSERT INTO competitions(sport,name,country,tier,calendar) VALUES($1,$2,$3,$4,$5) "
                    "ON CONFLICT (sport,name,country) DO UPDATE SET tier=$4, calendar=$5 RETURNING id",
                    league["sport"], league["name"], country["name"], league["tier"], league["calendar"])["id"]
                season = seasons["2026/27" if league["calendar"] == "split" else "2026"]
                for name in league["teams"]:
                    team = db.one(
                        "INSERT INTO teams(sport,name,country) VALUES($1,$2,$3) "
                        "ON CONFLICT (sport,name,country) DO UPDATE SET name=excluded.name RETURNING id",
                        league["sport"], name, country["name"])["id"]
                    db.query("INSERT INTO team_competitions VALUES($1,$2,$3) ON CONFLICT DO NOTHING",
                             team, competition, season)
