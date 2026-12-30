"""Reference data (teams, competitions, seasons, matches) and players."""
from app.domain.stats import METRICS
from app.web import EDITORS, ApiError, route

SPORTS = ("football", "basketball")


def _sport(ctx):
    value = ctx.query.get("sport") or None
    if value not in (None, *SPORTS):
        raise ApiError(422, "Invalid sport")
    return value


def metrics(ctx):
    return METRICS


def reference(ctx):
    db = ctx.db
    return {
        "teams": db.query("SELECT id,sport,name,country FROM teams ORDER BY name"),
        "memberships": db.query("SELECT team_id,competition_id,season_id FROM team_competitions"),
        "competitions": db.query("SELECT id,sport,name,country,tier,calendar FROM competitions "
                                 "ORDER BY tier NULLS LAST, name"),
        "seasons": db.query("SELECT id,label,starts_on,ends_on FROM seasons ORDER BY starts_on DESC"),
        "matches": db.query(
            "SELECT m.id,m.sport,m.season_id,m.kickoff_at,h.name||' vs '||a.name AS name,c.name AS competition "
            "FROM matches m JOIN teams h ON h.id=m.home_team_id JOIN teams a ON a.id=m.away_team_id "
            "JOIN competitions c ON c.id=m.competition_id ORDER BY m.kickoff_at DESC LIMIT 500"),
    }


def create_team(ctx):
    sport = ctx.choice("sport", SPORTS)
    row = ctx.db.one("INSERT INTO teams(sport,name,country) VALUES($1,$2,$3) RETURNING id",
                     sport, ctx.text("name", True), ctx.text("country", True, 60))
    if ctx.body.get("competition_id"):
        competition = ctx.uid(ctx.body["competition_id"], "competition_id")
        if not ctx.db.one("SELECT 1 AS ok FROM competitions WHERE id=$1 AND sport=$2", competition, sport):
            raise ApiError(422, "Please check the form", {"competition_id": "League is for another sport"})
        ctx.db.query("INSERT INTO team_competitions VALUES($1,$2,$3)", row["id"], competition,
                     ctx.uid(ctx.body.get("season_id"), "season_id"))
    ctx.audit("create", "team", row["id"])
    return row


def create_competition(ctx):
    row = ctx.db.one("INSERT INTO competitions(sport,name,country,calendar) VALUES($1,$2,$3,$4) RETURNING id",
                     ctx.choice("sport", SPORTS), ctx.text("name", True), ctx.text("country", True, 60),
                     ctx.choice("calendar", ("split", "year"), False) or "split")
    ctx.audit("create", "competition", row["id"])
    return row


def create_match(ctx):
    home, away = ctx.uid(ctx.body.get("home_team_id"), "home_team_id"), ctx.uid(ctx.body.get("away_team_id"), "away_team_id")
    if home == away:
        raise ApiError(422, "Please check the form", {"away_team_id": "Choose a different team"})
    sport = ctx.choice("sport", SPORTS)
    competition = ctx.uid(ctx.body.get("competition_id"), "competition_id")
    if not ctx.db.one("SELECT 1 AS ok FROM competitions WHERE id=$1 AND sport=$2", competition, sport):
        raise ApiError(422, "Please check the form", {"competition_id": "Competition is for another sport"})
    row = ctx.db.one(
        "INSERT INTO matches(sport,competition_id,season_id,home_team_id,away_team_id,kickoff_at) "
        "VALUES($1,$2,$3,$4,$5,$6) RETURNING id",
        sport, competition, ctx.uid(ctx.body.get("season_id"), "season_id"), home, away, ctx.moment("kickoff_at"))
    ctx.audit("create", "match", row["id"])
    return row


PLAYER_SELECT = """
SELECT p.id,p.sport,p.full_name,p.date_of_birth,p.nationality,p.height_cm,p.weight_kg,p.photo_media_id,
       coalesce(f.position,b.position) AS position, f.preferred_foot,
       coalesce(r.team,i.club) AS team, coalesce(r.shirt_number,i.shirt_number) AS shirt_number, r.season
FROM players p
LEFT JOIN football_player_profiles f ON f.player_id=p.id
LEFT JOIN basketball_player_profiles b ON b.player_id=p.id
LEFT JOIN player_provider_info i ON i.player_id=p.id
LEFT JOIN LATERAL (SELECT t.name AS team, e.shirt_number, s.label AS season FROM roster_entries e
    JOIN teams t ON t.id=e.team_id JOIN seasons s ON s.id=e.season_id
    WHERE e.player_id=p.id ORDER BY s.starts_on DESC LIMIT 1) r ON true
"""
SORTS = {"name": "lower(p.full_name), p.id", "newest": "p.created_at DESC, p.id",
         "height": "p.height_cm DESC NULLS LAST, p.id"}


def list_players(ctx):
    sport = _sport(ctx)
    search = (ctx.query.get("q") or "")[:100].replace("\x00", "")
    order = SORTS.get(ctx.query.get("sort", "name"), SORTS["name"])
    try:
        page = max(1, min(int(ctx.query.get("page", 1)), 10_000))
    except ValueError:
        page = 1
    where = " WHERE ($1::text IS NULL OR p.sport=$1) AND ($2='' OR strpos(lower(p.full_name),lower($2))>0)"
    total = ctx.db.one("SELECT count(*) AS n FROM players p" + where, sport, search)["n"]
    items = ctx.db.query(f"{PLAYER_SELECT}{where} ORDER BY {order} LIMIT 12 OFFSET $3",
                         sport, search, (page - 1) * 12)
    return {"items": items, "total": total, "page": page, "pages": max(1, -(-total // 12))}


def _player_values(ctx, sport):
    def measure(key, low, high):
        raw = ctx.body.get(key)
        if raw in (None, ""):
            return None
        try:
            value = float(raw)
        except (TypeError, ValueError):
            value = -1
        if not low <= value <= high:
            raise ApiError(422, "Please check the form", {key: f"Between {low} and {high}"})
        return value

    birth = ctx.day("date_of_birth")
    foot = ctx.choice("preferred_foot", ("left", "right", "both"), False) if sport == "football" else None
    base = [ctx.text("full_name", True), birth, ctx.text("nationality", limit=60),
            measure("height_cm", 100, 260), measure("weight_kg", 30, 200)]
    return base, ctx.text("position", limit=40), foot


def _save_profile(ctx, player_id, sport, position, foot):
    if sport == "football":
        ctx.db.query("INSERT INTO football_player_profiles(player_id,position,preferred_foot) VALUES($1,$2,$3) "
                     "ON CONFLICT (player_id) DO UPDATE SET position=$2, preferred_foot=$3", player_id, position, foot)
    else:
        ctx.db.query("INSERT INTO basketball_player_profiles(player_id,position) VALUES($1,$2) "
                     "ON CONFLICT (player_id) DO UPDATE SET position=$2", player_id, position)


def create_player(ctx):
    sport = ctx.choice("sport", SPORTS)
    base, position, foot = _player_values(ctx, sport)
    row = ctx.db.one("INSERT INTO players(sport,full_name,date_of_birth,nationality,height_cm,weight_kg) "
                     "VALUES($1,$2,$3,$4,$5,$6) RETURNING id", sport, *base)
    _save_profile(ctx, row["id"], sport, position, foot)
    ctx.audit("create", "player", row["id"])
    return row


def update_player(ctx):
    player_id = ctx.uid(ctx.params["id"])
    current = ctx.db.one("SELECT sport FROM players WHERE id=$1 FOR UPDATE", player_id)
    if not current:
        raise ApiError(404, "Player not found")
    base, position, foot = _player_values(ctx, current["sport"])
    ctx.db.query("UPDATE players SET full_name=$2,date_of_birth=$3,nationality=$4,height_cm=$5,weight_kg=$6 "
                 "WHERE id=$1", player_id, *base)
    _save_profile(ctx, player_id, current["sport"], position, foot)
    ctx.audit("update", "player", player_id, ctx.body)
    return {"id": player_id}


def add_roster(ctx):
    player_id = ctx.uid(ctx.params["id"])
    player = ctx.db.one("SELECT sport FROM players WHERE id=$1", player_id)
    if not player:
        raise ApiError(404, "Player not found")
    number = ctx.body.get("shirt_number")
    if number not in (None, "") and not (str(number).isdigit() and int(number) <= 99):
        raise ApiError(422, "Please check the form", {"shirt_number": "0 to 99"})
    row = ctx.db.one(
        "INSERT INTO roster_entries(sport,player_id,team_id,season_id,shirt_number) VALUES($1,$2,$3,$4,$5) "
        "ON CONFLICT (player_id,team_id,season_id) DO UPDATE SET shirt_number=$5 RETURNING id",
        player["sport"], player_id, ctx.uid(ctx.body.get("team_id"), "team_id"),
        ctx.uid(ctx.body.get("season_id"), "season_id"), None if number in (None, "") else int(number))
    ctx.audit("roster", "player", player_id)
    return row


def player_detail(ctx):
    player_id = ctx.uid(ctx.params["id"])
    player = ctx.db.one(PLAYER_SELECT + " WHERE p.id=$1", player_id)
    if not player:
        raise ApiError(404, "Player not found")
    player["history"] = ctx.db.query(
        "SELECT s.label AS season,t.name AS team,e.shirt_number FROM roster_entries e "
        "JOIN teams t ON t.id=e.team_id JOIN seasons s ON s.id=e.season_id "
        "WHERE e.player_id=$1 ORDER BY s.starts_on DESC", player_id)
    player["verified"] = ctx.db.query(
        "SELECT metric, sum(value) AS total, count(*) AS matches FROM player_statistics "
        "WHERE player_id=$1 AND status='verified' AND superseded_at IS NULL AND NOT is_demo "
        "AND metric NOT IN ('pass_accuracy','top_speed_kmh') GROUP BY metric ORDER BY metric", player_id)
    player["pending_submissions"] = ctx.db.one(
        "SELECT count(*) AS n FROM scout_submissions WHERE player_id=$1 AND status IN "
        "('submitted','processing','pending_review')", player_id)["n"]
    return player


routes = [
    route("/api/v1/metrics", "GET", metrics),
    route("/api/v1/reference", "GET", reference),
    route("/api/v1/teams", "POST", create_team, EDITORS, created=True),
    route("/api/v1/competitions", "POST", create_competition, EDITORS, created=True),
    route("/api/v1/matches", "POST", create_match, EDITORS, created=True),
    route("/api/v1/players", "GET", list_players),
    route("/api/v1/players", "POST", create_player, EDITORS, created=True),
    route("/api/v1/players/{id}", "GET", player_detail),
    route("/api/v1/players/{id}", "PUT", update_player, EDITORS),
    route("/api/v1/players/{id}/roster", "POST", add_roster, EDITORS, created=True),
]
