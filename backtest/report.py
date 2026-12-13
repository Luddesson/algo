"""Nyckeltal i R och grinden.

R för en affär = (punkter − kostnad) / risk i punkter.

Kostnaden är en andel av ingångspriset: 0,012 % per affär tur och retur, vilket
är 3 punkter när index står i 25 000. Den räknas i procent eftersom index stod
i ungefär en åttondel 2013; fasta 3 punkter hade varit åtta gånger för dyrt då.
Fasta punkter (Cost(points=3)) finns kvar för kontrollen mot TradingView.

Grinden:
  1. minst 100 affärer
  2. PF minst 1,3 med normal kostnad
  3. största nedgång högst 15R
  4. PF minst 1,1 med dubbel kostnad
  5. minst 70 % plusår (normal kostnad). Ett kalenderår räknas om datan täcker
     minst tio av dess månader, se full_years. Ett sådant år utan affärer är
     inte ett plusår.
"""
from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True)
class Cost:
    """Kostnad per affär tur och retur: andel av ingångspriset, eller fasta punkter."""
    rate: float = 0.00012
    points: float | None = None

    def per_trade(self, trades: pd.DataFrame):
        """Kostnaden i punkter: ett tal (fasta punkter) eller en serie (andel av priset)."""
        if self.points is not None:
            return self.points
        return trades["entry"] * self.rate

    def doubled(self) -> "Cost":
        if self.points is not None:
            return Cost(points=self.points * 2)
        return Cost(rate=self.rate * 2)

    def label(self) -> str:
        if self.points is not None:
            return f"{self.points:g} punkter".replace(".", ",")
        return f"{self.rate * 100:g} % av priset".replace(".", ",")


COST = Cost()
GATE = dict(min_trades=100, min_pf=1.3, max_dd=15.0, min_pf_double_cost=1.1, min_good_years=0.7)


def as_cost(cost) -> Cost:
    """En Cost ger sig själv, None ger standardkostnaden, ett tal betyder fasta punkter."""
    if cost is None:
        return COST
    return cost if isinstance(cost, Cost) else Cost(points=float(cost))


def r_series(trades: pd.DataFrame, cost=COST) -> pd.Series:
    return (trades["pts"] - as_cost(cost).per_trade(trades)) / trades["risk_pts"]


def stats(r: pd.Series) -> dict:
    if r.empty:
        return dict(trades=0, net_r=0.0, pf=float("nan"), max_dd=0.0, win_rate=float("nan"))
    wins, losses = r[r > 0].sum(), -r[r < 0].sum()
    equity = r.cumsum()
    dd = (equity.cummax().clip(lower=0) - equity).max()
    return dict(trades=len(r), net_r=round(r.sum(), 1),
                pf=round(wins / losses, 2) if losses > 0 else float("inf"),
                max_dd=round(dd, 1), win_rate=round((r > 0).mean() * 100))


def exact(r: pd.Series) -> dict:
    """Samma mått som stats men utan avrundning: det grinden bedöms på.
    PF saknas (nan) när det varken finns vinster eller förluster."""
    if r.empty:
        return dict(pf=float("nan"), max_dd=0.0)
    wins, losses = r[r > 0].sum(), -r[r < 0].sum()
    equity = r.cumsum()
    pf = wins / losses if losses > 0 else float("inf") if wins > 0 else float("nan")
    return dict(pf=pf, max_dd=(equity.cummax().clip(lower=0) - equity).max())


def by_year(trades: pd.DataFrame, cost=COST) -> pd.DataFrame:
    r = r_series(trades, cost)
    years = pd.to_datetime(trades["date"]).dt.year
    return pd.DataFrame({y: stats(r[years == y]) for y in sorted(years.unique())}).T


def full_years(dates, min_months: int = 10) -> list:
    """Kalenderår som datan täcker minst min_months månader av."""
    months = pd.to_datetime(pd.Series(list(dates))).dt.to_period("M").drop_duplicates()
    per_year = months.dt.year.value_counts()
    return sorted(int(y) for y, n in per_year.items() if n >= min_months)


def gate(trades: pd.DataFrame, cost=COST, years=None) -> list:
    """Lista med (krav, uppfyllt, värde).

    years är de kalenderår som ska bedömas, i regel full_years(datans dagar).
    None betyder alla år som har affärer.
    """
    cost = as_cost(cost)
    s = stats(r_series(trades, cost))
    s2 = stats(r_series(trades, cost.doubled()))
    x, x2 = exact(r_series(trades, cost)), exact(r_series(trades, cost.doubled()))  # bedöms exakt, visas avrundat
    r = r_series(trades, cost)
    net = r.groupby(pd.to_datetime(trades["date"]).dt.year).sum() if len(r) else pd.Series(dtype=float)
    if years is None:
        years = list(net.index)
    good = sum(net.get(y, 0.0) > 0 for y in years) / len(years) if years else 0.0
    g = GATE
    sv = lambda x: f"{x:g}".replace(".", ",")  # svenskt decimalkomma i texterna
    return [
        (f"minst {g['min_trades']} affärer", s["trades"] >= g["min_trades"], s["trades"]),
        (f"PF minst {sv(g['min_pf'])} ({cost.label()})", bool(x["pf"] >= g["min_pf"]), s["pf"]),
        (f"nedgång högst {sv(g['max_dd'])}R", bool(x["max_dd"] <= g["max_dd"]), s["max_dd"]),
        (f"PF minst {sv(g['min_pf_double_cost'])} med dubbel kostnad",
         bool(x2["pf"] >= g["min_pf_double_cost"]), s2["pf"]),
        (f"minst {g['min_good_years'] * 100:.0f} % av hela år plus", bool(good >= g["min_good_years"]),
         f"{good * 100:.0f} %" if years else "inga hela år"),
    ]


def text_report(name: str, period: str, trades: pd.DataFrame, cost=COST, years=None) -> str:
    cost = as_cost(cost)
    lines = [f"Strategi: {name}   Period: {period}", ""]
    if trades.empty:
        return "\n".join(lines + ["Inga affärer."])
    for label, c in (("Normal kostnad", cost), ("Dubbel kostnad", cost.doubled())):
        s = stats(r_series(trades, c))
        lines.append(f"{label} ({c.label()}): {s['trades']} affärer, PF {s['pf']}, {s['net_r']:+}R, "
                     f"nedgång {s['max_dd']}R, vinst {s['win_rate']} %")
    lines += ["", "År för år (normal kostnad):", by_year(trades, cost).to_string(), "", "Grind:"]
    results = gate(trades, cost, years)
    for label, ok, val in results:
        lines.append(f"  [{'OK' if ok else 'NEJ'}] {label}: {val}")
    lines.append("")
    lines.append("GODKÄND" if all(ok for _, ok, _ in results) else "UNDERKÄND")
    reasons = trades["reason"].value_counts().to_dict()
    lines.append(f"Utgångar: {reasons}")
    return "\n".join(lines)
