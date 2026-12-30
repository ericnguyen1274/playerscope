"""Past seasons: a player's career from API-Football, league results from openfootball (public domain, no key)."""
import json
import os
import re
import urllib.error
import urllib.request

from app import providers
from app.api.online import _external_id, _linked
from app.web import EDITORS, ApiError, route

LEAGUES = [("en.1", "England", "Premier League"), ("en.2", "England", "Championship"),
           ("es.1", "Spain", "La Liga"), ("es.2", "Spain", "Segunda División"),
           ("it.1", "Italy", "Serie A"), ("it.2", "Italy", "Serie B"),
           ("de.1", "Germany", "Bundesliga"), ("de.2", "Germany", "2. Bundesliga"),
           ("fr.1", "France", "Ligue 1"), ("fr.2", "France", "Ligue 2")]
SEASONS = [f"{y}-{(y + 1) % 100:02d}" for y in range(2026, 2009, -1)]
BATCH = 6  # the free plan also limits requests per minute


def _download(league, season):
    base = os.environ.get("OPENFOOTBALL_URL") or "https://raw.githubusercontent.com/openfootball/football.json/master"
    request = urllib.request.Request(f"{base}/{season}/{league}.json", headers={"User-Agent": "PlayerScope/0.1"})
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            raw = json.loads(response.read(5_000_000))
    except urllib.error.HTTPError as error:
        if error.code == 404:
            raise ApiError(404, "openfootball has no file for this league and season") from None
        raise ApiError(502, f"openfootball answered {error.code}") from None
    except (OSError, ValueError):
        raise ApiError(502, "openfootball could not be reached") from None
    matches = []
    for m in raw.get("matches") or []:
        score = m.get("score")
        full = score.get("ft") if isinstance(score, dict) else score
        played = isinstance(full, list) and len(full) == 2 and all(isinstance(g, int) for g in full)
        home, away = (t.get("name") if isinstance(t, dict) else t for t in (m.get("team1"), m.get("team2")))
        if home and away:
            matches.append({"date": m.get("date"), "round": m.get("round"), "home": home, "away": away,
                            "home_goals": full[0] if played else None, "away_goals": full[1] if played else None})
    return matches


def standings(matches):
    """Three points a win. Point deductions and league-specific tie-breaks are not applied."""
    table = {}
    for m in matches:
        if m["home_goals"] is None:
            continue
        for team, scored, conceded in ((m["home"], m["home_goals"], m["away_goals"]),
                                       (m["away"], m["away_goals"], m["home_goals"])):
            row = table.setdefault(team, dict(team=team, played=0, won=0, drawn=0, lost=0, gf=0, ga=0, points=0))
            row["played"] += 1
            row["gf"] += scored
            row["ga"] += conceded
            key, points = ("won", 3) if scored > conceded else ("drawn", 1) if scored == conceded else ("lost", 0)
            row[key] += 1
            row["points"] += points
    return sorted(table.values(), key=lambda r: (-r["points"], r["ga"] - r["gf"], -r["gf"], r["team"]))


def options(ctx):
    return {"leagues": [{"code": c, "country": k, "name": n} for c, k, n in LEAGUES], "seasons": SEASONS}


def results(ctx):
    league, season = ctx.query.get("league"), ctx.query.get("season")
    if league not in {c for c, _, _ in LEAGUES} or season not in SEASONS:
        raise ApiError(422, "Choose a league and a season")
    stored = ctx.db.one("SELECT data, fetched_at, fetched_at < now() - interval '6 hours' AS old "
                        "FROM league_results WHERE league=$1 AND season=$2", league, season)
    note = None
    if stored and not (season == SEASONS[0] and stored["old"]):
        matches = stored["data"]["matches"]
    else:
        try:
            matches = _download(league, season)
            ctx.db.query("INSERT INTO league_results(league,season,data) VALUES($1,$2,$3) "
                         "ON CONFLICT (league,season) DO UPDATE SET data=$3, fetched_at=now()",
                         league, season, {"matches": matches})
        except ApiError:
            if not stored:
                raise
            matches, note = stored["data"]["matches"], "Could not refresh; showing the saved copy."
    return {"matches": matches, "standings": standings(matches), "note": note}


def stored_career(ctx):
    row = ctx.db.one("SELECT data FROM player_provider_career WHERE player_id=$1", ctx.uid(ctx.params["id"]))
    return row["data"] if row else None


def load_history(ctx):
    """Clubs, then statistics for up to BATCH seasons not yet stored. Press again to continue."""
    player, ids, born = _linked(ctx)
    if player["sport"] != "football":
        raise ApiError(422, "Online history is available for football only")
    external = _external_id(ctx, player, ids, born)
    previous = stored_career(ctx) or {}
    try:
        teams, seasons = providers.career(external)
    except providers.ProviderError as error:
        raise ApiError(502, str(error)) from None
    have = {r["season"] for r in ctx.db.query("SELECT season FROM player_provider_stats WHERE player_id=$1", player["id"])}
    empty = set(previous.get("empty", []))
    allowed = previous.get("allowed")  # [first, last] season the plan accepts, once the provider has said so
    todo = [s for s in seasons if s not in have and s not in empty]
    loaded, tried, note = 0, 0, None
    while tried < BATCH:
        season = next((s for s in todo if not allowed or allowed[0] <= s <= allowed[1]), None)
        if season is None:
            break
        tried += 1
        try:
            rows = providers.season_stats(external, season)
        except providers.ProviderError as error:
            limit = re.search(r"from (\d{4}) to (\d{4})", str(error))
            if limit and not allowed:
                allowed = [int(limit[1]), int(limit[2])]
                continue
            note = str(error)  # quota or outage: keep what was loaded and stop
            break
        todo.remove(season)
        if rows:
            ctx.db.query("INSERT INTO player_provider_stats(player_id,season,data) VALUES($1,$2,$3) "
                         "ON CONFLICT (player_id,season) DO UPDATE SET data=$3, fetched_at=now()",
                         player["id"], season, {"rows": rows})
            loaded += 1
        else:
            empty.add(season)
    blocked = [s for s in todo if allowed and not allowed[0] <= s <= allowed[1]]
    data = {"teams": teams, "allowed": allowed, "empty": sorted(empty),
            "blocked": blocked, "remaining": len(todo) - len(blocked), "note": note}
    ctx.db.query("INSERT INTO player_provider_career(player_id,data) VALUES($1,$2) "
                 "ON CONFLICT (player_id) DO UPDATE SET data=$2, fetched_at=now()", player["id"], data)
    return {"loaded": loaded, **data}


routes = [route("/api/v1/history/leagues", "GET", options),
          route("/api/v1/history/results", "GET", results),
          route("/api/v1/players/{id}/provider-career", "GET", stored_career),
          route("/api/v1/players/{id}/provider-history", "POST", load_history, EDITORS)]
