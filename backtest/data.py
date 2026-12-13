"""Läser 1-minutsdatan och bygger 15-minutersstaplar för New York-sessionen (RTH).

RTH = 09:30–16:00 New York-tid. Dagar då New York-börsen är stängd (helgdagar,
sorgedagar) tas bort: CFD:n handlas ändå de dagarna, men terminen och
index gör det inte. Stapeln märks med sin starttid, som i
TradingView (stapeln 09:30 täcker 09:30–09:44).
"""
from pathlib import Path

import holidays
import pandas as pd

from .download import DATA_DIR, INSTRUMENT

NY = "America/New_York"


def load_minutes(data_dir: Path = DATA_DIR) -> pd.DataFrame:
    files = sorted(data_dir.glob(f"{INSTRUMENT}_*.csv.gz"))
    if not files:
        raise SystemExit(f"Ingen data i {data_dir}. Kör först: python -m backtest.download")
    df = pd.concat(pd.read_csv(f, index_col="time", parse_dates=["time"]) for f in files)
    df.index = pd.to_datetime(df.index, utc=True)
    return df.sort_index()[~df.index.duplicated()]


def rth_bars(minutes: pd.DataFrame, minutes_per_bar: int = 15) -> pd.DataFrame:
    """1-minutsstaplar (UTC) -> RTH-staplar i New York-tid."""
    m = minutes.tz_convert(NY)
    t = m.index.hour * 60 + m.index.minute
    m = m[(t >= 9 * 60 + 30) & (t < 16 * 60)]
    bars = m.resample(f"{minutes_per_bar}min", label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
    ).dropna(subset=["open"])
    bars["date"] = bars.index.date
    closed = holidays.NYSE(years=sorted({d.year for d in bars["date"]}))
    return bars[~bars["date"].isin(closed)]
