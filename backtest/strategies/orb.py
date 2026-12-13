"""ORB Nasdaq v1, samma regel som Pine-skriptet orb_nasdaq_v1.pine.

Köp när en 15-minutersstapel stänger över öppningsintervallets högsta (första
30 minuterna), sälj när den stänger under dess lägsta, bara åt det håll EMA 200
pekar. Stopp på andra sidan intervallet, mål 2R, sista ingång när stapeln
stänger senast 14:00, högst 2 affärer per dag. Allt stängt 15:45.
"""
import pandas as pd

PARAMS = dict(range_min=30, ema_len=200, target_r=2.0, max_trades=2)


def signals(bars: pd.DataFrame, range_min: int = 30, ema_len: int = 200, bar_minutes: int = 15,
            **_) -> pd.DataFrame:
    b = bars.copy()
    mins = b.index.hour * 60 + b.index.minute
    in_range = (mins >= 9 * 60 + 30) & (mins < 9 * 60 + 30 + range_min)
    hi = b["high"].where(in_range).groupby(b["date"]).transform("max")
    lo = b["low"].where(in_range).groupby(b["date"]).transform("min")
    ema = b["close"].ewm(span=ema_len, adjust=False).mean()
    prev_close = b["close"].shift(1)
    can = (mins >= 9 * 60 + 30 + range_min) & (mins + bar_minutes <= 14 * 60) & hi.notna()
    b["long_sig"] = can & (b["close"] > hi) & (prev_close <= hi) & (b["close"] > ema)
    b["short_sig"] = can & (b["close"] < lo) & (prev_close >= lo) & (b["close"] < ema)
    b["long_stop"] = lo
    b["short_stop"] = hi
    return b
