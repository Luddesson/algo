"""Utvecklingsfilen: de 15-minutersstaplar labbet får räkna på.

Byggs av Dukascopys dagsfiler (ÅÅÅÅ-MM-DD.bi5). Allt från 2025-12-01 är osedd
data och sparas till ett enda slutprov per idé. Därför väljs dagsfilerna efter
namn, och en fil efter spärren öppnas aldrig. Både bygget och läsningen stoppar
om ett senare datum ändå skulle finnas med.

Kör:  python -m backtest.lab.devdata --fran 2013-01-01
"""
import argparse
import datetime as dt
import gzip
import hashlib
import json
import re
from pathlib import Path

import holidays
import pandas as pd

from ..data import NY, rth_bars
from ..download import parse_day
from . import DEV_FILE, RAW_DIR

CUTOFF = dt.date(2025, 11, 30)  # sista dagen labbet får se
COLUMNS = ["open", "high", "low", "close", "volume"]
DAY_FILE = re.compile(r"\d{4}-\d{2}-\d{2}\.bi5")


class LockedDataError(Exception):
    """Data efter spärren (osedd data) höll på att komma in i labbet."""


def day_files(raw_dir, start: dt.date | None = None) -> list:
    """(dag, fil) för dagsfilerna från start till och med spärren, äldst först."""
    found = []
    for f in Path(raw_dir).iterdir():
        if not DAY_FILE.fullmatch(f.name):
            continue
        day = dt.date.fromisoformat(f.stem)
        if day <= CUTOFF and (start is None or day >= start):
            found.append((day, f))
    return sorted(found)


def save(bars: pd.DataFrame, path) -> None:
    """Sparar staplarna som packad CSV med tiden i UTC. Samma staplar ger samma fil."""
    out = bars[COLUMNS].copy()
    out.index = out.index.tz_convert("UTC").rename("time")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f, gzip.GzipFile(filename="", mode="wb", fileobj=f, mtime=0) as gz:
        gz.write(out.to_csv().encode())


def load(path=DEV_FILE) -> pd.DataFrame:
    """Läser utvecklingsfilen i samma form som data.rth_bars ger."""
    path = Path(path)
    if not path.exists():
        raise SystemExit(f"Ingen utvecklingsfil i {path}. Kör först: python -m backtest.lab.devdata")
    bars = pd.read_csv(path, index_col="time", parse_dates=["time"])
    bars.index = pd.to_datetime(bars.index, utc=True).tz_convert(NY)
    bars["date"] = bars.index.date
    _check(bars, path)
    return bars


def _check(bars: pd.DataFrame, where) -> None:
    if len(bars) and bars["date"].max() > CUTOFF:
        raise LockedDataError(f"{where} innehåller {bars['date'].max()}, som är efter spärren {CUTOFF}.")


def checksum(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _holes(days: set, first: dt.date, last: dt.date) -> list:
    """Vardagar mellan first och last som inte är börshelgdagar men saknar staplar."""
    closed = holidays.NYSE(years=range(first.year, last.year + 1))
    span = (first + dt.timedelta(days=i) for i in range((last - first).days + 1))
    return [d.isoformat() for d in span if d.weekday() < 5 and d not in closed and d not in days]


def build(raw_dir=RAW_DIR, out=DEV_FILE, start: dt.date | None = None) -> dict:
    """Bygger utvecklingsfilen och ger fakta om den (sparas också bredvid som .json)."""
    frames = []
    for day, f in day_files(raw_dir, start):
        if day > CUTOFF:  # ska inte kunna hända; filen öppnas inte
            raise LockedDataError(f"{f.name} är efter spärren {CUTOFF}.")
        minutes = parse_day(f.read_bytes(), day)  # en dag i taget, så räcker minnet för alla år
        if len(minutes):
            frames.append(rth_bars(minutes))
    frames = [b for b in frames if len(b)]
    if not frames:
        raise ValueError(f"Inga dagsfiler med staplar i {raw_dir} (namn som 2025-01-02.bi5).")
    bars = pd.concat(frames).sort_index()
    bars = bars[~bars.index.duplicated()]
    _check(bars, "Bygget")
    out = Path(out)
    save(bars, out)
    days = set(bars["date"])
    first, last = min(days), max(days)
    meta = dict(first=first.isoformat(), last=last.isoformat(), days=len(days), bars=len(bars),
                holes=_holes(days, first, last), sha256=checksum(out))
    sidecar = out.with_name(out.name.removesuffix(".csv.gz") + ".json")
    sidecar.write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n")
    return meta


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--ra", default=str(RAW_DIR), help="mapp med dagsfiler (ÅÅÅÅ-MM-DD.bi5)")
    p.add_argument("--ut", default=str(DEV_FILE), help="utvecklingsfilen som skrivs")
    p.add_argument("--fran", default=None, help="första dag, ÅÅÅÅ-MM-DD (utelämnad = alla)")
    a = p.parse_args()
    meta = build(a.ra, a.ut, dt.date.fromisoformat(a.fran) if a.fran else None)
    print(f"{meta['days']} handelsdagar, {meta['bars']} staplar, {meta['first']} till {meta['last']} -> {a.ut}")
    if meta["holes"]:
        print(f"Vardagar utan data ({len(meta['holes'])}): {', '.join(meta['holes'])}")
        print("Efter ett hål ser gapregeln ett falskt gap. Hämta de dagarna innan resultaten används.")


if __name__ == "__main__":
    main()
