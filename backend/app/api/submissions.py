"""Scout submissions. Values stay in scout_statistics until a later review step verifies them."""
from app.domain.events import validate_events
from app.domain.stats import derive, validate
from app.web import EDITORS, ApiError, route

SELECT = """
SELECT s.id,s.sport,s.status,s.notes,s.submitted_at,s.created_at,s.updated_at,s.player_id,s.match_id,
       p.full_name AS player, h.name||' vs '||a.name AS match, se.label AS season, u.full_name AS scout, sc.user_id
FROM scout_submissions s
JOIN players p ON p.id=s.player_id
JOIN matches m ON m.id=s.match_id
JOIN teams h ON h.id=m.home_team_id JOIN teams a ON a.id=m.away_team_id
JOIN seasons se ON se.id=s.season_id
JOIN scouts sc ON sc.id=s.scout_id JOIN users u ON u.id=sc.user_id
"""


def _visible_to_all(ctx):
    return ctx.user["role"] in ("admin", "reviewer")


def _load(ctx, lock=False):
    submission_id = ctx.uid(ctx.params["id"])
    row = ctx.db.one(SELECT + " WHERE s.id=$1" + (" FOR UPDATE OF s" if lock else ""), submission_id)
    if not row or not (row["user_id"] == ctx.user["id"] or _visible_to_all(ctx)):
        raise ApiError(404, "Submission not found")
    return row


def _statistics(ctx, sport):
    clean, errors = validate(sport, ctx.body.get("statistics", {}))
    if errors:
        raise ApiError(422, "Some statistics are invalid", errors)
    return clean


def _store(ctx, submission_id, values, origin):
    ctx.db.query("DELETE FROM scout_statistics WHERE submission_id=$1", submission_id)
    for metric, value in values.items():
        ctx.db.query("INSERT INTO scout_statistics(submission_id,metric,value,origin) VALUES($1,$2,$3,$4)",
                     submission_id, metric, value, origin)


def _origin(ctx):
    return ctx.choice("origin", ("manual", "file_import"), False) or "manual"


def _events(ctx, sport):
    clean, error = validate_events(sport, ctx.body.get("events", []))
    if error:
        raise ApiError(422, error)
    return clean


def _store_events(ctx, submission_id, player_id, match_id, events, origin):
    ctx.db.query("DELETE FROM match_events WHERE submission_id=$1", submission_id)
    for e in events:
        ctx.db.query("INSERT INTO match_events(player_id,match_id,submission_id,event_type,outcome,x,y,end_x,end_y,origin)"
                     " VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10)", player_id, match_id, submission_id, e["type"],
                     e["outcome"], e["x"], e["y"], e.get("end_x"), e.get("end_y"), origin)


def create(ctx):
    player = ctx.db.one("SELECT id,sport FROM players WHERE id=$1", ctx.uid(ctx.body.get("player_id"), "player_id"))
    match = ctx.db.one("SELECT id,sport,season_id FROM matches WHERE id=$1",
                       ctx.uid(ctx.body.get("match_id"), "match_id"))
    if not player or not match or player["sport"] != match["sport"]:
        raise ApiError(422, "Please check the form", {"match_id": "Choose a match of the player's sport"})
    values = _statistics(ctx, player["sport"])
    events = _events(ctx, player["sport"])
    scout = ctx.db.one("SELECT id FROM scouts WHERE user_id=$1", ctx.user["id"]) or ctx.db.one(
        "INSERT INTO scouts(user_id) VALUES($1) RETURNING id", ctx.user["id"])
    row = ctx.db.one("INSERT INTO scout_submissions(scout_id,sport,player_id,match_id,season_id,notes) "
                     "VALUES($1,$2,$3,$4,$5,$6) RETURNING id", scout["id"], player["sport"], player["id"],
                     match["id"], match["season_id"], ctx.text("notes", limit=4000))
    _store(ctx, row["id"], values, _origin(ctx))
    _store_events(ctx, row["id"], player["id"], match["id"], events, "manual")
    ctx.audit("create", "submission", row["id"], {"statistics": values})
    return row


def update(ctx):
    current = _load(ctx, lock=True)
    if current["user_id"] != ctx.user["id"]:
        raise ApiError(403, "Only the author can edit a submission")
    if current["status"] not in ("draft", "submitted"):
        raise ApiError(409, "This submission can no longer be edited")
    values = _statistics(ctx, current["sport"])
    if current["status"] == "submitted" and not values:
        raise ApiError(422, "A submitted report needs at least one statistic")
    ctx.db.query("UPDATE scout_submissions SET notes=$2 WHERE id=$1", current["id"], ctx.text("notes", limit=4000))
    _store(ctx, current["id"], values, _origin(ctx))
    if "events" in ctx.body:
        _store_events(ctx, current["id"], current["player_id"], current["match_id"], _events(ctx, current["sport"]), "manual")
    ctx.audit("update", "submission", current["id"], {"statistics": values})
    return {"id": current["id"]}


def submit(ctx):
    current = _load(ctx, lock=True)
    if current["user_id"] != ctx.user["id"]:
        raise ApiError(403, "Only the author can submit")
    if current["status"] != "draft":
        raise ApiError(409, "Already submitted")
    if not ctx.db.one("SELECT 1 AS ok FROM scout_statistics WHERE submission_id=$1 LIMIT 1", current["id"]):
        raise ApiError(422, "Add at least one statistic before submitting")
    ctx.db.query("UPDATE scout_submissions SET status='submitted', submitted_at=now() WHERE id=$1", current["id"])
    ctx.audit("submit", "submission", current["id"])
    return {"id": current["id"], "status": "submitted"}


def listing(ctx):
    return ctx.db.query(SELECT + " WHERE ($1 OR sc.user_id=$2) ORDER BY s.updated_at DESC LIMIT 100",
                        _visible_to_all(ctx), ctx.user["id"])


def detail(ctx):
    row = _load(ctx)
    stats = ctx.db.query("SELECT metric,value,origin FROM scout_statistics WHERE submission_id=$1", row["id"])
    row["statistics"] = {s["metric"]: s["value"] for s in stats}
    row["origin"] = "file_import" if any(s["origin"] == "file_import" for s in stats) else "manual"
    row["derived"] = derive(row["sport"], row["statistics"])
    row["events"] = ctx.db.query(
        "SELECT event_type AS type,outcome,x,y,end_x,end_y FROM match_events WHERE submission_id=$1", row["id"])
    return row


routes = [
    route("/api/v1/scout/submissions", "GET", listing),
    route("/api/v1/scout/submissions", "POST", create, EDITORS, created=True),
    route("/api/v1/scout/submissions/{id}", "GET", detail),
    route("/api/v1/scout/submissions/{id}", "PUT", update, EDITORS),
    route("/api/v1/scout/submissions/{id}/submit", "POST", submit, EDITORS),
]
