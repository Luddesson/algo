"""Köp svaghet i upptrend v1: köp efter några nedgångsdagar när den stora trenden är upp.

Inte daytrading: positionen ligger kvar över natten, högst max_days handelsdagar.
Räknas på dagsstaplar byggda av New York-sessionen (09:30–16:00).

Regel (låst innan första körningen):
  - Köp på dagens stängning (16:00) när index har stängt lägre `down_days` dagar
    i rad och stängningen ligger över snittet av de senaste `trend_days` stängningarna.
  - Stopp: `atr_stop` gånger dagsvolatiliteten (ATR 10 dagar) under köpet.
    Öppnar en dag under stoppet säljs det på öppningen.
  - Sälj på stängningen första dagen som stänger över föregående dags högsta
    ("stark dag"), annars på stängningen efter `max_days` dagar.
  - En position åt gången. Bara köp: regeln går med trenden.
  - Finansiering över natten (CFD): `overnight_pct` procent av priset per
    kalendernatt, dras från affären. Helger räknas, som hos mäklaren.

Motorn i engine.py stänger allt 15:45, så den här regeln har en egen run().
"""
import pandas as pd

from ..engine import Trade

PARAMS = dict(down_days=3, trend_days=200, atr_stop=2.0, max_days=5, overnight_pct=0.02,
              target_r=1.0, max_trades=1)  # target_r och max_trades används inte


def daily(bars: pd.DataFrame) -> pd.DataFrame:
    g = bars.groupby("date")
    d = pd.DataFrame({"open": g["open"].first(), "high": g["high"].max(), "low": g["low"].min(),
                      "close": g["close"].last(), "t_open": g.apply(lambda x: x.index[0]),
                      "t_close": g.apply(lambda x: x.index[-1])})
    prev = d["close"].shift(1)
    tr = pd.concat([d["high"] - d["low"], (d["high"] - prev).abs(), (d["low"] - prev).abs()], axis=1).max(axis=1)
    d["atr"] = tr.rolling(10).mean()
    return d


def run(bars: pd.DataFrame, down_days: int = 3, trend_days: int = 200, atr_stop: float = 2.0,
        max_days: int = 5, overnight_pct: float = 0.02, **_) -> pd.DataFrame:
    d = daily(bars)
    c = d["close"]
    falling = pd.Series(True, index=d.index)
    for k in range(down_days):
        falling &= c.shift(k) < c.shift(k + 1)
    trend_ok = c > c.rolling(trend_days).mean() if trend_days else pd.Series(True, index=d.index)
    signal = (falling & trend_ok & d["atr"].notna()).to_numpy()

    rows = []
    dates = list(d.index)
    i = 0
    while i < len(dates):
        if not signal[i] or i == len(dates) - 1:
            i += 1
            continue
        e = d.iloc[i]
        entry = e["close"]
        stop = entry - atr_stop * e["atr"]
        exit_px = reason = None
        j = i
        while exit_px is None and j < len(dates) - 1:
            j += 1
            x, before = d.iloc[j], d.iloc[j - 1]
            if x["open"] <= stop:
                exit_px, reason, t_exit = x["open"], "stopp", x["t_open"]
            elif x["low"] <= stop:
                exit_px, reason, t_exit = stop, "stopp", x["t_close"]
            elif x["close"] > before["high"]:
                exit_px, reason, t_exit = x["close"], "stark dag", x["t_close"]
            elif j - i >= max_days:
                exit_px, reason, t_exit = x["close"], "tid", x["t_close"]
        if exit_px is None:  # datan tog slut med öppen position: räknas inte
            break
        nights = (dates[j] - dates[i]).days
        fin = entry * overnight_pct / 100 * nights
        t = Trade(dates[i], 1, e["t_close"], entry, stop, float("nan"), t_exit, exit_px, reason)
        rows.append(dict(t.__dict__, risk_pts=t.risk_pts, pts=t.pts - fin, exit_date=dates[j],
                         nights=nights, financing=fin))
        i = j + 1  # ny affär tidigast dagen efter försäljningen
    cols = list(Trade.__dataclass_fields__) + ["risk_pts", "pts", "exit_date", "nights", "financing"]
    return pd.DataFrame(rows, columns=cols)  # target är tomt: regeln har inget mål i pris
