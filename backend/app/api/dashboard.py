from app.web import ApiError, route


def dashboard(ctx):
    sport = ctx.query.get("sport") or None
    if sport not in (None, "football", "basketball"):
        raise ApiError(422, "Invalid sport")
    season = ctx.query.get("season") or None
    season = ctx.uid(season, "season") if season else None
    counts = ctx.db.one("""
      SELECT
       (SELECT count(*) FROM players p WHERE ($1::text IS NULL OR p.sport=$1) AND ($2::uuid IS NULL OR EXISTS
          (SELECT 1 FROM roster_entries r WHERE r.player_id=p.id AND r.season_id=$2))) AS players,
       (SELECT count(*) FROM players WHERE sport='football') AS football_players,
       (SELECT count(*) FROM players WHERE sport='basketball') AS basketball_players,
       (SELECT count(*) FROM teams WHERE $1::text IS NULL OR sport=$1) AS teams,
       (SELECT count(*) FROM matches WHERE ($1::text IS NULL OR sport=$1) AND ($2::uuid IS NULL OR season_id=$2)) AS matches,
       (SELECT count(*) FROM scout_submissions WHERE ($1::text IS NULL OR sport=$1)
          AND ($2::uuid IS NULL OR season_id=$2)) AS submissions,
       (SELECT count(*) FROM scout_submissions WHERE status IN ('submitted','processing','pending_review')
          AND ($1::text IS NULL OR sport=$1) AND ($2::uuid IS NULL OR season_id=$2)) AS pending
    """, sport, season)
    recent = ctx.db.query("""
      SELECT s.id,s.status,s.sport,p.full_name AS player,s.updated_at FROM scout_submissions s
      JOIN players p ON p.id=s.player_id JOIN scouts sc ON sc.id=s.scout_id
      WHERE ($1::text IS NULL OR s.sport=$1) AND ($2::uuid IS NULL OR s.season_id=$2) AND ($3 OR sc.user_id=$4)
      ORDER BY s.updated_at DESC LIMIT 5""", sport, season, ctx.user["role"] in ("admin", "reviewer"), ctx.user["id"])
    return {"counts": counts, "recent": recent}


routes = [route("/api/v1/dashboard", "GET", dashboard)]
