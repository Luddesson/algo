"""Hämtar 1-minutsstaplar (BID) för USA 100-CFD:n från Dukascopy.

Dukascopy lägger en fil per dag:
  https://datafeed.dukascopy.com/datafeed/USATECHIDXUSD/ÅÅÅÅ/MM/DD/BID_candles_min_1.bi5
OBS: månaden räknas från 00 (januari = 00). Filen är LZMA-packad och består av
poster på 24 byte, big-endian: sekunder från dygnets start (UTC), open, close,
low, high (heltal) och volym (float). Priset = heltal / PRICE_SCALE.

Allt sparas som en CSV per år i data/, så att nedladdningen bara görs en gång.

Kör:  python -m backtest.download --fran 2013-01-01 --till 2026-12-11
"""
import argparse
import datetime as dt
import lzma
import struct
import time
import urllib.error
import urllib.request
from pathlib import Path

import pandas as pd

INSTRUMENT = "USATECHIDXUSD"
BASE_URL = "https://datafeed.dukascopy.com/datafeed"
PRICE_SCALE = 1000.0
RECORD = struct.Struct(">5if")  # tid, open, close, low, high, volym
DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# Rimligt prisintervall för Nasdaq 100 sedan 2010. Faller priserna utanför
# är skalan eller formatet fel, och då stoppar vi hellre än räknar fel.
SANE_MIN, SANE_MAX = 1000.0, 60000.0


def day_url(day: dt.date) -> str:
    return f"{BASE_URL}/{INSTRUMENT}/{day.year:04d}/{day.month - 1:02d}/{day.day:02d}/BID_candles_min_1.bi5"


def parse_day(raw: bytes, day: dt.date) -> pd.DataFrame:
    """Packar upp en dagsfil till en tabell med UTC-tid som index."""
    cols = ["open", "high", "low", "close", "volume"]
    if not raw:
        return pd.DataFrame(columns=cols, index=pd.DatetimeIndex([], tz="UTC", name="time"))
    data = lzma.decompress(raw)
    if len(data) % RECORD.size:
        raise ValueError(f"{day}: filen är {len(data)} byte, inte en jämn mängd poster")
    start = pd.Timestamp(day, tz="UTC")
    rows = []
    for secs, o, c, lo, hi, vol in RECORD.iter_unpack(data):
        rows.append((start + pd.Timedelta(seconds=secs),
                     o / PRICE_SCALE, hi / PRICE_SCALE, lo / PRICE_SCALE, c / PRICE_SCALE, vol))
    df = pd.DataFrame(rows, columns=["time"] + cols).set_index("time")
    # Dukascopy fyller stängda timmar med platta staplar utan volym; släng dem.
    df = df[df["volume"] > 0]
    if len(df):
        lo_px, hi_px = df["low"].min(), df["high"].max()
        if not (SANE_MIN <= lo_px and hi_px <= SANE_MAX) or (df["high"] < df["low"]).any():
            raise ValueError(f"{day}: orimliga priser ({lo_px}–{hi_px}). Kontrollera PRICE_SCALE och formatet.")
    return df


def fetch(url: str, tries: int = 4) -> bytes:
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=30) as resp:
                return resp.read()
        except urllib.error.HTTPError as err:
            if err.code == 404:
                return b""  # helg/helgdag: ingen fil
            if attempt == tries - 1:
                raise
        except urllib.error.URLError:
            if attempt == tries - 1:
                raise
        time.sleep(2 ** attempt)
    return b""


def download_year(year: int, start: dt.date, end: dt.date) -> Path:
    out = DATA_DIR / f"{INSTRUMENT}_{year}.csv.gz"
    first = max(start, dt.date(year, 1, 1))
    last = min(end, dt.date(year, 12, 31))
    frames = []
    day = first
    while day <= last:
        if day.weekday() < 5:  # bara vardagar har New York-session
            frames.append(parse_day(fetch(day_url(day)), day))
        day += dt.timedelta(days=1)
    df = pd.concat(frames) if frames else pd.DataFrame()
    DATA_DIR.mkdir(exist_ok=True)
    df.to_csv(out)
    print(f"{year}: {len(df)} minutstaplar -> {out.name}")
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--fran", default="2013-01-01")
    p.add_argument("--till", default=str(dt.date.today() - dt.timedelta(days=2)))
    p.add_argument("--om", action="store_true", help="hämta om år som redan finns")
    a = p.parse_args()
    start, end = dt.date.fromisoformat(a.fran), dt.date.fromisoformat(a.till)
    for year in range(start.year, end.year + 1):
        out = DATA_DIR / f"{INSTRUMENT}_{year}.csv.gz"
        if out.exists() and not a.om and year != end.year:
            print(f"{year}: finns redan, hoppar över")
            continue
        download_year(year, start, end)


if __name__ == "__main__":
    main()
