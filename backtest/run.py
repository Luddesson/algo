"""Kör en strategi och skriver rapporten.

Perioder:
  utveckling  allt före 2025-12-01 (här får vi leta och justera)
  kontroll    2025-06-02 – 2026-06-30, samma som TradingView-testerna, för att
              se att verktyget räknar som TradingView. Bara för orb, eftersom
              perioden går in i den osedda datan.
  osedd       2025-12-01 och framåt. Låst: körs bara med --oppna-osedd, och
              bara en gång per strategi när den redan klarat utvecklingsdelen.

Exempel:
  python -m backtest.run orb --period kontroll --kostnad 3
  python -m backtest.run gap --period utveckling
"""
import argparse
from pathlib import Path

import pandas as pd

from . import engine, html_report, report
from .data import load_minutes, rth_bars
from .strategies import STRATEGIES

PERIODS = {
    "utveckling": (None, "2025-11-30"),
    "kontroll": ("2025-06-02", "2026-06-30"),
    "osedd": ("2025-12-01", None),
}
OUT_DIR = Path(__file__).resolve().parent.parent / "reports"


def check_period(strategy: str, period: str, allow_unseen: bool = False, overrides=None) -> None:
    """Perioden kontroll går in i den osedda datan. Den finns bara för att jämföra
    den redan fallna ORB-regeln med TradingView, och stoppas för allt annat, också
    för orb med ändrade inställningar. Perioden osedd kräver ett uttryckligt ja."""
    if period == "kontroll" and strategy != "orb":
        raise SystemExit("Perioden kontroll går in i den låsta datan från 2025-12-01. "
                         "Den får bara köras med orb, som kontroll mot TradingView.")
    if period == "kontroll" and overrides:
        raise SystemExit("Perioden kontroll körs bara med orb-regelns egna inställningar. "
                         "Ändrade inställningar vore en ny regel på låst data.")
    if period == "osedd" and not allow_unseen:
        raise SystemExit("Den osedda perioden är låst. Lägg till --oppna-osedd om du verkligen menar det.")


def run_strategy(name: str, bars: pd.DataFrame, period: str, allow_unseen: bool = False, **overrides) -> pd.DataFrame:
    check_period(name, period, allow_unseen, overrides)
    mod = STRATEGIES[name]
    params = {**mod.PARAMS, **overrides}
    if hasattr(mod, "run"):  # regler som ligger kvar över natten har en egen motor
        trades = mod.run(bars, **params)
    else:
        sig = mod.signals(bars, **params)  # indikatorer räknas på hela historiken
        trades = engine.run(sig, target_r=params["target_r"], max_trades_per_day=params["max_trades"])
    start, end = PERIODS[period]
    d = pd.to_datetime(trades["date"])
    if start:
        trades = trades[d >= start]
        d = pd.to_datetime(trades["date"])
    if end:
        trades = trades[d <= end]
    return trades.reset_index(drop=True)


def period_days(bars: pd.DataFrame, period: str) -> pd.Series:
    """Handelsdagarna i perioden. Grinden räknar ut hela år ur dem."""
    start, end = PERIODS[period]
    d = pd.to_datetime(bars["date"].drop_duplicates())
    if start:
        d = d[d >= start]
    if end:
        d = d[d <= end]
    return d


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("strategi", choices=sorted(STRATEGIES))
    p.add_argument("--period", choices=sorted(PERIODS), default="utveckling")
    p.add_argument("--kostnad", type=float, default=None,
                   help="fasta punkter per affär; utelämnad = 0,012 %% av priset")
    p.add_argument("--oppna-osedd", action="store_true", help="krävs för perioden osedd")
    a = p.parse_args()
    check_period(a.strategi, a.period, a.oppna_osedd)       # före inläsningen, så att ingen data öppnas i onödan
    bars = rth_bars(load_minutes())
    trades = run_strategy(a.strategi, bars, a.period, allow_unseen=a.oppna_osedd)
    cost = report.as_cost(a.kostnad)
    years = report.full_years(period_days(bars, a.period))
    text = report.text_report(a.strategi, a.period, trades, cost, years)
    print(text)
    OUT_DIR.mkdir(exist_ok=True)
    trades.to_csv(OUT_DIR / f"{a.strategi}_{a.period}_affarer.csv", index=False)
    (OUT_DIR / f"{a.strategi}_{a.period}.txt").write_text(text + "\n")
    page = html_report.make_html(a.strategi, a.period, trades, bars, cost, years=years)
    (OUT_DIR / f"{a.strategi}_{a.period}.html").write_text(page)
    print(f"Visuell rapport: reports/{a.strategi}_{a.period}.html")


if __name__ == "__main__":
    main()
