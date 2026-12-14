"""En körning till labbet: kör en strategi på utvecklingsfilen och sparar allt
rapporten behöver, plus en rad i loggboken.

Kör:  python -m backtest.lab.kor gap --ratt trend_days=0 --not "Röktest utan trendfilter"

Resultatet hamnar i LAB_DIR/resultat/<id>/ (run.json och dagens staplar för
varje dag som har en affär) och raden i LAB_DIR/loggbok/. Bygg sedan sidan med
python -m backtest.lab.site.
"""
import argparse
import datetime as dt
import subprocess
from pathlib import Path

import pandas as pd

from .. import report, run as runner
from ..strategies import STRATEGIES
from . import DEV_FILE, LAB_DIR, devdata, ledger, stats

NAMES = {"gap": "Gapstängning", "orb": "ORB med EMA 200", "svaghet": "Köp svaghet i upptrend"}
# De rattar som faktiskt styr regeln, med ord som går att läsa på sidan.
KNOBS = {
    "gap": {"min_gap": "Minsta gap, procent", "max_gap": "Största gap, procent",
            "trend_days": "Trendfilter, antal dagar (0 = av)"},
    "svaghet": {"down_days": "Nedgångsdagar i rad före köp", "trend_days": "Trendfilter, antal dagar (0 = av)",
                "atr_stop": "Stopp, gånger dagsvolatiliteten (ATR 10)", "max_days": "Högst antal dagar i affären",
                "overnight_pct": "Finansiering per natt, procent av priset"},
    "orb": {"range_min": "Öppningsintervall, minuter", "ema_len": "EMA-längd",
            "target_r": "Mål i R", "max_trades": "Högst antal affärer per dag"},
}
BAR = pd.Timedelta(minutes=15)
REPO = Path(__file__).resolve().parents[2]


def _end(ts) -> str:
    """Stapeln är märkt med sin start; affären sker senast när den slutar."""
    return (ts + BAR).strftime("%H:%M")


def _commit() -> str | None:
    """Kodens version, så att en körning går att göra om."""
    try:
        git = lambda *a: subprocess.run(["git", *a], cwd=REPO, capture_output=True, text=True, check=True).stdout.strip()
        sha = git("rev-parse", "--short", "HEAD")
        return sha + "+osparat" if git("status", "--porcelain", "--untracked-files=no") else sha
    except (OSError, subprocess.CalledProcessError):
        return None


def _free_id(base: str, ledger_dir: Path, results: Path) -> str:
    """Ett id som är ledigt både i loggboken och bland resultaten. Mappen skapas här,
    så två körningar samma sekund kan aldrig få samma."""
    n = 1
    while True:
        cand = base if n == 1 else f"{base}-{n}"
        if not (ledger_dir / f"{cand}.json").exists():
            try:
                (results / cand).mkdir(parents=True)
                return cand
            except FileExistsError:
                pass
        n += 1


def _trade_rows(trades: pd.DataFrame, cost) -> list:
    r = report.r_series(trades, cost)
    return [dict(date=str(t.date), side=int(t.side),
                 b_in=t.entry_time.strftime("%H:%M"), t_in=_end(t.entry_time),
                 b_out=t.exit_time.strftime("%H:%M"), t_out=_end(t.exit_time),
                 entry=round(t.entry, 2), exit=round(t.exit, 2), stop=round(t.stop, 2), target=round(t.target, 2),
                 risk=round(t.risk_pts, 2), r=round(rr, 2), sum=round(total, 2), reason=t.reason)
            for t, rr, total in zip(trades.itertuples(), r, r.cumsum())]


def _year_rows(trades: pd.DataFrame, cost, full: list) -> list:
    """År för år. Hela år utan affärer står med, eftersom grinden räknar dem."""
    yr = report.by_year(trades, cost)
    rows = []
    for y in sorted(set(yr.index) | set(full)):
        if y in yr.index:
            s = yr.loc[y]
            rows.append(dict(ar=int(y), trades=int(s["trades"]), net_r=s["net_r"], pf=s["pf"], hel=y in full))
        else:
            rows.append(dict(ar=int(y), trades=0, net_r=0.0, pf=None, hel=True))
    return rows


def _day_bars(bars: pd.DataFrame, trades: pd.DataFrame) -> dict:
    """{år: {dag: [[tid, open, high, low, close], ...]}} för dagar som har en affär."""
    years = {}
    wanted = bars[bars["date"].isin(set(trades["date"]))]
    for day, b in wanted.groupby("date"):
        years.setdefault(day.year, {})[str(day)] = [
            [ts.strftime("%H:%M"), round(o, 2), round(h, 2), round(lo, 2), round(c, 2)]
            for ts, o, h, lo, c in zip(b.index, b["open"], b["high"], b["low"], b["close"])]
    return years


def run(strategy: str, dev_file=DEV_FILE, lab_dir=LAB_DIR, params: dict | None = None, note: str = "",
        now: dt.datetime | None = None, commit: str | None = None) -> dict:
    """Kör strategin på utvecklingsfilen. Ger loggboksraden."""
    mod = STRATEGIES[strategy]
    params = dict(params or {})
    knobs = KNOBS.get(strategy, mod.PARAMS)  # bara rattar som ändrar affärerna: annars räknas en likadan körning som ny
    unknown = sorted(set(params) - set(knobs))
    if unknown:  # signals() sväljer okända namn, så en felstavning skulle annars köra med standardvärdet
        raise ValueError(f"Okänd inställning för {strategy}: {', '.join(unknown)}. Finns: {', '.join(knobs)}")
    bars = devdata.load(dev_file)  # stoppar om filen innehåller osedd data
    cost = report.COST
    trades = runner.run_strategy(strategy, bars, "utveckling", **params)
    years = report.full_years(bars["date"].unique())
    results = report.gate(trades, cost, years)
    passed = all(ok for _, ok, _ in results)
    key = dict(report.stats(report.r_series(trades, cost)), pf_span=stats.pf_span(trades, cost))
    now = now or dt.datetime.now(dt.timezone.utc)
    lab_dir = Path(lab_dir)
    period = {"from": str(bars["date"].min()), "to": str(bars["date"].max())}
    holes = devdata._holes(set(bars["date"]), bars["date"].min(), bars["date"].max())
    sha = devdata.checksum(dev_file)

    run_id = _free_id(ledger.new_id(strategy, now), lab_dir / "loggbok", lab_dir / "resultat")
    entry = dict(id=run_id, tid=now.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                 typ="korning", kalla="python", ide=strategy, version=0,
                 omdome="godkänd" if passed else "underkänd", nyckeltal=key,
                 namn=NAMES.get(strategy, strategy), installningar={**mod.PARAMS, **params}, period=period,
                 kostnad=cost.label(), kod=commit or _commit(), data_sha=sha)
    entry["not"] = note
    doc = dict(entry, rattar=KNOBS.get(strategy, {}),
               kostnad={"text": cost.label(), "dubbel": cost.doubled().label()},
               grind=[dict(krav=label, ok=ok, varde=val) for label, ok, val in results],
               dubbel=report.stats(report.r_series(trades, cost.doubled())),
               ar=_year_rows(trades, cost, years),
               sida=stats.split(trades, cost, "side"), utgang=stats.split(trades, cost, "reason"),
               nedgang=stats.worst_drawdown(trades, cost),
               varningar={"liten_risk": stats.small_risk(trades, cost)},
               exempel=stats.example_days(trades), affarer=_trade_rows(trades, cost),
               data=dict(first=period["from"], last=period["to"], days=int(bars["date"].nunique()), sha256=sha, holes=holes),
               kod=entry["kod"])
    out = lab_dir / "resultat" / run_id
    (out / "run.json").write_text(ledger.dumps(doc, indent=None), encoding="utf-8")
    for year, days in _day_bars(bars, trades).items():
        (out / f"dagar-{year}.json").write_text(ledger.dumps(days, indent=None), encoding="utf-8")
    used = ledger.write_entry(lab_dir / "loggbok", entry)  # raden sist: den är kvittot på att allt skrevs
    if used != run_id:
        raise RuntimeError(f"Loggboken gav id {used} men resultatet ligger i {run_id}.")
    return ledger.clean(entry)


def parse_knobs(strategy: str, items: list) -> dict:
    """["trend_days=0"] -> {"trend_days": 0}, med samma typ som standardvärdet."""
    defaults = STRATEGIES[strategy].PARAMS
    knobs = KNOBS.get(strategy, defaults)
    out = {}
    for item in items:
        name, _, value = item.partition("=")
        if name not in knobs:
            raise SystemExit(f"Okänd ratt {name!r} för {strategy}. Finns: {', '.join(knobs)}")
        try:
            out[name] = type(defaults[name])(value)
        except ValueError:
            raise SystemExit(f"{name} ska vara ett tal som {defaults[name]!r}, inte {value!r}")
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("strategi", choices=sorted(STRATEGIES))
    p.add_argument("--ratt", action="append", default=[], metavar="NAMN=VÄRDE",
                   help="ändra en inställning, till exempel trend_days=0 (kan upprepas)")
    p.add_argument("--not", dest="note", default="", help="en rad om vad körningen är till för")
    a = p.parse_args()
    entry = run(a.strategi, params=parse_knobs(a.strategi, a.ratt), note=a.note)
    k = entry["nyckeltal"]
    print(f"{entry['id']}: {k['trades']} affärer, PF {k['pf']}, {k['net_r']:+}R, {entry['omdome']}")
    print("Bygg sidan: python -m backtest.lab.site")


if __name__ == "__main__":
    main()
