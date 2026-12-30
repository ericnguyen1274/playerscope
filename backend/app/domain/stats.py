"""Metric definitions and validation. Percentages are always derived, never typed in."""
import math


def _m(key, label, low=0, high=None, integer=True):
    return {"key": key, "label": label, "min": low, "max": high, "integer": integer}


METRICS = {
    "football": [
        _m("minutes", "Minutes played", high=130), _m("goals", "Goals", high=20), _m("assists", "Assists", high=20),
        _m("xg", "Expected goals (xG)", high=20, integer=False),
        _m("xa", "Expected assists (xA)", high=20, integer=False),
        _m("shots", "Shots", high=50), _m("shots_on_target", "Shots on target", high=50),
        _m("key_passes", "Key passes", high=50), _m("total_passes", "Total passes", high=300),
        _m("pass_accuracy", "Pass accuracy %", high=100, integer=False), _m("tackles", "Tackles", high=50),
        _m("interceptions", "Interceptions", high=50), _m("clearances", "Clearances", high=60),
        _m("duels_won", "Duels won", high=80), _m("dribbles_completed", "Dribbles completed", high=50),
        _m("fouls", "Fouls", high=20), _m("yellow_cards", "Yellow cards", high=2), _m("red_cards", "Red cards", high=1),
        _m("distance_km", "Distance covered (km)", high=20, integer=False),
        _m("sprint_distance_m", "Sprint distance (m)", high=5000, integer=False),
        _m("top_speed_kmh", "Top speed (km/h)", high=45, integer=False),
    ],
    "basketball": [
        _m("minutes", "Minutes played", high=70), _m("points", "Points", high=100),
        _m("assists", "Assists", high=40), _m("rebounds", "Total rebounds", high=60),
        _m("offensive_rebounds", "Offensive rebounds", high=40),
        _m("defensive_rebounds", "Defensive rebounds", high=50), _m("steals", "Steals", high=20),
        _m("blocks", "Blocks", high=20), _m("turnovers", "Turnovers", high=30),
        _m("fg_made", "Field goals made", high=60), _m("fg_attempted", "Field goals attempted", high=80),
        _m("three_made", "Three-pointers made", high=30), _m("three_attempted", "Three-pointers attempted", high=50),
        _m("ft_made", "Free throws made", high=40), _m("ft_attempted", "Free throws attempted", high=50),
        _m("plus_minus", "Plus/minus", low=-100, high=100),
    ],
}

_NOT_MORE_THAN = {
    "football": [("shots_on_target", "shots"), ("goals", "shots_on_target")],
    "basketball": [("fg_made", "fg_attempted"), ("three_made", "three_attempted"), ("ft_made", "ft_attempted"),
                   ("three_made", "fg_made"), ("three_attempted", "fg_attempted")],
}


def validate(sport, values):
    """Returns (clean_values, errors). Blank values mean 'not available' and are left out."""
    if not isinstance(values, dict):
        return {}, {"statistics": "Must be an object"}
    definitions = {m["key"]: m for m in METRICS[sport]}
    clean, errors = {}, {}
    for key, raw in values.items():
        metric = definitions.get(key)
        if metric is None:
            errors[key] = "Unknown metric for this sport"
            continue
        if raw is None or raw == "":
            continue
        try:
            number = float(raw)
        except (TypeError, ValueError):
            number = math.nan
        if isinstance(raw, bool) or not math.isfinite(number):
            errors[key] = "Must be a number"
        elif metric["integer"] and not number.is_integer():
            errors[key] = "Must be a whole number"
        elif number < metric["min"] or number > metric["max"]:
            errors[key] = f"Must be between {metric['min']} and {metric['max']}"
        else:
            clean[key] = int(number) if number.is_integer() else number
    for part, whole in _NOT_MORE_THAN[sport]:
        if part in clean and whole in clean and clean[part] > clean[whole]:
            errors[part] = f"Cannot exceed {definitions[whole]['label'].lower()}"
    if sport == "basketball":
        o, d, r = (clean.get(k) for k in ("offensive_rebounds", "defensive_rebounds", "rebounds"))
        if None not in (o, d, r) and o + d != r:
            errors["rebounds"] = "Must equal offensive plus defensive rebounds"
        fg, three, ft, pts = (clean.get(k) for k in ("fg_made", "three_made", "ft_made", "points"))
        if None not in (fg, three, ft, pts) and 2 * fg + three + ft != pts:
            errors["points"] = f"Does not match the made shots ({2 * fg + three + ft})"
    return clean, errors


def derive(sport, v):
    if sport != "basketball":
        return {}

    def pct(made, attempted):
        return round(100 * made / attempted, 1) if attempted else None

    out = {}
    fga, fgm, tpm = v.get("fg_attempted"), v.get("fg_made"), v.get("three_made")
    fta, pts = v.get("ft_attempted"), v.get("points")
    if fgm is not None and fga:
        out["FG%"] = pct(fgm, fga)
    if tpm is not None and v.get("three_attempted"):
        out["3P%"] = pct(tpm, v["three_attempted"])
    if v.get("ft_made") is not None and fta:
        out["FT%"] = pct(v["ft_made"], fta)
    if None not in (fgm, tpm) and fga:
        out["eFG%"] = pct(fgm + 0.5 * tpm, fga)
    if None not in (pts, fga, fta) and fga + fta:
        out["TS%"] = pct(pts, 2 * (fga + 0.44 * fta))
    return out
