"""Tester för Testlabbet (backtest/lab/) och för kostnaden och årsregeln i report.py."""
import datetime as dt

import pandas as pd

from backtest import html_report, report
from test_backtest import two_days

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
    return dict((label, (ok, val)) for label, ok, val in results)["minst 70% av hela år plus"]


def test_gate_judges_the_years_it_is_given():
    t = pd.DataFrame({"date": [dt.date(2024, 3, 1)], "entry": [20000.0], "pts": [50.0], "risk_pts": [25.0]})
    assert year_row(report.gate(t, years=[2023, 2024])) == (False, "50%")   # 2023 utan affärer är inte ett plusår
    assert year_row(report.gate(t)) == (True, "100%")


def test_gate_without_a_full_year_fails_the_year_rule():
    t = pd.DataFrame({"date": [dt.date(2025, 1, 3)], "entry": [20000.0], "pts": [50.0], "risk_pts": [25.0]})
    assert year_row(report.gate(t, years=[])) == (False, "inga hela år")
    empty = t.iloc[:0]
    assert year_row(report.gate(empty, years=[2024])) == (False, "0%")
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
    assert "minst 70% av hela år plus: inga hela år" in out              # två dagars data har inget helt år
    assert "0,012 % av priset" in (tmp_path / "gap_utveckling.html").read_text()
