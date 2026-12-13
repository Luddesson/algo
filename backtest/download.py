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


RAW_DIR = DATA_DIR / "raw"
# Dukascopy svarar 429 på Pythons standard-User-Agent, så vi presenterar oss
# med ett eget namn. Servern tål bara låg takt: en fil i taget, paus mellan
# anropen, lång väntan vid 5xx/timeout, och en cache per dag så att ett
# avbrott kan återupptas utan att hämta om.
HEADERS = {"User-Agent": "algo-backtest/1.0"}
PAUSE = 1.0  # sekunder mellan anrop


def fetch(url: str, tries: int = 10) -> bytes:
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = resp.read()
            time.sleep(PAUSE)
            return data
        except urllib.error.HTTPError as err:
            if err.code == 404:
                return b""  # helg/helgdag: ingen fil
            if attempt == tries - 1:
                raise
        except (urllib.error.URLError, OSError):
            if attempt == tries - 1:
                raise
        time.sleep(min(10 * 2 ** attempt, 600))
    return b""


def fetch_day(day: dt.date) -> bytes:
    """Hämtar en dagsfil, med cache i data/raw/."""
    cached = RAW_DIR / f"{day.isoformat()}.bi5"
    if cached.exists():
        return cached.read_bytes()
    raw = fetch(day_url(day))
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    cached.write_bytes(raw)
    return raw


def download_year(year: int, start: dt.date, end: dt.date) -> Path:
    out = DATA_DIR / f"{INSTRUMENT}_{year}.csv.gz"
    first = max(start, dt.date(year, 1, 1))
    last = min(end, dt.date(year, 12, 31))
    frames = []
    day = first
    while day <= last:
        if day.weekday() < 5:  # bara vardagar har New York-session
            frames.append(parse_day(fetch_day(day), day))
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
