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


# --- gapstängning ---

from backtest.strategies import gap as gap_strat


def two_days(day2_rows, day1_close=100.0):
    """Dag 1: platt kring day1_close. Dag 2: angivna 15-minutersstaplar från 09:30."""
    d1 = make_bars([(day1_close, day1_close + 0.1, day1_close - 0.1, day1_close)] * 26,
                   day="2024-02-05", start="09:30")
    d2 = make_bars(day2_rows, day="2024-02-06", start="09:30")
    return pd.concat([d1, d2])[["open", "high", "low", "close", "date"]]


def test_gap_down_buys_and_targets_yesterdays_close():
    rows = [(99.5, 99.6, 99.3, 99.4)] + [(99.4, 99.6, 99.3, 99.5)] * 4 + [(99.5, 100.2, 99.5, 100.1)] * 21
    sig = gap_strat.signals(two_days(rows), trend_days=0)
    trades = engine.run(sig, max_trades_per_day=1)
    assert len(trades) == 1
    t = trades.iloc[0]
    assert t.side == 1 and t.entry == 99.4
    assert t.target == 100.0 and t.stop == pytest.approx(98.9)  # gap 0,5 under ingången 99,4
    assert t.reason == "mål" and t.exit == 100.0


def test_gap_too_small_or_already_filled_gives_no_trade():
    tiny = [(99.95, 100.0, 99.9, 99.95)] * 26            # 0,05 % gap
    filled = [(99.5, 100.1, 99.4, 100.05)] * 26          # stängt redan första stapeln
    for rows in (tiny, filled):
        sig = gap_strat.signals(two_days(rows), trend_days=0)
        assert not sig["long_sig"].any() and not sig["short_sig"].any()


def test_gap_trend_filter_blocks_buying_in_downtrend():
    days = []
    for i, px in enumerate([110, 108, 106, 104, 102, 100]):   # fallande dagar
        day = (pd.Timestamp("2024-02-05") + pd.offsets.BDay(i)).date()
        days.append(make_bars([(px, px + 0.1, px - 0.1, px)] * 26, day=str(day), start="09:30"))
    day = (pd.Timestamp("2024-02-05") + pd.offsets.BDay(6)).date()
    days.append(make_bars([(99.5, 99.6, 99.3, 99.4)] * 26, day=str(day), start="09:30"))
    bars = pd.concat(days)[["open", "high", "low", "close", "date"]]
    assert not gap_strat.signals(bars, trend_days=3)["long_sig"].any()
    assert gap_strat.signals(bars, trend_days=0)["long_sig"].any()


def test_rth_bars_drops_exchange_holidays():
    m = pd.concat([minutes("2025-01-17", "09:30", 390), minutes("2025-01-20", "09:30", 390)])  # 20 jan: MLK-dagen
    assert list(rth_bars(m)["date"].unique()) == [dt.date(2025, 1, 17)]
