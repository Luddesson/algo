"""Enkel motor: en position åt gången, in på signalstapelns stängning,
stopp och mål från nästa stapel, tvångsstängning på eftermiddagen.

Strategin lämnar en tabell med kolumnerna:
  long_sig, short_sig  (bool)  signal på stapelns stängning
  long_stop, short_stop (float) stoppnivå om signalen tas
  long_target, short_target (float, valfria) fast målnivå; saknas de, eller
                        är de tomma, blir målet target_r gånger risken
Motorn räknar resten. Resultatet är en lista affärer i punkter; kostnad och
R räknas i report.py så att samma affärer kan testas med olika kostnad.

Försiktiga antaganden:
- Träffar en stapel både stopp och mål räknas det som stopp.
- Öppnar en stapel på fel sida stoppet fylls affären på öppningen (sämre pris).
- Allt stängs på stapeln som slutar 15:45 New York-tid, eller på dagens
  sista stapel om sessionen är kortare (halvdagar). Ingen position över natten.
"""
from dataclasses import dataclass, asdict

import pandas as pd

FLAT_MIN = 15 * 60 + 45  # 15:45 New York


@dataclass
class Trade:
    date: object
    side: int  # 1 köp, -1 sälj
    entry_time: pd.Timestamp
    entry: float
    stop: float
    target: float
    exit_time: pd.Timestamp
    exit: float
    reason: str

    @property
    def risk_pts(self) -> float:
        return abs(self.entry - self.stop)

    @property
    def pts(self) -> float:
        return (self.exit - self.entry) * self.side


def run(bars: pd.DataFrame, target_r: float = 2.0, max_trades_per_day: int = 2,
        bar_minutes: int = 15) -> pd.DataFrame:
    trades = []
    pos = None  # dict med side, entry, stop, target, entry_time
    count = 0
    cur_date = None
    idx = bars.index
    n = len(bars)
    for i in range(n):
        row = bars.iloc[i]
        ts = idx[i]
        date = row["date"]
        if date != cur_date:
            cur_date, count = date, 0
        close_min = ts.hour * 60 + ts.minute + bar_minutes
        last_of_day = i == n - 1 or bars["date"].iat[i + 1] != date

        if pos is not None:
            side, stop, target = pos["side"], pos["stop"], pos["target"]
            exit_px = reason = None
            if side == 1:
                if row["open"] <= stop:
                    exit_px, reason = row["open"], "stopp"
                elif row["low"] <= stop:
                    exit_px, reason = stop, "stopp"
                elif row["high"] >= target:
                    exit_px, reason = max(target, row["open"]), "mål"
            else:
                if row["open"] >= stop:
                    exit_px, reason = row["open"], "stopp"
                elif row["high"] >= stop:
                    exit_px, reason = stop, "stopp"
                elif row["low"] <= target:
                    exit_px, reason = min(target, row["open"]), "mål"
            if exit_px is None and (close_min >= FLAT_MIN or last_of_day):
                exit_px, reason = row["close"], "tid"
            if exit_px is not None:
                trades.append(Trade(date, side, pos["entry_time"], pos["entry"], stop, target,
                                    ts, exit_px, reason))
                pos = None
            continue  # ingen ny affär på samma stapel som en stängning

        if count >= max_trades_per_day or last_of_day or close_min >= FLAT_MIN:
            continue
        for side, sig, stop_col, tgt_col in ((1, "long_sig", "long_stop", "long_target"),
                                             (-1, "short_sig", "short_stop", "short_target")):
            if row[sig]:
                entry, stop = row["close"], row[stop_col]
                dist = (entry - stop) * side
                target = row[tgt_col] if tgt_col in row.index else float("nan")
                if pd.isna(target):
                    target = entry + side * target_r * dist
                if dist > 0 and (target - entry) * side > 0:
                    pos = dict(side=side, entry=entry, stop=stop, target=target, entry_time=ts)
                    count += 1
                break
    cols = list(Trade.__dataclass_fields__) + ["risk_pts", "pts"]
    rows = [dict(asdict(t), risk_pts=t.risk_pts, pts=t.pts) for t in trades]
    return pd.DataFrame(rows, columns=cols)
