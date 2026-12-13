"""Mått som rapporten visar utöver grinden: troligt spann för PF, kurvan,
största nedgången, uppdelningar, varning för liten stopp och exempeldagar.
"""
import numpy as np
import pandas as pd

from .. import report

SIDES = {1: "Köp", -1: "Sälj"}
REASONS = ["mål", "stopp", "tid"]


def pf_span(trades: pd.DataFrame, cost=report.COST, n: int = 2000, seed: int = 0) -> tuple:
    """Troligt spann för PF: 5:e till 95:e percentilen när handelsdagarna dras om
    n gånger med återläggning. Hela dagar dras, så att affärer samma dag hålls ihop.

    (None, None) när spannet inte går att räkna: färre än två dagar med affärer,
    eller så få förluster att den övre gränsen blir oändlig.
    """
    r = report.r_series(trades, cost)
    days = pd.Series(list(trades["date"]), index=r.index)
    wins = r.clip(lower=0).groupby(days).sum().to_numpy()
    losses = (-r.clip(upper=0)).groupby(days).sum().to_numpy()
    if len(wins) < 2:
        return (None, None)
    pick = np.random.default_rng(seed).integers(0, len(wins), size=(n, len(wins)))
    w, l = wins[pick].sum(axis=1), losses[pick].sum(axis=1)
    pf = np.sort(np.divide(w, l, out=np.full(n, np.inf), where=l > 0))  # utan förluster: oändlig
    lo, hi = pf[int(np.floor(0.05 * (n - 1)))], pf[int(np.ceil(0.95 * (n - 1)))]
    if not np.isfinite(hi):
        return (None, None)
    return (round(float(lo), 2), round(float(hi), 2))


def equity(trades: pd.DataFrame, cost=report.COST) -> list:
    """En rad per affär: datum, affärens R och summan så långt."""
    r = report.r_series(trades, cost)
    return [dict(date=str(d), r=round(float(x), 2), sum=round(float(s), 2))
            for d, x, s in zip(trades["date"], r, r.cumsum())]


def worst_drawdown(trades: pd.DataFrame, cost=report.COST) -> dict | None:
    """Största nedgången från en topp: datum för toppen (None om toppen är
    starten), datum för botten och djupet i R. None om kurvan aldrig går ned."""
    r = report.r_series(trades, cost).reset_index(drop=True)
    if r.empty:
        return None
    eq = r.cumsum()
    peak = eq.cummax().clip(lower=0)
    down = peak - eq
    bottom = int(down.idxmax())
    if down[bottom] <= 0:
        return None
    dates = [str(d) for d in trades["date"]]
    at_peak = [i for i in range(bottom) if eq[i] == peak[bottom]] if peak[bottom] > 0 else []
    return {"from": dates[at_peak[-1]] if at_peak else None, "to": dates[bottom],
            "depth": round(float(down[bottom]), 1)}


def split(trades: pd.DataFrame, cost, column: str) -> list:
    """Nyckeltal per grupp. column är "side" (Köp, Sälj) eller "reason" (mål, stopp, tid)."""
    r = report.r_series(trades, cost)
    if column == "side":
        groups = [(SIDES[k], trades["side"] == k) for k in (1, -1)]
    else:
        seen = list(trades[column].unique())
        order = [x for x in REASONS if x in seen] + sorted(x for x in seen if x not in REASONS)
        groups = [(x, trades[column] == x) for x in order]
    rows = []
    for label, mask in groups:
        if mask.any():
            s = report.stats(r[mask])
            rows.append(dict(label=label, trades=s["trades"], net_r=s["net_r"], pf=s["pf"], win_rate=s["win_rate"]))
    return rows


def small_risk(trades: pd.DataFrame, cost=report.COST, factor: float = 10.0) -> list:
    """Radnummer för affärer där stoppen är mindre än factor gånger kostnaden.
    Där äter kostnaden en stor del av risken och R-talen blir opålitliga."""
    small = trades["risk_pts"] < factor * report.as_cost(cost).per_trade(trades)
    return [i for i, flag in enumerate(small) if flag]


def example_days(trades: pd.DataFrame, n: int = 3, seed: int = 0) -> list:
    """Radnummer för n slumpvis dragna affärer (fast frö), i datumordning.
    Slumpen väljer, så att exemplen inte blir de snyggaste."""
    if len(trades) <= n:
        return list(range(len(trades)))
    return sorted(int(i) for i in np.random.default_rng(seed).choice(len(trades), size=n, replace=False))
