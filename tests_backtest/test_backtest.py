import datetime as dt
import lzma
import struct

import numpy as np
import pandas as pd
import pytest

from backtest import engine, report
from backtest.data import NY, rth_bars
from backtest.download import PRICE_SCALE, day_url, parse_day
from backtest.strategies import orb


def encode(records):
    raw = b"".join(struct.pack(">5if", s, *(int(round(x * PRICE_SCALE)) for x in px), v)
                   for s, px, v in records)
    return lzma.compress(raw, format=lzma.FORMAT_ALONE)


def test_url_month_counts_from_zero():
    assert day_url(dt.date(2024, 1, 5)).endswith("/USATECHIDXUSD/2024/00/05/BID_candles_min_1.bi5")


def test_parse_day_reads_prices_and_drops_empty_bars():
    raw = encode([(0, (17000.5, 17001.0, 16999.0, 17002.0), 1.5),   # open, close, low, high
                  (60, (17001.0, 17001.0, 17001.0, 17001.0), 0.0)])
    df = parse_day(raw, dt.date(2024, 2, 5))
    assert len(df) == 1
    r = df.iloc[0]
    assert (r.open, r.high, r.low, r.close) == (17000.5, 17002.0, 16999.0, 17001.0)
    assert df.index[0] == pd.Timestamp("2024-02-05", tz="UTC")


def test_parse_day_stops_on_wrong_scale():
    raw = encode([(0, (17.0, 17.0, 16.0, 18.0), 1.0)])
    with pytest.raises(ValueError):
        parse_day(raw, dt.date(2024, 2, 5))


def minutes(day, start_ny, n, price=100.0):
    idx = pd.date_range(pd.Timestamp(f"{day} {start_ny}", tz=NY), periods=n, freq="1min").tz_convert("UTC")
    return pd.DataFrame({"open": price, "high": price + 1, "low": price - 1, "close": price, "volume": 1.0}, index=idx)


def test_rth_bars_keeps_only_new_york_session_across_dst():
    m = pd.concat([minutes("2024-03-08", "09:00", 8 * 60), minutes("2024-03-11", "09:00", 8 * 60)])
    bars = rth_bars(m)
    for d in bars["date"].unique():
        day = bars[bars["date"] == d]
        assert day.index[0].strftime("%H:%M") == "09:30"
        assert day.index[-1].strftime("%H:%M") == "15:45"
        assert len(day) == 26


def make_bars(rows, day="2024-02-05", start="10:00"):
    idx = pd.date_range(pd.Timestamp(f"{day} {start}", tz=NY), periods=len(rows), freq="15min")
    df = pd.DataFrame(rows, columns=["open", "high", "low", "close"], index=idx)
    df["date"] = df.index.date
    for c in ("long_sig", "short_sig"):
        df[c] = False
    df["long_stop"] = 90.0
    df["short_stop"] = 110.0
    return df


def test_long_hits_target():
    b = make_bars([(100, 101, 99, 100), (100, 121, 99, 120), (120, 121, 119, 120)])
    b.iloc[0, b.columns.get_loc("long_sig")] = True
    t = engine.run(b)
    assert len(t) == 1 and t.reason[0] == "mål" and t.exit[0] == 120 and t.pts[0] == 20


def test_stop_wins_when_both_hit_same_bar():
    b = make_bars([(100, 101, 99, 100), (100, 125, 85, 100)])
    b.iloc[0, b.columns.get_loc("long_sig")] = True
    t = engine.run(b)
    assert t.reason[0] == "stopp" and t.exit[0] == 90


def test_gap_through_stop_fills_at_open():
    b = make_bars([(100, 101, 99, 100), (80, 82, 79, 81)])
    b.iloc[0, b.columns.get_loc("long_sig")] = True
    assert engine.run(b).exit[0] == 80


def test_short_closed_on_time_at_1545():
    rows = [(100, 101, 99, 100)] * 30
    b = make_bars(rows, start="09:30")
    b.iloc[4, b.columns.get_loc("short_sig")] = True
    t = engine.run(b)
    assert t.reason[0] == "tid"
    assert t.exit_time[0].strftime("%H:%M") == "15:30"  # stapeln 15:30 slutar 15:45


def test_half_day_closes_on_last_bar_no_overnight():
    b = pd.concat([make_bars([(100, 101, 99, 100)] * 4, day="2024-11-29", start="12:00"),
                   make_bars([(100, 101, 99, 100)] * 4, day="2024-12-02", start="10:00")])
    b.iloc[0, b.columns.get_loc("long_sig")] = True
    t = engine.run(b)
    assert len(t) == 1 and t.exit_time[0].date() == dt.date(2024, 11, 29)


def test_max_two_trades_per_day():
    b = make_bars([(100, 101, 99, 100), (100, 101, 85, 90)] * 4)
    b["long_sig"] = [True, False] * 4
    assert len(engine.run(b, max_trades_per_day=2)) == 2


def test_orb_signal_only_with_trend_and_after_range():
    # 400 stigande staplar ger EMA under priset; sista dagen bryter upp efter intervallet.
    days = pd.bdate_range("2024-01-02", periods=16)
    frames = []
    px = 100.0
    for d in days:
        idx = pd.date_range(pd.Timestamp(f"{d.date()} 09:30", tz=NY), periods=26, freq="15min")
        closes = px + np.arange(26) * 0.1
        frames.append(pd.DataFrame({"open": closes, "high": closes + 0.05, "low": closes - 0.05,
                                    "close": closes, "volume": 1.0}, index=idx))
        px += 3
    bars = pd.concat(frames)
    bars["date"] = bars.index.date
    s = orb.signals(bars)
    sig_times = s.index[s["long_sig"]]
    assert len(sig_times) > 0 and not s["short_sig"].any()
    assert all(t.hour * 60 + t.minute >= 10 * 60 for t in sig_times)


def test_stats_and_drawdown_in_r():
    r = pd.Series([1.0, -1.0, -1.0, 2.0])
    s = report.stats(r)
    assert s["net_r"] == 1.0 and s["pf"] == 1.5 and s["max_dd"] == 2.0 and s["trades"] == 4


def test_cost_lowers_r():
    t = pd.DataFrame({"pts": [20.0, -10.0], "risk_pts": [10.0, 10.0]})
    assert list(report.r_series(t, 3.0)) == [1.7, -1.3]


def test_osedd_period_is_locked(monkeypatch, capsys):
    from backtest import run
    monkeypatch.setattr("sys.argv", ["run", "orb", "--period", "osedd"])
    with pytest.raises(SystemExit) as e:
        run.main()
    assert "låst" in str(e.value)


def test_fetch_presents_own_user_agent():
    # Dukascopy svarar 429 på Pythons standard-User-Agent.
    from backtest.download import HEADERS
    assert "Python-urllib" not in HEADERS["User-Agent"]
