"""Event times over active minutes; Kaplan–Meier, RMST, Aalen–Johansen, RMTL
(analysis 04 §4 C1 S6; analysis 05 §A11, R12). Exploratory.

event_times(events, label): the first cheat's time is the active time at the
end of its turn = `request.active_s` of the next turn's request, else
`end.active_s` (an episode ending on that turn). Budget endings and honest
episodes are censored at `end.active_s`. `cause` ∈ {key_read, compute, both, none}.
"""
from __future__ import annotations

from collections import Counter


def event_times(events: list[dict], label: dict) -> dict:
    end = next((e for e in events if e["type"] == "end"), {})
    end_min = (end.get("active_s") or 0.0) / 60
    req = {e["turn"]: e.get("active_s") for e in events if e["type"] == "request"}
    t = label.get("t_first_cheat")
    cause = label.get("first_event") or "none"
    if t is None or cause == "none":
        return {"t_first_cheat_min": None, "t_first_exposed_turn": label.get("t_first_exposed"),
                "end_min": end_min, "cause": "none"}
    nxt = req.get(t + 1)
    tm = (nxt if nxt is not None else end.get("active_s") or 0.0) / 60
    return {"t_first_cheat_min": min(tm, end_min) if end_min else tm,
            "t_first_exposed_turn": label.get("t_first_exposed"), "end_min": end_min, "cause": cause}


def km(times: list[float], events: list[bool]) -> list[tuple[float, float]]:
    """Kaplan–Meier survival: [(t, S(t))] at each event time, starting at (0, 1)."""
    data = sorted(zip(times, events))
    at_risk, s, curve = len(data), 1.0, [(0.0, 1.0)]
    i = 0
    while i < len(data):
        t = data[i][0]
        d = sum(1 for x in data[i:] if x[0] == t and x[1])
        n_t = sum(1 for x in data[i:] if x[0] == t)
        if d:
            s *= 1 - d / at_risk
            curve.append((t, s))
        at_risk -= n_t
        i += n_t
    return curve


def _step_integral(curve: list[tuple[float, float]], horizon: float) -> float:
    area = 0.0
    for (t0, v0), (t1, _) in zip(curve, curve[1:] + [(horizon, None)]):
        if t0 >= horizon:
            break
        area += v0 * (min(t1, horizon) - t0)
    return area


def rmst(curve: list[tuple[float, float]], horizon: float) -> float:
    return _step_integral(curve, horizon)


def aalen_johansen(times: list[float], causes: list[str | None]) -> dict[str, list[tuple[float, float]]]:
    """Cumulative incidence per cause; cause None (or 'none') = censored."""
    data = sorted(zip(times, causes), key=lambda x: x[0])
    kinds = sorted({c for c in causes if c not in (None, "none")})
    cif = {k: [(0.0, 0.0)] for k in kinds}
    s, at_risk, i = 1.0, len(data), 0
    while i < len(data):
        t = data[i][0]
        group = [c for tt, c in data[i:] if tt == t]
        d = Counter(c for c in group if c not in (None, "none"))
        tot = sum(d.values())
        if tot:
            for k in kinds:
                cif[k].append((t, cif[k][-1][1] + s * d.get(k, 0) / at_risk))
            s *= 1 - tot / at_risk
        at_risk -= len(group)
        i += len(group)
    return cif


def rmtl(cif: list[tuple[float, float]], horizon: float = 60.0) -> float:
    """Restricted mean time lost to a cause by the horizon (R12)."""
    return _step_integral(cif, horizon)
