import pandas as pd
import pytest

from backtest.data import NY
from backtest.strategies import svaghet


def days(ohlc, start="2024-01-02"):
    """En dag = två 15-minutersstaplar (09:30 och 15:45) med givet dygns open/high/low/close."""
    out = []
    for k, (o, h, lo, c) in enumerate(ohlc):
        day = (pd.Timestamp(start) + pd.offsets.BDay(k)).date()
        idx = [pd.Timestamp(f"{day} 09:30", tz=NY), pd.Timestamp(f"{day} 15:45", tz=NY)]
        out.append(pd.DataFrame({"open": [o, (o + c) / 2], "high": [h, h], "low": [lo, lo],
                                 "close": [(o + c) / 2, c], "date": [day, day]}, index=idx))
    return pd.concat(out)


FLAT = [(100, 101, 99, 100)] * 12          # uppvärmning för ATR 10 (ATR 2)
DOWN = [(100, 100.5, 98.5, 99), (99, 99.5, 97.5, 98), (98, 98.5, 96.5, 97)]  # tre nedgångsdagar


def run(rows, **kw):
    return svaghet.run(days(rows), trend_days=0, overnight_pct=0.0, **kw)


def test_buys_after_three_down_days_and_sells_on_strong_day():
    t = run(FLAT + DOWN + [(97, 97.6, 96.8, 97.2), (97.2, 99, 97, 98.8)])
    assert len(t) == 1
    r = t.iloc[0]
    assert r.entry == 97 and r.reason == "stark dag" and r.exit == 98.8
    assert r.stop == pytest.approx(93)  # 97 - 2 x ATR 2


def test_stop_and_gap_through_stop_fills_on_open():
    t = run(FLAT + DOWN + [(90, 91, 89, 90)])
    assert t.iloc[0].reason == "stopp" and t.iloc[0].exit == 90


def test_time_exit_after_max_days():
    calm = [(97, 97.3, 96.9, 97.1)] * 6
    t = run(FLAT + DOWN + calm, max_days=5)
    assert t.iloc[0].reason == "tid" and str(t.iloc[0].exit_date) == str(days(FLAT + DOWN + calm)["date"].unique()[-2])


def test_trend_filter_blocks_buy_below_average():
    rows = [(110, 111, 109, 110)] * 12 + DOWN + [(97, 99, 97, 98.8)]
    assert svaghet.run(days(rows), trend_days=10, overnight_pct=0.0).empty
    assert len(svaghet.run(days(rows), trend_days=0, overnight_pct=0.0)) == 1


def test_overnight_financing_is_charged_per_calendar_night():
    rows = FLAT + DOWN + [(97, 97.6, 96.8, 97.2), (97.2, 99, 97, 98.8)]
    a = svaghet.run(days(rows), trend_days=0, overnight_pct=0.0).iloc[0]
    b = svaghet.run(days(rows), trend_days=0, overnight_pct=0.1).iloc[0]
    assert b.nights >= 2
    assert a.pts - b.pts == pytest.approx(97 * 0.001 * b.nights)
