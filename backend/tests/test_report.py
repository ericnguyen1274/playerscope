from app.domain.report import build_report, summarise


def match(**values):
    return {"match": "m", "date": "2026-01-01", "values": values}


def test_per_90_uses_only_matches_with_minutes():
    s = summarise("football", [match(minutes=45, goals=1), match(goals=5)])
    assert s["rates"]["goals"] == 2.0 and s["totals"]["goals"] == 6


def test_no_data_means_no_claims():
    r = build_report({"sport": "football", "full_name": "X"}, summarise("football", []), [], [], None)
    assert r["roles"] == r["strengths"] == r["improve"] == r["trend"] == []
    assert any("No verified" in text for text in r["limitations"])


def test_strengths_need_peers_and_cite_numbers():
    me = summarise("basketball", [match(assists=9, turnovers=6)])
    peers = [summarise("basketball", [match(assists=4, turnovers=2)]) for _ in range(3)]
    r = build_report({"sport": "basketball", "full_name": "X"}, me, [match(assists=9)], peers, None)
    assert any("assists: 9.0 per game against an average of 4.0" in t for t in r["strengths"])
    assert any("turnovers" in t for t in r["improve"])
    assert r["roles"][0]["role"] == "Playmaker"


def test_photo_download_is_limited_to_provider_hosts():
    from app.providers import download_photo

    for url in ("http://169.254.169.254/x.png", "file:///etc/passwd", "https://example.com/a.png",
                "http://media.api-sports.io/a.png"):
        assert download_photo(url) is None


def test_weight_in_pounds_is_converted():
    from app.providers import _weight
    assert _weight("183 lbs") == 83.0 and _weight("220 lb (100 kg)") == 100 and _weight("75") == 75
    assert _weight("13 st 2") is None
