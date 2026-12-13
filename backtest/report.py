"""Nyckeltal i R och grinden.

R för en affär = (punkter − kostnad) / risk i punkter.

Grinden (samma som i planen, plus två tillägg):
  1. minst 100 affärer
  2. PF minst 1,3 med normal kostnad (3 punkter)
  3. största nedgång högst 15R
  4. tillägg: PF minst 1,1 med dubbel kostnad (6 punkter)
  5. tillägg: minst 70 % av hela kalenderår plus (normal kostnad)
"""
import pandas as pd

COST = 3.0
GATE = dict(min_trades=100, min_pf=1.3, max_dd=15.0, min_pf_double_cost=1.1, min_good_years=0.7)


def r_series(trades: pd.DataFrame, cost: float) -> pd.Series:
    return (trades["pts"] - cost) / trades["risk_pts"]


def stats(r: pd.Series) -> dict:
    if r.empty:
        return dict(trades=0, net_r=0.0, pf=float("nan"), max_dd=0.0, win_rate=float("nan"))
    wins, losses = r[r > 0].sum(), -r[r < 0].sum()
    equity = r.cumsum()
    dd = (equity.cummax().clip(lower=0) - equity).max()
    return dict(trades=len(r), net_r=round(r.sum(), 1),
                pf=round(wins / losses, 2) if losses > 0 else float("inf"),
                max_dd=round(dd, 1), win_rate=round((r > 0).mean() * 100))


def by_year(trades: pd.DataFrame, cost: float) -> pd.DataFrame:
    r = r_series(trades, cost)
    years = pd.to_datetime(trades["date"]).dt.year
    return pd.DataFrame({y: stats(r[years == y]) for y in sorted(years.unique())}).T


def gate(trades: pd.DataFrame, cost: float = COST) -> list:
    """Lista med (krav, uppfyllt, värde)."""
    s = stats(r_series(trades, cost))
    s2 = stats(r_series(trades, cost * 2))
    yr = by_year(trades, cost)
    full = yr.iloc[1:-1] if len(yr) > 2 else yr  # första och sista året kan vara ofullständiga
    good = (full["net_r"] > 0).mean() if len(full) else 0.0
    g = GATE
    return [
        (f"minst {g['min_trades']} affärer", s["trades"] >= g["min_trades"], s["trades"]),
        (f"PF minst {g['min_pf']} ({cost:g} p kostnad)", s["pf"] >= g["min_pf"], s["pf"]),
        (f"nedgång högst {g['max_dd']:g}R", s["max_dd"] <= g["max_dd"], s["max_dd"]),
        (f"PF minst {g['min_pf_double_cost']} med dubbel kostnad", s2["pf"] >= g["min_pf_double_cost"], s2["pf"]),
        (f"minst {g['min_good_years']:.0%} av hela år plus", good >= g["min_good_years"], f"{good:.0%}"),
    ]


def text_report(name: str, period: str, trades: pd.DataFrame, cost: float = COST) -> str:
    lines = [f"Strategi: {name}   Period: {period}", ""]
    if trades.empty:
        return "\n".join(lines + ["Inga affärer."])
    for label, c in (("Normal kostnad", cost), ("Dubbel kostnad", cost * 2)):
        s = stats(r_series(trades, c))
        lines.append(f"{label} ({c:g} p): {s['trades']} affärer, PF {s['pf']}, {s['net_r']:+}R, "
                     f"nedgång {s['max_dd']}R, vinst {s['win_rate']} %")
    lines += ["", "År för år (normal kostnad):", by_year(trades, cost).to_string(), "", "Grind:"]
    results = gate(trades, cost)
    for label, ok, val in results:
        lines.append(f"  [{'OK' if ok else 'NEJ'}] {label}: {val}")
    lines.append("")
    lines.append("GODKÄND" if all(ok for _, ok, _ in results) else "UNDERKÄND")
    reasons = trades["reason"].value_counts().to_dict()
    lines.append(f"Utgångar: {reasons}")
    return "\n".join(lines)
