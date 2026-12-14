"""Tester för Testlabbet (backtest/lab/) och för kostnaden och årsregeln i report.py."""
import datetime as dt
import json
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from backtest import html_report, report
from backtest.data import NY, rth_bars
from backtest.download import parse_day
from backtest.lab import devdata, historik, kor, ledger, site, stats
from test_backtest import encode, make_bars, two_days

# --- kostnad i procent av priset, och regeln om hela år ---


def test_cost_is_a_share_of_the_entry_price():
    t = pd.DataFrame({"entry": [25000.0, 2500.0], "pts": [20.0, 20.0], "risk_pts": [10.0, 10.0]})
    assert list(report.r_series(t).round(4)) == [1.7, 1.97]          # 3 p respektive 0,3 p


def test_a_plain_number_still_means_fixed_points():
    t = pd.DataFrame({"entry": [25000.0], "pts": [20.0], "risk_pts": [10.0]})
    assert list(report.r_series(t, 3.0)) == [1.7]
    assert report.as_cost(3.0) == report.Cost(points=3.0)


def test_double_cost_and_labels():
    assert report.Cost().doubled().rate == 0.00024
    assert report.Cost(points=3.0).doubled().points == 6.0
    assert report.Cost().label() == "0,012 % av priset"
    assert report.Cost().doubled().label() == "0,024 % av priset"
    assert report.Cost(points=3.0).label() == "3 punkter"


def test_full_years_needs_ten_months():
    dates = [dt.date(2024, m, 15) for m in range(1, 13)] + [dt.date(2025, m, 15) for m in range(1, 12)] \
          + [dt.date(2026, m, 15) for m in range(1, 4)]
    assert report.full_years(dates) == [2024, 2025]


def year_row(results):
    return dict((label, (ok, val)) for label, ok, val in results)["minst 70 % av hela år plus"]


def test_gate_judges_the_years_it_is_given():
    t = pd.DataFrame({"date": [dt.date(2024, 3, 1)], "entry": [20000.0], "pts": [50.0], "risk_pts": [25.0]})
    assert year_row(report.gate(t, years=[2023, 2024])) == (False, "50 %")  # 2023 utan affärer är inte ett plusår
    assert year_row(report.gate(t)) == (True, "100 %")
    assert [label for label, _, _ in report.gate(t)] == [
        "minst 100 affärer", "PF minst 1,3 (0,012 % av priset)", "nedgång högst 15R",
        "PF minst 1,1 med dubbel kostnad", "minst 70 % av hela år plus"]


def test_gate_without_a_full_year_fails_the_year_rule():
    t = pd.DataFrame({"date": [dt.date(2025, 1, 3)], "entry": [20000.0], "pts": [50.0], "risk_pts": [25.0]})
    assert year_row(report.gate(t, years=[])) == (False, "inga hela år")
    empty = t.iloc[:0]
    assert year_row(report.gate(empty, years=[2024])) == (False, "0 %")
    assert [ok for _, ok, _ in report.gate(empty)] == [False, False, True, False, False]   # bara nedgången klaras


def test_text_report_names_the_cost_in_words():
    t = pd.DataFrame({"date": [dt.date(2024, 3, 1)], "entry": [20000.0], "pts": [50.0], "risk_pts": [25.0],
                      "reason": ["mål"]})
    text = report.text_report("gap", "utveckling", t)
    assert "Normal kostnad (0,012 % av priset)" in text and "Dubbel kostnad (0,024 % av priset)" in text
    assert "Normal kostnad (3 punkter)" in report.text_report("orb", "kontroll", t, 3.0)


def gap_day_bars():
    """Två dagar där dag 2 öppnar med gap ned och stänger gapet (en affär som når målet)."""
    rows = [(99.5, 99.6, 99.3, 99.4)] + [(99.4, 99.6, 99.3, 99.5)] * 4 + [(99.5, 100.2, 99.5, 100.1)] * 21
    bars = two_days(rows)
    bars["volume"] = 1.0
    return bars


def test_html_report_names_the_cost_in_words():
    from backtest import run
    bars = gap_day_bars()
    trades = run.run_strategy("gap", bars, "utveckling", trend_days=0)
    page = html_report.make_html("gap", "utveckling", trades, bars)
    assert "(0,012 % av priset per affär)" in page and "Med dubbel kostnad (0,024 % av priset)" in page
    assert "(3 punkter per affär)" in html_report.make_html("gap", "utveckling", trades, bars, 3.0)
    assert "{{" not in page


def test_cli_uses_the_percent_cost_when_no_flag_is_given(tmp_path, monkeypatch, capsys):
    from backtest import run
    bars = gap_day_bars()
    monkeypatch.setattr(run, "load_minutes", lambda: None)
    monkeypatch.setattr(run, "rth_bars", lambda minutes: bars)
    monkeypatch.setattr(run, "OUT_DIR", tmp_path)
    monkeypatch.setitem(run.STRATEGIES["gap"].PARAMS, "trend_days", 0)
    monkeypatch.setattr("sys.argv", ["run", "gap"])
    run.main()
    out = capsys.readouterr().out
    assert "Normal kostnad (0,012 % av priset): 1 affärer" in out
    assert "minst 70 % av hela år plus: inga hela år" in out             # två dagars data har inget helt år
    assert "0,012 % av priset" in (tmp_path / "gap_utveckling.html").read_text()


# --- utvecklingsfilen och spärren mot osedd data ---


def bi5(day, price):
    """En dagsfil med 30 minutstaplar från 09:30 New York-tid."""
    start = pd.Timestamp(f"{day} 09:30", tz=NY).tz_convert("UTC")
    first = start.hour * 3600 + start.minute * 60
    return encode([(first + 60 * i, (price, price, price - 1, price + 1), 1.0) for i in range(30)])


def locked_bars():
    bars = make_bars([(100, 101, 99, 100)] * 2, day="2025-12-01", start="09:30")[["open", "high", "low", "close", "date"]]
    bars["volume"] = 1.0
    return bars


def test_build_never_opens_files_after_the_cutoff(tmp_path):
    (tmp_path / "2025-11-28.bi5").write_bytes(bi5(dt.date(2025, 11, 28), 25000.0))
    (tmp_path / "2025-12-01.bi5").write_bytes(b"inte lzma")           # skulle krascha om den lästes
    meta = devdata.build(tmp_path, tmp_path / "dev.csv.gz")
    assert meta["last"] == "2025-11-28" and meta["days"] == 1


def test_build_stops_if_a_later_date_slips_through(tmp_path, monkeypatch):
    f = tmp_path / "x.bi5"
    f.write_bytes(bi5(dt.date(2025, 12, 1), 25000.0))
    monkeypatch.setattr(devdata, "day_files", lambda raw_dir, start=None: [(dt.date(2025, 12, 1), f)])
    with pytest.raises(devdata.LockedDataError):
        devdata.build(tmp_path, tmp_path / "dev.csv.gz")
    assert not (tmp_path / "dev.csv.gz").exists()


def test_load_refuses_a_file_with_later_dates(tmp_path):
    devdata.save(locked_bars(), tmp_path / "dev.csv.gz")
    with pytest.raises(devdata.LockedDataError):
        devdata.load(tmp_path / "dev.csv.gz")


def test_build_and_load_give_the_same_bars_as_rth_bars(tmp_path):
    day = dt.date(2025, 11, 26)
    (tmp_path / "2025-11-26.bi5").write_bytes(bi5(day, 25000.0))
    devdata.build(tmp_path, tmp_path / "dev.csv.gz")
    got = devdata.load(tmp_path / "dev.csv.gz")
    want = rth_bars(parse_day(bi5(day, 25000.0), day))
    assert list(got.index) == list(want.index) and str(got.index.tz) == NY
    assert got[["open", "high", "low", "close"]].values.tolist() == want[["open", "high", "low", "close"]].values.tolist()
    assert list(got["date"]) == [day] * len(got) and list(got.columns) == list(want.columns)


def test_build_lists_missing_weekdays_but_not_holidays(tmp_path):
    for d in ("2025-11-24", "2025-11-26", "2025-11-28"):              # 25:e saknas, 27:e är Thanksgiving
        (tmp_path / f"{d}.bi5").write_bytes(bi5(dt.date.fromisoformat(d), 25000.0))
    (tmp_path / "2025-11-27.bi5").write_bytes(bi5(dt.date(2025, 11, 27), 25000.0))   # CFD:n handlas ändå
    meta = devdata.build(tmp_path, tmp_path / "dev.csv.gz")
    assert meta["holes"] == ["2025-11-25"] and meta["days"] == 3


def test_an_empty_day_file_on_a_trading_day_is_a_hole(tmp_path):
    for d in ("2025-11-24", "2025-11-26"):
        (tmp_path / f"{d}.bi5").write_bytes(bi5(dt.date.fromisoformat(d), 25000.0))
    (tmp_path / "2025-11-25.bi5").write_bytes(b"")
    assert devdata.build(tmp_path, tmp_path / "dev.csv.gz")["holes"] == ["2025-11-25"]


def test_start_date_skips_older_files(tmp_path):
    for d in ("2024-02-05", "2025-11-26"):
        (tmp_path / f"{d}.bi5").write_bytes(bi5(dt.date.fromisoformat(d), 20000.0))
    assert devdata.build(tmp_path, tmp_path / "dev.csv.gz", start=dt.date(2025, 1, 1))["first"] == "2025-11-26"


def test_build_writes_the_same_facts_beside_the_file_and_is_repeatable(tmp_path):
    (tmp_path / "2025-11-26.bi5").write_bytes(bi5(dt.date(2025, 11, 26), 25000.0))
    (tmp_path / "anteckning.txt").write_text("ingen dagsfil")
    meta = devdata.build(tmp_path, tmp_path / "dev.csv.gz")
    assert json.loads((tmp_path / "dev.json").read_text()) == meta
    assert meta == dict(first="2025-11-26", last="2025-11-26", days=1, bars=2, holes=[],
                        sha256=devdata.checksum(tmp_path / "dev.csv.gz"))
    assert devdata.build(tmp_path, tmp_path / "igen.csv.gz")["sha256"] == meta["sha256"]


def test_build_without_any_day_files_says_so(tmp_path):
    with pytest.raises(ValueError, match="Inga dagsfiler"):
        devdata.build(tmp_path, tmp_path / "dev.csv.gz")


def test_kontroll_period_is_only_for_orb():
    from backtest import run
    with pytest.raises(SystemExit) as e:
        run.check_period("gap", "kontroll")
    assert "orb" in str(e.value)
    run.check_period("orb", "kontroll")
    with pytest.raises(SystemExit):
        run.run_strategy("gap", gap_day_bars(), "kontroll")


# --- loggboken ---

ENTRY = dict(id="gap-20261213-201530", tid="2026-12-13T20:15:30Z", typ="korning", kalla="python",
             ide="gap", version=0, omdome="underkänd", nyckeltal=dict(trades=13, pf=1.12))


def test_ledger_roundtrip_sorted_by_time(tmp_path):
    ledger.write_entry(tmp_path, dict(ENTRY, id="b", tid="2026-12-13T21:00:00Z"))
    ledger.write_entry(tmp_path, dict(ENTRY, id="a", tid="2026-12-13T20:00:00Z"))
    assert [e["id"] for e in ledger.read_entries(tmp_path)] == ["a", "b"]
    assert ledger.read_entries(tmp_path)[0] == dict(ENTRY, id="a", tid="2026-12-13T20:00:00Z")
    assert ledger.read_entries(tmp_path / "finns-inte") == []


def test_same_id_twice_gets_its_own_file_and_the_first_is_untouched(tmp_path):
    first = ledger.write_entry(tmp_path, dict(ENTRY))
    before = (tmp_path / f"{first}.json").read_bytes()
    second = ledger.write_entry(tmp_path, dict(ENTRY, omdome="godkänd"))
    assert second == first + "-2" and (tmp_path / f"{first}.json").read_bytes() == before
    assert len(ledger.read_entries(tmp_path)) == 2
    assert json.loads((tmp_path / f"{second}.json").read_text())["id"] == second
    assert ledger.write_entry(tmp_path, dict(ENTRY)) == first + "-3"


def test_entry_without_a_required_field_is_refused(tmp_path):
    e = dict(ENTRY)
    del e["omdome"]
    with pytest.raises(ValueError, match="omdome"):
        ledger.write_entry(tmp_path, e)
    with pytest.raises(ValueError, match="id"):
        ledger.write_entry(tmp_path, dict(ENTRY, id="../utanför"))
    assert ledger.read_entries(tmp_path) == []


def test_nan_and_infinity_become_null(tmp_path):
    i = ledger.write_entry(tmp_path, dict(ENTRY, nyckeltal=dict(pf=float("inf"), win=float("nan"), n=np.int64(3))))
    assert json.loads((tmp_path / f"{i}.json").read_text())["nyckeltal"] == {"pf": None, "win": None, "n": 3}


def test_clean_turns_numpy_and_dates_into_plain_json():
    got = ledger.clean({"d": dt.date(2025, 1, 2), "t": pd.Timestamp("2025-01-02 09:30", tz=NY),
                        "f": np.float64(1.5), "b": np.bool_(True), "l": (1, np.nan), 7: None})
    assert got == {"d": "2025-01-02", "t": "2025-01-02T09:30:00-05:00", "f": 1.5, "b": True, "l": [1, None], "7": None}
    assert json.dumps(got, allow_nan=False)
    assert ledger.clean([pd.NaT, None, "text"]) == [None, None, "text"]


def test_new_id_is_utc_and_safe_as_a_file_name():
    swedish = dt.datetime(2026, 12, 13, 21, 15, 30, tzinfo=dt.timezone(dt.timedelta(hours=1)))
    assert ledger.new_id("gap", swedish) == "gap-20261213-201530"
    assert re.fullmatch(r"[a-z0-9-]+", ledger.new_id("Gårdags brott/..", swedish))


def test_a_ledger_that_shrank_stops_the_build(tmp_path):
    ledger.write_entry(tmp_path, dict(ENTRY))
    ledger.check_not_shrunk(tmp_path, 1)
    ledger.check_not_shrunk(tmp_path, 0)
    with pytest.raises(ledger.LedgerShrunkError):
        ledger.check_not_shrunk(tmp_path, 2)


def test_a_broken_ledger_file_is_named_not_skipped(tmp_path):
    ledger.write_entry(tmp_path, dict(ENTRY))
    (tmp_path / "trasig.json").write_text("{halv")
    with pytest.raises(ValueError, match="trasig.json"):
        ledger.read_entries(tmp_path)


# --- mått för rapporten ---


def trades_df(rs, start="2025-01-02", entry=25000.0, risk=100.0):
    """Affärer med givna R före kostnad, en per handelsdag."""
    days = pd.bdate_range(start, periods=len(rs)).date
    return pd.DataFrame({"date": days, "side": [1, -1] * (len(rs) // 2) + [1] * (len(rs) % 2),
                         "entry": entry, "risk_pts": risk, "pts": [r * risk for r in rs],
                         "reason": ["mål" if r > 0 else "stopp" for r in rs]})


FREE = report.Cost(rate=0.0)


def test_equity_and_worst_drawdown():
    t = trades_df([1.0, -1.0, -1.0, 2.0, -0.5])
    assert [p["sum"] for p in stats.equity(t, FREE)] == [1.0, 0.0, -1.0, 1.0, 0.5]
    assert stats.equity(t, FREE)[2] == {"date": "2025-01-06", "r": -1.0, "sum": -1.0}
    assert stats.worst_drawdown(t, FREE) == {"from": "2025-01-02", "to": "2025-01-06", "depth": 2.0}
    assert stats.worst_drawdown(trades_df([-1.0, 1.0]), FREE) == {"from": None, "to": "2025-01-02", "depth": 1.0}
    assert stats.worst_drawdown(trades_df([1.0, 1.0]), FREE) is None
    assert stats.worst_drawdown(trades_df([]), FREE) is None and stats.equity(trades_df([]), FREE) == []


def test_worst_drawdown_starts_at_the_last_touch_of_the_peak():
    t = trades_df([1.0, -1.0, 1.0, -2.0])                                    # toppen 1,0 nås två gånger
    assert stats.worst_drawdown(t, FREE) == {"from": "2025-01-06", "to": "2025-01-07", "depth": 2.0}
    assert stats.worst_drawdown(t, FREE)["depth"] == report.stats(report.r_series(t, FREE))["max_dd"]


def test_pf_span_is_repeatable_and_brackets_the_measured_pf():
    rng = np.random.default_rng(1)
    t = trades_df(list(np.where(rng.random(300) < 0.56, 1.0, -1.0)))
    lo, hi = stats.pf_span(t, FREE)
    assert (lo, hi) == stats.pf_span(t, FREE)
    assert lo < report.stats(report.r_series(t, FREE))["pf"] < hi and 0.9 < lo < hi < 1.9


def test_pf_span_draws_whole_days_not_single_trades():
    one_a_day = trades_df([1.0, -1.0] * 100)
    paired = one_a_day.copy()
    paired["date"] = np.repeat(pd.bdate_range("2025-01-02", periods=100).date, 2)   # vinst och förlust samma dag
    assert stats.pf_span(paired, FREE) == (1.0, 1.0)                         # varje dag går jämnt ut
    lo, hi = stats.pf_span(one_a_day, FREE)
    assert lo < 0.9 and hi > 1.1


def test_pf_span_is_missing_when_it_cannot_be_computed():
    assert stats.pf_span(trades_df([1.0]), FREE) == (None, None)            # en handelsdag
    assert stats.pf_span(trades_df([1.0, 2.0, 1.5]), FREE) == (None, None)   # inga förluster
    assert stats.pf_span(trades_df([]), FREE) == (None, None)


def test_split_by_side_and_reason():
    t = trades_df([1.0, -1.0, 2.0, -1.0])
    side = {row["label"]: row for row in stats.split(t, FREE, "side")}
    assert side["Köp"]["net_r"] == 3.0 and side["Sälj"]["net_r"] == -2.0 and side["Köp"]["trades"] == 2
    assert [row["label"] for row in stats.split(t, FREE, "reason")] == ["mål", "stopp"]
    assert sorted(side["Köp"]) == ["label", "net_r", "pf", "trades", "win_rate"]
    assert stats.split(trades_df([]), FREE, "side") == []


def test_small_risk_flags_trades_with_stop_under_ten_costs():
    t = trades_df([1.0, 1.0])
    t["risk_pts"] = [20.0, 40.0]                                             # kostnad 3 p vid 25 000
    assert stats.small_risk(t) == [0]
    assert stats.small_risk(t, report.Cost(points=5.0)) == [0, 1]


def test_example_days_are_seeded_and_sorted():
    t = trades_df([1.0] * 10)
    assert stats.example_days(t) == stats.example_days(t) and len(stats.example_days(t)) == 3
    assert stats.example_days(t) == sorted(stats.example_days(t))
    assert stats.example_days(trades_df([1.0, 1.0])) == [0, 1]
    assert stats.example_days(trades_df([])) == []


# --- en körning till labbet, och de gamla testerna som historik ---


def gap_lab(tmp_path, note="", **params):
    dev = tmp_path / "dev.csv.gz"
    devdata.save(gap_day_bars(), dev)
    now = dt.datetime(2026, 12, 13, 20, 15, 30, tzinfo=dt.timezone.utc)
    return kor.run("gap", dev, tmp_path, params=params, note=note, now=now, commit="abc1234")


def three_year_bars(level=210.0):
    """Tre par av dagar, ett per år. 2023 och 2025 stängs gapet (vinst), 2024 går affären till stoppet.
    Priserna ligger kring 21 000, som index gör, så att sidan provas med tal av verklig längd."""
    flat = [(100.0, 100.1, 99.9, 100.0)] * 26
    win = [(99.5, 99.6, 99.3, 99.4)] + [(99.4, 99.6, 99.3, 99.5)] * 4 + [(99.5, 100.2, 99.5, 100.1)] * 21
    loss = [(99.5, 99.6, 99.3, 99.4)] + [(99.4, 99.5, 98.7, 98.8)] * 25
    days = [("2023-02-06", flat), ("2023-02-07", win), ("2024-02-05", flat), ("2024-02-06", loss),
            ("2025-02-04", flat), ("2025-02-05", win)]
    bars = pd.concat([make_bars([tuple(round(x * level, 2) for x in row) for row in rows], day=day, start="09:30")
                      for day, rows in days])
    bars = bars[["open", "high", "low", "close", "date"]]
    bars["volume"] = 1.0
    return bars


def run_file(tmp_path, entry):
    return json.loads((tmp_path / "resultat" / entry["id"] / "run.json").read_text())


def test_a_run_writes_result_files_and_one_ledger_entry(tmp_path):
    entry = gap_lab(tmp_path, trend_days=0)
    assert entry["id"] == "gap-20261213-201530" and entry["omdome"] == "underkänd"
    run = run_file(tmp_path, entry)
    assert run["nyckeltal"]["trades"] == 1 and run["affarer"][0]["reason"] == "mål"
    assert run["affarer"][0]["date"] == "2024-02-06" and run["kod"] == "abc1234"
    days = json.loads((tmp_path / "resultat" / entry["id"] / "dagar-2024.json").read_text())
    assert len(days["2024-02-06"]) == 26 and days["2024-02-06"][0] == ["09:30", 99.5, 99.6, 99.3, 99.4]
    assert list(days) == ["2024-02-06"]                                      # bara dagar som har en affär
    assert [e["id"] for e in ledger.read_entries(tmp_path / "loggbok")] == [entry["id"]]


def test_the_ledger_entry_says_what_was_run(tmp_path):
    entry = gap_lab(tmp_path, note="Röktest", trend_days=0)
    assert entry == ledger.read_entries(tmp_path / "loggbok")[0]
    assert (entry["typ"], entry["kalla"], entry["ide"], entry["version"]) == ("korning", "python", "gap", 0)
    assert entry["tid"] == "2026-12-13T20:15:30Z" and entry["namn"] == "Gapstängning" and entry["not"] == "Röktest"
    assert entry["installningar"] == dict(min_gap=0.15, max_gap=1.0, trend_days=0, target_r=1.0, max_trades=1)
    assert entry["period"] == {"from": "2024-02-05", "to": "2024-02-06"} and entry["kostnad"] == "0,012 % av priset"
    assert entry["kod"] == "abc1234" and entry["data_sha"] == devdata.checksum(tmp_path / "dev.csv.gz")
    assert entry["nyckeltal"] == dict(trades=1, net_r=1.2, pf=None, max_dd=0.0, win_rate=100, pf_span=[None, None])


def test_the_run_file_has_what_the_report_shows(tmp_path):
    run = run_file(tmp_path, gap_lab(tmp_path, trend_days=0))
    assert run["affarer"] == [dict(date="2024-02-06", d_out="2024-02-06", side=1, b_in="09:30", t_in="09:45",
                                   b_out="10:45", t_out="11:00",
                                   entry=99.4, exit=100.0, stop=98.9, target=100.0, risk=0.5, r=1.18, sum=1.18,
                                   reason="mål")]
    assert run["kostnad"] == {"text": "0,012 % av priset", "dubbel": "0,024 % av priset"}
    assert [g["krav"] for g in run["grind"]] == [
        "minst 100 affärer", "PF minst 1,3 (0,012 % av priset)", "nedgång högst 15R",
        "PF minst 1,1 med dubbel kostnad", "minst 70 % av hela år plus"]
    assert run["grind"][0] == {"krav": "minst 100 affärer", "ok": False, "varde": 1}
    assert run["grind"][4]["varde"] == "inga hela år"
    assert run["ar"] == [dict(ar=2024, trades=1, net_r=1.2, pf=None, hel=False)]
    assert [x["label"] for x in run["sida"]] == ["Köp"] and [x["label"] for x in run["utgang"]] == ["mål"]
    assert run["dubbel"]["trades"] == 1 and run["nedgang"] is None
    assert run["varningar"] == {"liten_risk": []} and run["exempel"] == [0]
    assert run["data"] == dict(first="2024-02-05", last="2024-02-06", days=2,
                               sha256=devdata.checksum(tmp_path / "dev.csv.gz"), holes=[])
    assert run["rattar"]["trend_days"].startswith("Trendfilter") and run["namn"] == "Gapstängning"
    assert run["period"] == {"from": "2024-02-05", "to": "2024-02-06"} and run["ide"] == "gap"


def test_a_run_without_trades_is_failed_and_still_valid_json(tmp_path):
    entry = gap_lab(tmp_path, trend_days=3)                                  # för kort historik för filtret
    text = (tmp_path / "resultat" / entry["id"] / "run.json").read_text()
    run = json.loads(text)
    assert run["affarer"] == [] and run["omdome"] == "underkänd" and "NaN" not in text
    assert run["nyckeltal"]["pf"] is None and run["nyckeltal"]["pf_span"] == [None, None]
    assert run["ar"] == [] and run["sida"] == [] and run["exempel"] == []
    assert sorted(f.name for f in (tmp_path / "resultat" / entry["id"]).iterdir()) == ["run.json"]


def test_a_run_refuses_a_dev_file_with_locked_dates(tmp_path):
    devdata.save(locked_bars(), tmp_path / "dev.csv.gz")
    with pytest.raises(devdata.LockedDataError):
        kor.run("gap", tmp_path / "dev.csv.gz", tmp_path)
    assert not (tmp_path / "loggbok").exists() and not (tmp_path / "resultat").exists()


def test_a_misspelled_setting_is_refused_before_anything_is_written(tmp_path):
    with pytest.raises(ValueError, match="trend_day"):
        gap_lab(tmp_path, trend_day=0)
    assert not (tmp_path / "loggbok").exists() and not (tmp_path / "resultat").exists()


def test_two_runs_in_the_same_second_get_their_own_id_and_folder(tmp_path):
    first, second = gap_lab(tmp_path, trend_days=0), gap_lab(tmp_path, trend_days=0)
    assert second["id"] == first["id"] + "-2"
    for e in (first, second):
        assert run_file(tmp_path, e)["id"] == e["id"]


def test_settings_from_the_command_line_get_the_type_of_the_default():
    assert kor.parse_knobs("gap", ["trend_days=0", "min_gap=0.2"]) == {"trend_days": 0, "min_gap": 0.2}
    with pytest.raises(SystemExit, match="min_gap"):
        kor.parse_knobs("gap", ["trenddagar=0"])                             # felet räknar upp de rattar som finns
    with pytest.raises(SystemExit):
        kor.parse_knobs("gap", ["trend_days=många"])


def test_history_is_seeded_once(tmp_path):
    assert historik.seed(tmp_path) == 7 and historik.seed(tmp_path) == 0
    rows = ledger.read_entries(tmp_path)
    assert {r["kalla"] for r in rows} == {"tradingview"} and {r["omdome"] for r in rows} == {"underkänd"}
    assert sorted({r["ide"] for r in rows}) == ["gardagsbrott", "orb", "rekyl", "trenddiagnos"]
    assert {r["typ"] for r in rows} == {"historik"} and {r["period"]["from"] for r in rows} == {"2025-06-02"}
    assert [r["ide"] for r in rows] == ["orb"] * 3 + ["rekyl", "gardagsbrott"] + ["trenddiagnos"] * 2
    assert rows[0]["nyckeltal"] == dict(trades=182, pf=1.11, net_r=5.5, max_dd=13.1, win_rate=None)
    assert all(r["namn"] and r["test"] for r in rows) and rows[3]["lardom"]


# --- sidan ---


def built(tmp_path, note=""):
    entry = gap_lab(tmp_path, note=note, trend_days=0)
    historik.seed(tmp_path / "loggbok")
    return entry, site.build(tmp_path), tmp_path / "sida"


def inline_json(html):
    return re.search(r'<script id="lab-data" type="application/json">(.*?)</script>', html, re.S).group(1)


def test_site_has_one_page_with_the_overview_inline_and_run_files_beside_it(tmp_path):
    entry, summary, out = built(tmp_path)
    html = (out / "index.html").read_text()
    assert html.startswith("<!DOCTYPE html>") and "<title>Testlabbet</title>" in html and 'name="claude:search"' in html
    data = json.loads(inline_json(html))
    assert [i["ide"] for i in data["ideer"]] == ["gap"] and data["ideer"][0]["korningar"][0]["id"] == entry["id"]
    assert sorted(u["ide"] for u in data["underkanda"]) == ["gardagsbrott", "orb", "rekyl", "trenddiagnos"]
    assert data["last"] == {"fran": "2025-12-01", "slutprov": 0} and data["antal"] == 8
    assert json.loads((out / "data" / f"{entry['id']}.json").read_text())["id"] == entry["id"]
    assert (out / "data" / f"{entry['id']}-dagar-2024.json").exists()
    assert "{{" not in html and "NaN" not in html and "/*CSS*/" not in html and "/*JS*/" not in html
    assert summary == {"antal": 8, "filer": 3}
    assert sorted(str(f.relative_to(out)) for f in out.rglob("*") if f.is_file()) == [
        f"data/{entry['id']}-dagar-2024.json", f"data/{entry['id']}.json", "index.html"]


def test_overview_counts_versions_and_settings_and_puts_the_newest_run_first():
    period = {"from": "2025-01-02", "to": "2025-02-14"}

    def row(i, tid, **kw):
        return {**ENTRY, "id": i, "tid": tid, "namn": "Gapstängning", "installningar": dict(min_gap=0.15),
                "period": period, "not": "", **kw}

    entries = [row("gap-1", "2026-12-13T20:00:00Z"), row("gap-3", "2026-12-14T07:00:00Z"),
               row("gap-2", "2026-12-14T08:00:00Z", installningar=dict(min_gap=0.2), omdome="godkänd")]
    meta = dict(first="2025-01-02", last="2025-02-14", days=30, bars=780, holes=[], sha256="x")
    ov = site.overview(entries, meta, now=dt.datetime(2026, 12, 14, 9, 0, tzinfo=dt.timezone.utc))
    idea = ov["ideer"][0]
    assert [k["id"] for k in idea["korningar"]] == ["gap-2", "gap-3", "gap-1"]
    assert (idea["ide"], idea["namn"], idea["versioner"], idea["installningar"], idea["senaste"]) == (
        "gap", "Gapstängning", 1, 2, "godkänd")
    assert idea["korningar"][0] == {"id": "gap-2", "tid": "2026-12-14T08:00:00Z", "period": period, "trades": 13,
                                    "pf": 1.12, "net_r": None, "omdome": "godkänd", "not": ""}
    assert ov["byggd"] == "2026-12-14T09:00:00Z" and ov["data"] == meta and ov["underkanda"] == [] and ov["antal"] == 3


def test_overview_groups_the_old_tests_by_idea_in_the_order_they_were_made():
    ov = site.overview(historik.ENTRIES)
    assert [u["ide"] for u in ov["underkanda"]] == ["orb", "rekyl", "gardagsbrott", "trenddiagnos"]
    orb = ov["underkanda"][0]
    assert (orb["namn"], orb["kalla"], orb["period"]) == ("ORB med EMA 200", "tradingview",
                                                          {"from": "2025-06-02", "to": "2026-06-30"})
    assert [t["test"] for t in orb["tester"]] == ["Grundregeln", "Öppningsintervall 15 minuter",
                                                  "Stopp i mitten av intervallet"]
    assert orb["tester"][0] == dict(test="Grundregeln", trades=182, pf=1.11, net_r=5.5, max_dd=13.1, win_rate=None)
    assert orb["lardom"].startswith("Stoppen blev") and ov["ideer"] == [] and ov["data"] is None


def test_text_from_the_ledger_cannot_break_out_of_the_page(tmp_path):
    entry, summary, out = built(tmp_path, note='</script><script>alert(1)</script><!--')
    html = (out / "index.html").read_text()
    assert html.count("<script>alert(1)") == 0 and "<" not in inline_json(html)
    assert json.loads(inline_json(html))["ideer"][0]["korningar"][0]["not"] == '</script><script>alert(1)</script><!--'


def test_site_build_stops_when_the_ledger_shrank(tmp_path):
    built(tmp_path)
    (tmp_path / "publicerat.json").write_text(json.dumps({"antal": 9}))
    with pytest.raises(ledger.LedgerShrunkError):
        site.build(tmp_path)


def test_mark_published_records_the_count(tmp_path):
    built(tmp_path)
    site.mark_published(tmp_path, "https://example.invalid/a")
    done = json.loads((tmp_path / "publicerat.json").read_text())
    assert done["antal"] == 8 and done["url"] == "https://example.invalid/a" and done["tid"].endswith("Z")
    site.build(tmp_path)                                                     # lika många rader: bygget går igenom


def test_site_build_names_a_run_whose_result_files_are_gone(tmp_path):
    entry, _, _ = built(tmp_path)
    shutil.rmtree(tmp_path / "resultat" / entry["id"])
    with pytest.raises(FileNotFoundError, match=entry["id"]):
        site.build(tmp_path)


def test_a_rebuild_drops_files_from_the_previous_build(tmp_path):
    _, _, out = built(tmp_path)
    (out / "data" / "gammal.json").write_text("{}")
    site.build(tmp_path)
    assert not (out / "data" / "gammal.json").exists()


@pytest.mark.skipif(shutil.which("node") is None, reason="kräver node")
def test_the_pages_work_in_a_phone_sized_browser(tmp_path):
    """Öppnar översikten och varje körning i 390 px bredd: inga fel i konsolen,
    ingen sidledsrullning, prisgrafen ritas, en körning utan affärer säger det,
    och en körning över flera år får staplar per år och ett hopfällt år i taget."""
    gap_lab(tmp_path, note="Med affär", trend_days=0)
    gap_lab(tmp_path, note="Utan affärer", trend_days=3)
    devdata.save(three_year_bars(), tmp_path / "tre-ar.csv.gz")
    later = dt.datetime(2026, 12, 14, 8, 0, tzinfo=dt.timezone.utc)
    three = kor.run("gap", tmp_path / "tre-ar.csv.gz", tmp_path, params=dict(trend_days=0), note="Tre år", now=later,
                    commit="abc1234")
    years = run_file(tmp_path, three)["ar"]
    assert [(y["ar"], y["net_r"] > 0) for y in years] == [(2023, True), (2024, False), (2025, True)]
    historik.seed(tmp_path / "loggbok")
    site.build(tmp_path)
    smoke = Path(__file__).with_name("lab_smoke.js")
    done = subprocess.run(["node", str(smoke), str(tmp_path / "sida")], capture_output=True, text=True, timeout=180)
    if done.returncode == 77:
        pytest.skip("playwright finns inte här")
    assert done.returncode == 0, done.stdout + done.stderr
    assert "3 körningar" in done.stdout and "utan affärer: 1" in done.stdout and "med flera år: 1" in done.stdout


# --- rättat efter granskningen av hela grenen ---

def test_the_unseen_period_is_refused_inside_run_strategy():
    from backtest import run
    with pytest.raises(SystemExit, match="låst"):
        run.run_strategy("gap", gap_day_bars(), "osedd", trend_days=0)       # spärren satt förut bara i kommandot
    run.run_strategy("gap", gap_day_bars(), "osedd", allow_unseen=True, trend_days=0)


def test_kontroll_refuses_changed_settings():
    from backtest import run
    with pytest.raises(SystemExit, match="inställningar"):
        run.run_strategy("orb", gap_day_bars(), "kontroll", target_r=3.0)    # annars vore det en ny regel på osedd data


def test_gate_is_decided_on_exact_numbers_not_rounded_ones():
    row = lambda rs, i: report.gate(trades_df(rs), FREE, years=[2025])[i]
    assert row([1.2951, -1.0], 1)[1] is False and row([1.2951, -1.0], 1)[2] == 1.3     # visas avrundat, bedöms exakt
    assert row([-15.04], 2)[1] is False
    assert row([0.0, 0.0, 0.0], 1)[1] is False                              # varken vinst eller förlust är ingen PF
    assert row([0.04], 4)[1] is True                                        # +0,04R är ett plusår


def test_only_the_knobs_of_an_idea_can_be_changed(tmp_path):
    with pytest.raises(ValueError, match="target_r"):
        gap_lab(tmp_path, target_r=3.0)                                      # gör ingenting i gapregeln, men räknas som ny inställning
    with pytest.raises(SystemExit, match="min_gap"):
        kor.parse_knobs("gap", ["max_trades=2"])


def test_a_run_lists_the_weekdays_its_data_lacks(tmp_path):
    dev = tmp_path / "dev.csv.gz"
    devdata.save(three_year_bars(), dev)
    entry = kor.run("gap", dev, tmp_path, params={"trend_days": 0}, commit="abc1234")
    holes = run_file(tmp_path, entry)["data"]["holes"]
    assert "2023-02-08" in holes and "2023-02-07" not in holes


def test_site_build_stops_when_a_published_entry_was_changed(tmp_path):
    built(tmp_path)
    site.mark_published(tmp_path, "https://example.invalid/a")
    f = next((tmp_path / "loggbok").glob("gap-*.json"))
    f.write_text(f.read_text().replace("underkänd", "godkänd"))
    with pytest.raises(ledger.LedgerShrunkError, match=f.stem):
        site.build(tmp_path)


def test_site_build_stops_when_a_published_entry_was_swapped_for_another(tmp_path):
    built(tmp_path)
    site.mark_published(tmp_path, "https://example.invalid/a")
    gone = next((tmp_path / "loggbok").glob("tv-*.json"))
    ledger.write_entry(tmp_path / "loggbok", dict(json.loads(gone.read_text()), id="tv-99-ny"))
    gone.rename(tmp_path / "borta.json")                                     # lika många rader som förut
    with pytest.raises(ledger.LedgerShrunkError, match=gone.stem):
        site.build(tmp_path)
