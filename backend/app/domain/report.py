"""Evidence-based player analysis. Every statement carries the figures behind it; nothing is filled in."""
from app.domain.stats import METRICS, derive

LOWER_IS_BETTER = {"turnovers", "fouls", "yellow_cards", "red_cards"}
NOT_SUMMED = {"minutes", "pass_accuracy", "top_speed_kmh", "plus_minus"}
MIN_PEERS = 3


def summarise(sport, matches):
    """Totals, per-90 (football) or per-game (basketball) rates, and derived percentages."""
    totals, counts, minutes_for = {}, {}, {}
    for match in matches:
        for key, value in match["values"].items():
            totals[key] = totals.get(key, 0) + value
            counts[key] = counts.get(key, 0) + 1
            minutes_for[key] = minutes_for.get(key, 0) + match["values"].get("minutes", 0)
    rates = {}
    for key, total in totals.items():
        if key in NOT_SUMMED:
            continue
        if sport == "football":
            # Only matches that recorded both the metric and the minutes can be expressed per 90.
            paired = [m["values"] for m in matches if key in m["values"] and m["values"].get("minutes")]
            if paired:
                rates[key] = round(sum(v[key] for v in paired) * 90 / sum(v["minutes"] for v in paired), 2)
        else:
            rates[key] = round(total / counts[key], 2)
    return {"matches": len(matches), "totals": totals, "rates": rates,
            "percentages": derive(sport, totals) if sport == "basketball" else {}}


def _roles(sport, rates, movement):
    roles = []
    add = lambda role, why: roles.append({"role": role, "evidence": why})
    if movement:
        m = movement["metrics"]
        labels = {s["label"] for s in movement["style"]}
        wide = next((side for side in ("left", "right") if f"Favours the {side} side" in labels), None)
        if sport == "football" and movement["style"]:
            if "Plays high up the pitch" in labels:
                add(f"{wide.title()} winger" if wide else "Forward",
                    f"{round(m['attacking_third'] * 100)}% attacking third" + (f", {round(m[wide] * 100)}% {wide} side" if wide else ""))
            elif "Stays deep" in labels:
                add(f"{wide.title()} full-back" if wide else "Centre-back or holding midfielder",
                    f"{round(m['defensive_third'] * 100)}% defensive third")
            elif "Operates in midfield" in labels:
                add(f"Wide {wide} midfielder" if wide else "Central midfielder", f"{round(m['middle_third'] * 100)}% middle third")
        elif movement["style"]:
            if "Plays inside" in labels:
                add("Interior big", f"{round(m['paint_share'] * 100)}% of frontcourt time in the paint")
            if "Perimeter player" in labels:
                add("Perimeter guard or wing", f"{round(m['perimeter_share'] * 100)}% of frontcourt time beyond the arc")
    checks = ([("key_passes", 2, "Chance creator"), ("goals", 0.5, "Goal threat"), ("tackles", 2.5, "Ball winner")]
              if sport == "football" else
              [("assists", 6, "Playmaker"), ("points", 18, "Scoring option"), ("rebounds", 9, "Rebounding big"), ("blocks", 1.5, "Rim protector")])
    for key, threshold, role in checks:
        if rates.get(key, 0) >= threshold:
            add(role, f"{rates[key]} {key.replace('_', ' ')} {'per 90' if sport == 'football' else 'per game'}")
    return roles


FORMATIONS = {"winger": ["4-3-3", "3-4-3"], "Forward": ["4-4-2", "3-5-2"], "full-back": ["4-3-3", "4-2-3-1"],
              "Centre-back": ["3-5-2", "4-4-2"], "midfield": ["4-2-3-1", "4-3-3", "3-5-2"]}


def build_report(player, summary, matches, peers, movement):
    sport, rates = player["sport"], summary["rates"]
    labels = {m["key"]: m["label"].lower() for m in METRICS[sport]}
    unit = "per 90" if sport == "football" else "per game"
    strengths, improve, limitations = [], [], []
    for key, value in rates.items():
        values = [p["rates"][key] for p in peers if key in p["rates"]]
        if len(values) < MIN_PEERS:
            continue
        average = sum(values) / len(values)
        if average <= 0:
            continue
        ratio = value / average
        if key in LOWER_IS_BETTER:
            ratio = 2 - ratio
        line = f"{labels.get(key, key)}: {value} {unit} against an average of {round(average, 2)} for {len(values)} other players"
        if ratio >= 1.2:
            strengths.append(line)
        elif ratio <= 0.8:
            improve.append(line)

    trend = []
    if len(matches) >= 4:
        key = "goals" if sport == "football" else "points"
        series = [m["values"][key] for m in matches if key in m["values"]]
        if len(series) >= 4:
            recent, earlier = series[-3:], series[:-3]
            a, b = sum(recent) / len(recent), sum(earlier) / len(earlier)
            trend.append(f"{labels[key]}: {round(a, 2)} a match in the last 3, {round(b, 2)} before that")
    if not matches:
        limitations.append("No verified match statistics. Submit a report and have it approved.")
    elif len(matches) < 5:
        limitations.append(f"Only {len(matches)} verified match(es); treat patterns with caution.")
    if len(peers) < MIN_PEERS:
        limitations.append(f"Strengths and weaknesses need verified data for at least {MIN_PEERS} other players.")
    if not movement:
        limitations.append("No calibrated video analysis, so movement style is unavailable.")
    elif not movement["style"]:
        limitations.append(movement["note"])
    else:
        limitations.append("Movement comes from one video and an estimated camera calibration.")

    roles = _roles(sport, rates, movement)
    formations = sorted({f for r in roles for key, shapes in FORMATIONS.items() if key in r["role"] for f in shapes}) \
        if sport == "football" else []
    return {
        "overview": f"{player['full_name']}: {len(matches)} verified match(es), "
                    f"{'video analysed' if movement else 'no calibrated video'}.",
        "roles": roles, "formations": formations,
        "movement": [f"{s['label']}: {s['evidence']}" for s in movement["style"]] if movement else [],
        "strengths": strengths, "improve": improve, "trend": trend,
        "rates": {labels.get(k, k): v for k, v in rates.items()}, "unit": unit,
        "percentages": summary["percentages"], "limitations": limitations,
    }
