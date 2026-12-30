"""End-to-end API tests against a live server. TEST_API_DATABASE_URL must be an empty throwaway database."""
import http.server
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

URL = os.environ.get("TEST_API_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_API_DATABASE_URL not set")


def stand_in_provider():
    """A local imitation of both providers, shaped like their documented answers. Invented players."""
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), http.server.BaseHTTPRequestHandler)
    base = f"http://127.0.0.1:{server.server_address[1]}"
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 30

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path.endswith(".png"):
                body = png
            elif "/2023-24/en.1.json" in self.path:
                body = json.dumps({"matches": [
                    {"date": "2023-08-12", "team1": "Alpha", "team2": "Beta", "score": {"ft": [2, 1]}},
                    {"date": "2023-08-19", "team1": "Beta", "team2": "Alpha"}]}).encode()
            elif self.path.endswith("en.1.json"):
                return self.send_error(404)
            elif "/players/teams" in self.path:
                body = json.dumps({"errors": [], "response": [{"team": {"name": "Test FC"}, "seasons": [2023, 2024]}]}).encode()
            elif "/players/seasons" in self.path:
                body = json.dumps({"errors": [], "response": [2019, 2023, 2024]}).encode()
            elif "/players?id=" in self.path and "season=2019" in self.path:
                body = json.dumps({"errors": {"plan": "Free plans do not have access to this season, try from 2022 to 2024."}}).encode()
            elif "/players?id=" in self.path:
                body = json.dumps({"errors": [], "response": [{"statistics": [{
                    "team": {"name": "Test FC"}, "league": {"name": "Test League"},
                    "games": {"appearences": 30, "minutes": 2500, "rating": "7.4"},
                    "goals": {"total": 12, "assists": None}}]}]}).encode()
            elif "/players/profiles" in self.path:
                assert self.headers["x-apisports-key"] == "test-key"
                body = json.dumps({"errors": [], "response": [{"player": {
                    "id": 7, "name": "T. Exampleson", "firstname": "Testo", "lastname": "Exampleson",
                    "birth": {"date": "2000-01-02"}, "nationality": "Testland", "height": "181 cm", "weight": "75",
                    "position": "Attacker", "photo": base + "/7.png"}}]}).encode()
            else:
                row = {"idPlayer": "9", "strPlayer": "Hoop Example", "strSport": "Basketball", "strTeam": "Boston Celtics",
                       "strHeight": "6 ft 7 in (2.01 m)", "strWeight": "220 lb (100 kg)", "strNumber": "7",
                       "dateBorn": "1999-03-04", "strCutout": base + "/9.png"}
                body = json.dumps({"player" if "search" in self.path else "players": [row]}).encode()
            self.send_response(200)
            self.end_headers()
            self.wfile.write(body)

    server.RequestHandlerClass = Handler
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, base


@pytest.fixture(scope="module")
def call(tmp_path_factory):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    provider, base = stand_in_provider()
    env = {**os.environ, "API_FOOTBALL_KEY": "test-key", "API_FOOTBALL_URL": base, "THESPORTSDB_URL": base, "OPENFOOTBALL_URL": base,
           "EXTRA_PHOTO_HOSTS": base.split("//")[1], "DATABASE_URL": URL, "STORAGE_DIR": str(tmp_path_factory.mktemp("media")), "PORT": str(port), "JWT_SECRET": "t" * 40}
    server = subprocess.Popen([sys.executable, str(Path(__file__).parents[1] / "start.py")], env=env)

    def request(method, path, body=None, token=None):
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/v1{path}", method=method,
            data=None if body is None else json.dumps(body).encode(),
            headers={"Authorization": f"Bearer {token}"} if token else {})
        try:
            with urllib.request.urlopen(req, timeout=10) as response:
                return response.status, json.load(response)
        except urllib.error.HTTPError as error:
            return error.code, json.load(error)

    for _ in range(100):
        try:
            request("GET", "/health")
            break
        except urllib.error.URLError:
            time.sleep(0.1)
    request.port, request.env = port, env
    yield request
    server.terminate()
    provider.shutdown()
    server.wait()


def register(call, name):
    status, body = call("POST", "/auth/register",
                        {"email": f"{name}@example.test", "password": "long-password-1", "full_name": name})
    assert status == 201, body
    return body["token"]


def test_workflow_and_permissions(call):
    assert call("GET", "/players")[0] == 401
    assert call("GET", "/players", token="garbage")[0] == 401
    author, other = register(call, "author"), register(call, "other")

    def post(path, body, token=author):
        status, data = call("POST", path, body, token)
        assert status == 201, (path, data)
        return data["id"]

    reference = call("GET", "/reference", token=author)[1]
    season = next(s["id"] for s in reference["seasons"] if s["label"] == "2026/27")
    cup = post("/competitions", {"sport": "football", "name": "Test Cup", "country": "Testland"})
    home = post("/teams", {"sport": "football", "name": "Test A", "country": "Testland",
                           "competition_id": cup, "season_id": season})
    away = post("/teams", {"sport": "football", "name": "Test B", "country": "Testland"})
    match = post("/matches", {"sport": "football", "competition_id": cup, "season_id": season,
                              "home_team_id": home, "away_team_id": away, "kickoff_at": "2026-05-01T18:00"})
    player = post("/players", {"sport": "football", "full_name": "Test O'Player %_"})
    assert call("GET", "/players?q=o%27player%20%25_", token=author)[1]["total"] == 1

    report = {"player_id": player, "match_id": match, "statistics": {"goals": 1, "minutes": 90}}
    bad = call("POST", "/scout/submissions", {**report, "statistics": {"goals": -1}}, author)
    assert bad[0] == 422 and "goals" in bad[1]["fields"]
    submission = post("/scout/submissions", report)
    assert call("POST", "/scout/submissions", report, author)[0] == 409

    path = f"/scout/submissions/{submission}"
    assert call("GET", path, token=other)[0] == 404
    assert call("PUT", path, report, other)[0] == 404
    assert call("POST", f"{path}/submit", {}, other)[0] == 404
    assert call("GET", "/scout/submissions", token=other)[1] == []
    assert call("POST", f"{path}/submit", {}, author)[0] == 200
    assert call("POST", f"{path}/submit", {}, author)[0] == 409

    # Submitted is not verified: nothing may reach the player's verified statistics.
    detail = call("GET", f"/players/{player}", token=author)[1]
    assert detail["verified"] == [] and detail["pending_submissions"] == 1


def test_login_is_rate_limited(call):
    attempt = {"email": "nobody@example.test", "password": "wrong-password"}
    assert [call("POST", "/auth/login", attempt)[0] for _ in range(6)] == [401] * 5 + [429]


def test_catalogue_is_loaded_by_country_and_league(call):
    reference = call("GET", "/reference", token=register(call, "reader"))[1]
    league = next(c for c in reference["competitions"] if c["name"] == "Premier League")
    season = next(s["id"] for s in reference["seasons"] if s["label"] == "2026/27")
    members = [m for m in reference["memberships"]
               if m["competition_id"] == league["id"] and m["season_id"] == season]
    assert league["country"] == "England" and len(members) == 20


def test_video_upload_worker_mapping_and_permissions(call, tmp_path):
    pytest.importorskip("cv2")
    tests = Path(__file__).parent
    owner, stranger = register(call, "filmer"), register(call, "stranger")

    def send(data, token=owner):
        req = urllib.request.Request(f"http://127.0.0.1:{call.port}/api/v1/analysis/videos?sport=football&name=../a.webm",
                                     data=data, method="POST", headers={"Authorization": f"Bearer {token}"})
        try:
            with urllib.request.urlopen(req, timeout=20) as response:
                return response.status, json.load(response)
        except urllib.error.HTTPError as error:
            return error.code, json.load(error)

    assert send(b"not a video at all")[0] == 415
    clip = tmp_path / "clip.webm"
    subprocess.run([sys.executable, str(tests / "make_video.py"), str(clip)], check=True)
    status, job = send(clip.read_bytes())
    assert status == 201
    stored = list(Path(call.env["STORAGE_DIR"]).iterdir())
    assert len(stored) == 1 and stored[0].suffix == ".webm"  # no leftovers, name not taken from the client
    subprocess.run([sys.executable, str(tests / "fake_worker.py")], env=call.env, check=True)

    path = f"/analysis/jobs/{job['id']}"
    detail = call("GET", path, token=owner)[1]
    assert detail["status"] == "completed" and len(detail["tracks"]) == 2
    assert all(t["player_id"] is None for t in detail["tracks"])  # identity is never assumed
    for method, url in (("GET", path), ("DELETE", path)):
        assert call(method, url, token=stranger)[0] == 404

    player = call("POST", "/players", {"sport": "football", "full_name": "Filmed Player"}, owner)[1]["id"]
    other = call("POST", "/players", {"sport": "basketball", "full_name": "Wrong Sport"}, owner)[1]["id"]
    assert call("PUT", f"{path}/tracks/1/player", {"player_id": other}, owner)[0] == 422
    assert call("PUT", f"{path}/tracks/1/player", {"player_id": player}, owner)[0] == 200
    before = call("GET", f"{path}/players/{player}", token=owner)[1]
    assert before["metrics"] is None
    calibration = {"points": [[0, 0], [1, 0], [1, 1], [0, 1]], "reference": "full", "direction": "right"}
    assert call("PUT", f"{path}/calibration", {**calibration, "points": [[0, 0]]}, owner)[0] == 422
    assert call("PUT", f"{path}/calibration", calibration, owner)[0] == 200
    movement = call("GET", f"/players/{player}/movement", token=owner)[1]
    assert movement[0]["metrics"]["attacking_third"] > 0.5
    assert call("GET", f"/players/{player}/movement", token=stranger)[1] == []
    assert call("DELETE", path, token=owner)[0] == 200
    assert list(Path(call.env["STORAGE_DIR"]).iterdir()) == []


def test_review_publishes_verified_statistics_and_report(call):
    # "author" was the first account of this server, so it is the admin.
    admin = call("POST", "/auth/login", {"email": "author@example.test", "password": "long-password-1"})[1]["token"]
    scout = register(call, "junior")
    waiting = call("GET", "/scout/submissions", token=admin)[1]
    sub = next(s for s in waiting if s["status"] == "submitted")
    path = f"/scout/reviews/{sub['id']}"
    assert call("POST", f"{path}/approve", {}, scout)[0] == 403
    assert call("POST", f"{path}/reject", {"comment": " "}, admin)[0] == 422
    assert call("POST", f"{path}/approve", {"statistics": {"goals": 2, "minutes": 90}}, admin)[0] == 200
    assert call("POST", f"{path}/approve", {}, admin)[0] == 409
    data = call("GET", f"/players/{sub['player_id']}/analytics", token=scout)[1]
    assert data["summary"]["totals"] == {"goals": 2, "minutes": 90} and data["summary"]["rates"] == {"goals": 2.0}
    report = call("GET", f"/players/{sub['player_id']}/report", token=scout)[1]
    assert report["rates"] == {"goals": 2.0} and not report["llm_available"]
    assert call("POST", f"/players/{sub['player_id']}/report", {}, scout)[0] == 409
    assert call("GET", "/users", token=scout)[0] == 403


def test_events_are_verified_with_the_submission_and_photo_is_checked(call):
    token = call("POST", "/auth/login", {"email": "author@example.test", "password": "long-password-1"})[1]["token"]
    reference = call("GET", "/reference", token=token)[1]
    match = next(m for m in reference["matches"] if m["sport"] == "football")
    player = call("POST", "/players", {"sport": "football", "full_name": "Event Player"}, token)[1]["id"]
    body = {"player_id": player, "match_id": match["id"], "statistics": {"goals": 1},
            "events": [{"type": "shot", "outcome": "goal", "x": 0.9, "y": 0.5}]}
    bad = {**body, "events": [{"type": "shot", "outcome": "goal", "x": 2, "y": 0}]}
    assert call("POST", "/scout/submissions", bad, token)[0] == 422
    sub = call("POST", "/scout/submissions", body, token)[1]["id"]
    assert call("POST", f"/scout/submissions/{sub}/submit", {}, token)[0] == 200
    assert call("GET", f"/players/{player}/analytics", token=token)[1]["events"] == []
    assert call("POST", f"/scout/reviews/{sub}/approve", {}, token)[0] == 200
    assert len(call("GET", f"/players/{player}/analytics", token=token)[1]["events"]) == 1

    def send(data):
        req = urllib.request.Request(f"http://127.0.0.1:{call.port}/api/v1/players/{player}/photo", data=data,
                                     method="POST", headers={"Authorization": f"Bearer {token}"})
        try:
            with urllib.request.urlopen(req, timeout=10) as response:
                return response.status
        except urllib.error.HTTPError as error:
            return error.code

    assert send(b"<svg onload=alert(1)>") == 415
    assert send(b"\x89PNG\r\n\x1a\n" + b"0" * 20) == 201
    assert call("GET", f"/players/{player}", token=token)[1]["photo_media_id"]


def test_online_search_and_import_with_photo(call):
    token = register(call, "searcher")
    found = call("GET", "/provider/players?sport=football&q=Testo%20Examples%C3%B3n", token=token)[1]
    assert found["source"] == "api-football" and found["players"][0]["player_id"] is None
    body = {"provider": "api-football", "external_id": "7"}
    status, first = call("POST", "/provider/import", body, token)
    assert status == 201 and call("POST", "/provider/import", body, token)[1] == first  # no duplicate
    player = call("GET", f"/players/{first['id']}", token=token)[1]
    assert player["full_name"] == "Testo Exampleson" and player["height_cm"] == 181 and player["photo_media_id"]

    hoop = call("GET", "/provider/players?sport=basketball&q=hoop", token=token)[1]["players"][0]
    assert hoop["height_cm"] == 201 and hoop["weight_kg"] == 100  # metric figures, not feet and pounds
    other = call("POST", "/provider/import", {"provider": "thesportsdb", "external_id": "9"}, token)[1]
    assert call("GET", f"/players/{other['id']}", token=token)[1]["team"] == "Boston Celtics"
    assert call("POST", "/provider/import", {"provider": "thesportsdb", "external_id": "../1"}, token)[0] == 404


def test_provider_refresh_and_season_statistics(call):
    admin = register(call, "stats")
    football = call("POST", "/provider/import", {"provider": "api-football", "external_id": "7"}, admin)[1]["id"]
    assert call("POST", f"/players/{football}/provider-stats", {"season": 2024}, admin)[0] == 200
    stored = call("GET", f"/players/{football}/provider-stats", token=admin)[1]
    assert stored[0]["rows"][0]["goals"] == 12 and stored[0]["rows"][0]["assists"] is None
    detail = call("GET", f"/players/{football}", token=admin)[1]
    assert detail["verified"] == []  # provider figures never become verified statistics
    hoop = call("POST", "/provider/import", {"provider": "thesportsdb", "external_id": "9"}, admin)[1]["id"]
    assert call("POST", f"/players/{hoop}/provider-refresh", {}, admin)[0] == 200
    assert call("GET", f"/players/{hoop}", token=admin)[1]["shirt_number"] == 7
    # A player known from elsewhere is matched only when name and birth date agree.
    for born, expected in (("1990-01-01", 404), ("2000-01-02", 200)):
        manual = call("POST", "/players", {"sport": "football", "full_name": "Testo Exampleson",
                                            "date_of_birth": born}, admin)[1]["id"]
        status = call("POST", f"/players/{manual}/provider-stats", {"season": 2024}, admin)[0]
        # The imported record already owns the provider ID, so the insert is skipped but figures still load.
        assert status == expected


def test_history_results_and_career(call):
    token = register(call, "historian")
    status, body = call("GET", "/history/results?league=en.1&season=2023-24", token=token)
    assert status == 200 and body["matches"][1]["home_goals"] is None
    assert [(r["team"], r["points"]) for r in body["standings"]] == [("Alpha", 3), ("Beta", 0)]
    assert call("GET", "/history/results?league=en.1&season=2012-13", token=token)[0] == 404
    assert call("GET", "/history/results?league=../x&season=2023-24", token=token)[0] == 422
    player = call("POST", "/provider/import", {"provider": "api-football", "external_id": "7"}, token)[1]["id"]
    status, done = call("POST", f"/players/{player}/provider-history", {}, token)
    assert status == 200 and done["blocked"] == [2019] and done["remaining"] == 0
    assert done["teams"][0]["team"] == "Test FC"
    assert {s["season"] for s in call("GET", f"/players/{player}/provider-stats", token=token)[1]} >= {2024, 2023}
