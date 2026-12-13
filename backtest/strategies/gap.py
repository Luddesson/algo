"""Gapstängning v1: handla tillbaka mot gårdagens stängning när dagen öppnar med gap.

Inte trendföljande inom dagen, men bara åt det håll den stora trenden pekar:
  - Köp när dagen öppnar under gårdagens stängning (gap ned) och gårdagens
    stängning ligger över snittet av de senaste `trend_days` dagarnas stängningar.
  - Sälj när dagen öppnar över gårdagens stängning (gap upp) och gårdagens
    stängning ligger under snittet.
  trend_days=0 stänger av trendfiltret (bara för att jämföra).

Gapet måste vara mellan min_gap och max_gap procent. In när första
15-minutersstapeln stänger (09:45), om gapet inte redan är stängt.
Mål: gårdagens stängning. Stopp: lika långt bort från öppningen som gapet,
på andra sidan (gap 40 p ned -> stopp 40 p under öppningen).
En affär per dag, allt stängt 15:45 som vanligt.

"Gårdagens stängning" är sista RTH-stapelns stängning (16:00 New York).
"""
import pandas as pd

PARAMS = dict(min_gap=0.15, max_gap=1.0, trend_days=200, target_r=1.0, max_trades=1)


def signals(bars: pd.DataFrame, min_gap: float = 0.15, max_gap: float = 1.0,
            trend_days: int = 200, **_) -> pd.DataFrame:
    b = bars.copy()
    daily = b.groupby("date").agg(open=("open", "first"), close=("close", "last"))
    daily["prev_close"] = daily["close"].shift(1)
    if trend_days:
        daily["trend"] = daily["close"].rolling(trend_days).mean().shift(1)
        up = daily["prev_close"] > daily["trend"]
        down = daily["prev_close"] < daily["trend"]
    else:
        up = down = pd.Series(True, index=daily.index)
    gap = daily["open"] - daily["prev_close"]
    gap_pct = (gap.abs() / daily["prev_close"] * 100)
    size_ok = (gap_pct >= min_gap) & (gap_pct <= max_gap)
    daily["go_long"] = size_ok & (gap < 0) & up
    daily["go_short"] = size_ok & (gap > 0) & down
    daily["long_stop"] = daily["open"] + gap        # gap < 0: under öppningen
    daily["short_stop"] = daily["open"] + gap       # gap > 0: över öppningen

    first_bar = ~b["date"].duplicated()
    d = daily.reindex(b["date"]).set_index(b.index)
    b["long_sig"] = first_bar & d["go_long"].fillna(False).astype(bool) & (b["close"] < d["prev_close"])
    b["short_sig"] = first_bar & d["go_short"].fillna(False).astype(bool) & (b["close"] > d["prev_close"])
    b["long_stop"] = d["long_stop"]
    b["short_stop"] = d["short_stop"]
    b["long_target"] = d["prev_close"]
    b["short_target"] = d["prev_close"]
    return b
