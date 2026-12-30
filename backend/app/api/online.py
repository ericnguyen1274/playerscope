"""Search providers and import a player with photograph."""
import uuid

from app import providers
from app.api.analysis import STORAGE
from app.api.photos import image_type
from app.web import EDITORS, ApiError, route

SPORTS = ("football", "basketball")


def search(ctx):
    sport = ctx.query.get("sport")
    if sport not in SPORTS:
        raise ApiError(422, "Choose a sport")
    try:
        source, players = providers.search(sport, (ctx.query.get("q") or "")[:80])
    except providers.ProviderError as error:
        raise ApiError(502, str(error)) from None
    known = {(r["provider"], r["external_id"]): r["player_id"]
             for r in ctx.db.query("SELECT provider,external_id,player_id FROM player_external_ids")}
    for p in players:
        p["player_id"] = known.get((p["provider"], p["external_id"]))
    return {"source": source, "players": players}


def import_player(ctx):
    provider = ctx.choice("provider", ("api-football", "thesportsdb"))
    external = ctx.text("external_id", True, 12)
    ctx.db.query("SELECT pg_advisory_xact_lock(hashtext($1))", provider + external)
    existing = ctx.db.one("SELECT player_id FROM player_external_ids WHERE provider=$1 AND external_id=$2",
                          provider, external)
    if existing:
        return {"id": existing["player_id"]}
    try:
        # Fetched again from the provider: the browser's copy is not trusted.
        data = providers.fetch(provider, external)
    except providers.ProviderError as error:
        raise ApiError(502, str(error)) from None
    if not data or not data["full_name"]:
        raise ApiError(404, "The provider no longer has this player")
    sport = data["sport"]
    player = ctx.db.one("INSERT INTO players(sport,full_name,date_of_birth,nationality,height_cm,weight_kg) "
                        "VALUES($1,$2,$3,$4,$5,$6) RETURNING id", sport, data["full_name"], data["date_of_birth"],
                        data["nationality"], data["height_cm"], data["weight_kg"])["id"]
    table = "football_player_profiles" if sport == "football" else "basketball_player_profiles"
    ctx.db.query(f"INSERT INTO {table}(player_id,position) VALUES($1,$2)", player, data["position"])
    ctx.db.query("INSERT INTO player_external_ids(provider,external_id,player_id) VALUES($1,$2,$3)",
                 provider, external, player)

    _save_info(ctx, player, sport, data, provider)

    # Join the squad only on an unambiguous team-name match in the current catalogue.
    if data["team"]:
        teams = ctx.db.query(
            "SELECT DISTINCT t.id, m.season_id FROM teams t JOIN team_competitions m ON m.team_id=t.id "
            "JOIN seasons s ON s.id=m.season_id WHERE t.sport=$1 AND lower(t.name)=lower($2) "
            "AND current_date BETWEEN s.starts_on AND s.ends_on", sport, data["team"])
        if len(teams) == 1:
            ctx.db.query("INSERT INTO roster_entries(sport,player_id,team_id,season_id,shirt_number) "
                         "VALUES($1,$2,$3,$4,$5)", sport, player, teams[0]["id"], teams[0]["season_id"],
                         data["shirt_number"])

    photo = providers.download_photo(data["photo"])
    kind = photo and image_type(photo[:12])
    if kind:
        key = uuid.uuid4().hex + kind[0]
        media = ctx.db.one("INSERT INTO media_assets(uploaded_by,kind,storage_key,original_name,content_type,size_bytes,"
                           "player_id) VALUES($1,'player_photo',$2,$3,$4,$5,$6) RETURNING id",
                           ctx.user["id"], key, provider, kind[1], len(photo), player)
        ctx.db.query("UPDATE players SET photo_media_id=$2 WHERE id=$1", player, media["id"])
        STORAGE.mkdir(parents=True, exist_ok=True)
        (STORAGE / key).write_bytes(photo)
    ctx.audit("import", "player", player, {"provider": provider, "external_id": external})
    return {"id": player}


def _save_info(ctx, player_id, sport, data, source):
    if sport == "football" and data["preferred_foot"]:
        ctx.db.query("UPDATE football_player_profiles SET preferred_foot=$2 WHERE player_id=$1",
                     player_id, data["preferred_foot"])
    if data["team"] or data["shirt_number"] is not None:
        ctx.db.query("INSERT INTO player_provider_info(player_id,club,shirt_number,source) VALUES($1,$2,$3,$4) "
                     "ON CONFLICT (player_id) DO UPDATE SET club=coalesce($2,player_provider_info.club), "
                     "shirt_number=coalesce($3,player_provider_info.shirt_number), source=$4, updated_at=now()",
                     player_id, data["team"], data["shirt_number"], source)


def _linked(ctx):
    player_id = ctx.uid(ctx.params["id"])
    player = ctx.db.one("SELECT id,sport,full_name,date_of_birth FROM players WHERE id=$1 FOR UPDATE", player_id)
    if not player:
        raise ApiError(404, "Player not found")
    ids = {r["provider"]: r["external_id"] for r in ctx.db.query(
        "SELECT provider,external_id FROM player_external_ids WHERE player_id=$1", player_id)}
    born = player["date_of_birth"] and str(player["date_of_birth"])
    return player, ids, born


def refresh(ctx):
    """Re-reads an imported (or matching) player. Provider values replace profile facts; blanks keep what is there."""
    player, ids, born = _linked(ctx)
    found = []
    try:
        for provider, external in ids.items():
            data = providers.fetch(provider, external)
            # A different birth date means the provider answered with somebody else.
            if data and (not born or data["date_of_birth"] in (born, None)):
                found.append(data)
        if not any(d["provider"] == "thesportsdb" for d in found):
            extra = providers.same_person_on_sportsdb(found[0]["name"] if found else player["full_name"], born)
            if extra:
                found.append(extra)
    except providers.ProviderError as error:
        raise ApiError(502, str(error)) from None
    if not found:
        raise ApiError(404, "No matching player at the data providers (name and birth date must agree)")
    table = "football_player_profiles" if player["sport"] == "football" else "basketball_player_profiles"
    for data in found:
        ctx.db.query("UPDATE players SET date_of_birth=coalesce($2,date_of_birth), nationality=coalesce($3,nationality), "
                     "height_cm=coalesce($4,height_cm), weight_kg=coalesce($5,weight_kg) WHERE id=$1",
                     player["id"], data["date_of_birth"], data["nationality"], data["height_cm"], data["weight_kg"])
        ctx.db.query(f"UPDATE {table} SET position=coalesce(position,$2) WHERE player_id=$1", player["id"], data["position"])
        _save_info(ctx, player["id"], player["sport"], data, data["provider"])
    ctx.audit("refresh", "player", player["id"], {"sources": [d["provider"] for d in found]})
    return {"id": player["id"]}


def stored_stats(ctx):
    player_id = ctx.uid(ctx.params["id"])
    return ctx.db.query("SELECT season,data->'rows' AS rows,fetched_at FROM player_provider_stats "
                        "WHERE player_id=$1 ORDER BY season DESC", player_id)


def _external_id(ctx, player, ids, born):
    """The API-Football ID, found by name and birth date for players imported from elsewhere."""
    if not providers.has_football_key():
        raise ApiError(422, "Add API_FOOTBALL_KEY to .env and restart to load statistics")
    external = ids.get("api-football")
    if external:
        return external
    try:
        external = providers.football_id(player["full_name"], born)
    except providers.ProviderError as error:
        raise ApiError(502, str(error)) from None
    if not external:
        raise ApiError(404, "API-Football has no player with this name and birth date")
    ctx.db.query("INSERT INTO player_external_ids(provider,external_id,player_id) VALUES('api-football',$1,$2) "
                 "ON CONFLICT DO NOTHING", external, player["id"])
    return external


def load_stats(ctx):
    season = str(ctx.body.get("season"))
    if not season.isdigit() or not 2000 <= int(season) <= 2100:
        raise ApiError(422, "Choose a season")
    player, ids, born = _linked(ctx)
    if player["sport"] != "football":
        raise ApiError(422, "Online statistics are available for football only")
    external = _external_id(ctx, player, ids, born)
    try:
        rows = providers.season_stats(external, int(season))
    except providers.ProviderError as error:
        raise ApiError(502, str(error)) from None
    if not rows:
        raise ApiError(404, f"No statistics reported for {season}")
    ctx.db.query("INSERT INTO player_provider_stats(player_id,season,data) VALUES($1,$2,$3) "
                 "ON CONFLICT (player_id,season) DO UPDATE SET data=$3, fetched_at=now()",
                 player["id"], int(season), {"rows": rows})
    return {"season": int(season), "rows": len(rows)}


routes = [route("/api/v1/players/{id}/provider-refresh", "POST", refresh, EDITORS),
          route("/api/v1/players/{id}/provider-stats", "GET", stored_stats),
          route("/api/v1/players/{id}/provider-stats", "POST", load_stats, EDITORS),
          route("/api/v1/provider/players", "GET", search),
          route("/api/v1/provider/import", "POST", import_player, EDITORS, created=True)]
