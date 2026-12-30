"""Player search on external data providers. Keys stay on the server."""
import json
import os
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

PHOTO_HOSTS = {"media.api-sports.io", "r2.thesportsdb.com", "www.thesportsdb.com"}
_cache: dict = {}


class ProviderError(Exception):
    pass


def _base(name, default):
    return os.environ.get(name) or default  # overridable so tests can use a local stand-in


def _get(url, headers=None):
    hit = _cache.get(url)
    if hit and time.monotonic() - hit[0] < 600:  # saves the small free quota
        return hit[1]
    request = urllib.request.Request(url, headers={"User-Agent": "PlayerScope/0.1", **(headers or {})})
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            data = json.load(response)
    except urllib.error.HTTPError as error:
        raise ProviderError("Daily or per-minute limit reached" if error.code == 429
                            else f"The data provider answered {error.code}") from None
    except (OSError, ValueError):
        raise ProviderError("The data provider could not be reached") from None
    if isinstance(data, dict) and data.get("errors"):  # API-Football reports problems with status 200
        errors = data["errors"]
        raise ProviderError("API-Football: " + "; ".join(map(str, errors.values() if isinstance(errors, dict) else errors)))
    if len(_cache) > 500:
        _cache.clear()
    _cache[url] = (time.monotonic(), data)
    return data


def _number(text, low, high):
    """First plausible metric figure in strings like '175 cm', '1.75 m (5 ft 9 in)' or '72 kg'."""
    for raw, unit in re.findall(r"(\d+(?:\.\d+)?)\s*(cm|m|kg)?\b", str(text or "")):
        value = round(float(raw) * (100 if unit == "m" else 1), 1)
        if low <= value <= high and unit != ("cm" if high <= 200 else "kg"):
            return value
    return None


def _weight(text):
    """Kilograms. Pounds are converted, so '183 lbs' is never read as 183 kg."""
    text = str(text or "").lower()
    kg = re.search(r"(\d+(?:\.\d+)?)\s*kg", text)
    pounds = re.search(r"(\d+(?:\.\d+)?)\s*(?:lb|pound)", text)
    bare = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*", text)
    if kg or bare:
        value = float((kg or bare)[1])
    elif pounds:
        value = float(pounds[1]) * 0.45359237
    else:
        return None
    return round(value, 1) if 30 <= value <= 200 else None


def _shirt(text):
    value = str(text if text is not None else "").strip()
    return int(value) if value.isdigit() and int(value) <= 99 else None


def _foot(text):
    value = str(text or "").strip().lower()
    return value if value in ("left", "right", "both") else None


def _date(text):
    try:
        return date.fromisoformat(str(text)).isoformat()
    except ValueError:
        return None


def _clip(text, limit):
    return str(text).strip()[:limit] or None if text else None


def _api_football(item):
    p = item.get("player", item)
    birth = p.get("birth") or {}
    full = " ".join(x for x in (p.get("firstname"), p.get("lastname")) if x)
    return {"provider": "api-football", "external_id": str(p["id"]), "sport": "football",
            "name": _clip(p.get("name") or full, 120), "full_name": _clip(full or p.get("name"), 120),
            "date_of_birth": _date(birth.get("date")), "nationality": _clip(p.get("nationality"), 60),
            "height_cm": _number(p.get("height"), 100, 260), "weight_kg": _weight(p.get("weight")),
            "position": _clip(p.get("position"), 40), "team": None, "photo": p.get("photo"),
            "shirt_number": None, "preferred_foot": None}


def _sportsdb(p):
    sport = {"Soccer": "football", "Basketball": "basketball"}.get(p.get("strSport"))
    if not sport:
        return None
    return {"provider": "thesportsdb", "external_id": str(p["idPlayer"]), "sport": sport,
            "name": _clip(p.get("strPlayer"), 120), "full_name": _clip(p.get("strPlayer"), 120),
            "date_of_birth": _date(p.get("dateBorn")), "nationality": _clip(p.get("strNationality"), 60),
            "height_cm": _number(p.get("strHeight"), 100, 260), "weight_kg": _weight(p.get("strWeight")),
            "position": _clip(p.get("strPosition"), 40), "team": _clip(p.get("strTeam"), 120),
            "photo": p.get("strCutout") or p.get("strThumb") or p.get("strRender"),
            "shirt_number": _shirt(p.get("strNumber")), "preferred_foot": _foot(p.get("strSide"))}


def _football_key():
    return os.environ.get("API_FOOTBALL_KEY", "")


def _football(query):
    return _get(f"{_base('API_FOOTBALL_URL', 'https://v3.football.api-sports.io')}/players/profiles?{query}",
                {"x-apisports-key": _football_key()}).get("response") or []


def _thesportsdb(path, field):
    key = os.environ.get("THESPORTSDB_KEY") or "123"
    url = f"{_base('THESPORTSDB_URL', 'https://www.thesportsdb.com/api/v1/json')}/{urllib.parse.quote(key)}/{path}"
    return _get(url).get(field) or []


def search(sport, text):
    """Returns (source name, players)."""
    plain = unicodedata.normalize("NFKD", text.replace("đ", "d").replace("Đ", "D")).encode("ascii", "ignore").decode()
    plain = " ".join(re.sub(r"[^A-Za-z ]", " ", plain).split())
    if len(plain) < 3:
        return None, []
    if sport == "football" and _football_key():
        # The profile search matches surnames, so search the last word and rank full-name matches first.
        words = plain.lower().split()
        found = [_api_football(i) for i in _football("search=" + urllib.parse.quote(max(words[::-1], key=lambda w: len(w) >= 3)))]
        found.sort(key=lambda p: -sum(w in f"{p['name']} {p['full_name']}".lower() for w in words))
        return "api-football", found[:30]
    rows = [_sportsdb(p) for p in _thesportsdb("searchplayers.php?p=" + urllib.parse.quote(plain), "player")]
    return "thesportsdb", [p for p in rows if p and p["sport"] == sport][:30]


def fetch(provider, external_id):
    if not re.fullmatch(r"\d{1,12}", external_id):
        return None
    if provider == "api-football" and _football_key():
        rows = _football("player=" + external_id)
        return _api_football(rows[0]) if rows else None
    if provider == "thesportsdb":
        rows = _thesportsdb("lookupplayer.php?id=" + external_id, "players")
        return _sportsdb(rows[0]) if rows else None
    return None


def has_football_key():
    return bool(_football_key())


def _plain(text):
    text = str(text or "").replace("đ", "d").replace("Đ", "D")
    return " ".join(re.sub(r"[^A-Za-z ]", " ", unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()).split())


def same_person_on_sportsdb(name, born):
    """A TheSportsDB record for the same name and birth date, or None."""
    if not born:
        return None
    rows = [_sportsdb(p) for p in _thesportsdb("searchplayers.php?p=" + urllib.parse.quote(_plain(name)), "player")]
    return next((p for p in rows if p and p["date_of_birth"] == born), None)


def football_id(full_name, born):
    """API-Football ID for a player known elsewhere: only an exact, unique birth date match counts."""
    words = [w for w in _plain(full_name).split() if len(w) >= 3]
    if not born or not words or not has_football_key():
        return None
    found = [_api_football(i) for i in _football("search=" + urllib.parse.quote(words[-1]))]
    matches = [p["external_id"] for p in found if p["date_of_birth"] == born]
    return matches[0] if len(matches) == 1 else None


def season_stats(external_id, season):
    """One row per competition, as reported. Missing figures stay missing."""
    data = _get(f"{_base('API_FOOTBALL_URL', 'https://v3.football.api-sports.io')}/players?id={int(external_id)}&season={int(season)}",
                {"x-apisports-key": _football_key()}).get("response") or []
    rows = []
    for item in (data[0].get("statistics") or []) if data else []:
        part = lambda name: item.get(name) or {}
        games, goals, shots, passes, cards = (part(n) for n in ("games", "goals", "shots", "passes", "cards"))
        rows.append({"team": part("team").get("name"), "competition": part("league").get("name"),
                     "appearances": games.get("appearences"), "starts": games.get("lineups"),
                     "minutes": games.get("minutes"), "rating": games.get("rating"), "number": games.get("number"),
                     "goals": goals.get("total"), "assists": goals.get("assists"),
                     "shots": shots.get("total"), "shots_on": shots.get("on"),
                     "key_passes": passes.get("key"), "tackles": part("tackles").get("total"),
                     "dribbles": part("dribbles").get("success"),
                     "yellow": cards.get("yellow"), "red": cards.get("red")})
    return [r for r in rows if r["appearances"]]


def download_photo(url):
    """Only from the providers' own image hosts. Returns bytes or None."""
    allowed = PHOTO_HOSTS | set(filter(None, os.environ.get("EXTRA_PHOTO_HOSTS", "").split(",")))

    def ok(address):
        parts = urllib.parse.urlsplit(address)
        extra = parts.netloc not in PHOTO_HOSTS
        return parts.netloc in allowed and (parts.scheme == "https" or (extra and parts.scheme == "http"))

    if not url or not ok(url):
        return None
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "PlayerScope/0.1"}), timeout=10) as response:
            data = response.read(5 * 1024 * 1024 + 1)
            return data if ok(response.geturl()) and len(data) <= 5 * 1024 * 1024 else None
    except OSError:
        return None


def _football_get(path):
    return _get(f"{_base('API_FOOTBALL_URL', 'https://v3.football.api-sports.io')}{path}",
                {"x-apisports-key": _football_key()}).get("response") or []


def career(external_id):
    """(clubs with their seasons, seasons that have statistics), newest first."""
    teams = [{"team": (i.get("team") or {}).get("name"), "seasons": sorted(i.get("seasons") or [], reverse=True)}
             for i in _football_get(f"/players/teams?player={int(external_id)}")]
    teams.sort(key=lambda t: t["seasons"][:1], reverse=True)
    seasons = sorted((s for s in _football_get(f"/players/seasons?player={int(external_id)}")
                      if isinstance(s, int) and 2000 <= s <= 2100), reverse=True)
    return teams, seasons
