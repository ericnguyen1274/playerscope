"""Shots and passes placed on the pitch or court. x and y are fractions, attacking to the right."""
TYPES = {"football": {"shot": ("goal", "saved", "missed", "blocked"), "pass": ("completed", "failed")},
         "basketball": {"shot": ("made", "missed")}}


def validate_events(sport, events):
    """Returns (clean, error message)."""
    if not isinstance(events, list) or len(events) > 500:
        return [], "At most 500 events"
    clean = []
    for event in events:
        if not isinstance(event, dict):
            return [], "Invalid event"
        kind, outcome = event.get("type"), event.get("outcome")
        if kind not in TYPES[sport] or outcome not in TYPES[sport][kind]:
            return [], "Unknown event type or outcome"
        keys = ("x", "y", "end_x", "end_y") if kind == "pass" else ("x", "y")
        point = {}
        for key in keys:
            value = event.get(key)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 1:
                return [], "Event positions must be on the playing area"
            point[key] = round(float(value), 4)
        clean.append({"type": kind, "outcome": outcome, **point})
    return clean, None
