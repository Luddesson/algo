from datetime import datetime, timezone

from bot import risk

LIMITS = risk.Limits()
# Tisdag 15 december 2026, 16:00 UTC = 11:00 New York (vintertid).
OPEN = datetime(2026, 12, 15, 16, 0, tzinfo=timezone.utc)


def fresh(equity=50000.0):
    return risk.roll_day(risk.State(), OPEN, equity)


def decide(state, equity=50000.0, now=OPEN, stop=40, target=80, has_position=False):
    return risk.decide_entry(state, LIMITS, now, equity, stop, target, has_position)


def test_size_keeps_risk_under_cap():
    assert risk.position_size(40, LIMITS) == 1  # 40 punkter * 10,5 kr = 420 kr
    assert risk.position_size(20, LIMITS) == 2  # 2 kontrakt = 420 kr


def test_size_none_when_minimum_exceeds_cap():
    assert risk.position_size(200, LIMITS) is None  # 2 100 kr med ett kontrakt


def test_size_uses_smaller_steps_when_broker_allows():
    limits = risk.Limits(min_size=0.2, size_step=0.1)
    assert risk.position_size(200, limits) == 0.2  # 420 kr


def test_allows_normal_entry():
    decision = decide(fresh())
    assert decision.allow and decision.size == 1


def test_rejects_too_wide_stop_with_reason():
    decision = decide(fresh(), stop=200, target=400)
    assert not decision.allow and "2100 kr" in decision.reason


def test_rejects_missing_stop_or_target():
    assert not decide(fresh(), stop=0).allow
    assert not decide(fresh(), target=0).allow


def test_rejects_when_position_open():
    assert not decide(fresh(), has_position=True).allow


def test_rejects_after_max_trades():
    state = fresh()
    state.trades_today = 2
    assert not decide(state).allow


def test_rejects_after_soft_daily_limit():
    assert not decide(fresh(), equity=50000 - 1500).allow
    assert decide(fresh(), equity=50000 - 1499).allow


def test_rejects_when_locked():
    state = fresh()
    state.locked, state.lock_reason = True, "nödstopp"
    decision = decide(state)
    assert not decision.allow and "nödstopp" in decision.reason


def test_rejects_outside_hours_and_weekend():
    before_open = datetime(2026, 12, 15, 14, 0, tzinfo=timezone.utc)  # 09:00 New York
    after_flat = datetime(2026, 12, 15, 20, 45, tzinfo=timezone.utc)  # 15:45 New York
    saturday = datetime(2026, 12, 19, 16, 0, tzinfo=timezone.utc)
    for moment in (before_open, after_flat, saturday):
        assert not decide(fresh(), now=moment).allow


def test_hours_follow_new_york_during_dst_mismatch():
    # 16 mars 2026: USA har sommartid, Sverige inte. 09:30 New York = 13:30 UTC.
    assert risk.entries_open(datetime(2026, 3, 16, 13, 30, tzinfo=timezone.utc))
    assert not risk.entries_open(datetime(2026, 3, 16, 13, 29, tzinfo=timezone.utc))


def test_hard_stop_at_daily_cap():
    state = fresh()
    assert risk.hard_stop_reason(state, 50000 - 2999, LIMITS) is None
    assert "dagstaket" in risk.hard_stop_reason(state, 50000 - 3000, LIMITS)


def test_hard_stop_at_drawdown_from_peak():
    state = fresh(equity=56000)  # toppen
    next_day = datetime(2026, 12, 16, 16, 0, tzinfo=timezone.utc)
    risk.roll_day(state, next_day, 51500)  # ny dag, liten dagsförlust men 4 500 under toppen
    assert risk.hard_stop_reason(state, 51500, LIMITS) is None
    assert "paus" in risk.hard_stop_reason(state, 51000, LIMITS)
    third_day = datetime(2026, 12, 17, 16, 0, tzinfo=timezone.utc)
    risk.roll_day(state, third_day, 47000)  # dagsförlusten börjar om, toppen ligger kvar
    assert "läggas ner" in risk.hard_stop_reason(state, 46000, LIMITS)


def test_roll_day_resets_counters_but_keeps_peak():
    state = fresh(equity=50000)
    state.trades_today = 2
    next_day = datetime(2026, 12, 16, 16, 0, tzinfo=timezone.utc)
    risk.roll_day(state, next_day, 49000)
    assert state.trades_today == 0
    assert state.day_start_equity == 49000
    assert state.peak_equity == 50000


def test_state_survives_restart(tmp_path):
    store = risk.StateStore(str(tmp_path / "state.json"))
    state = fresh()
    state.trades_today = 1
    store.save(state)
    assert store.load() == state


def test_acknowledged_pause_rests_until_new_peak_but_stop_still_applies():
    state = fresh(equity=56000)
    risk.roll_day(state, datetime(2026, 12, 16, 16, 0, tzinfo=timezone.utc), 51000)
    state.pause_ack_peak = state.peak_equity  # Ludde har granskat och låst upp
    assert risk.hard_stop_reason(state, 50500, LIMITS) is None
    risk.roll_day(state, datetime(2026, 12, 17, 16, 0, tzinfo=timezone.utc), 47000)
    assert "läggas ner" in risk.hard_stop_reason(state, 46000, LIMITS)
    risk.roll_day(state, datetime(2026, 12, 18, 16, 0, tzinfo=timezone.utc), 57000)  # ny topp
    risk.roll_day(state, datetime(2026, 12, 21, 16, 0, tzinfo=timezone.utc), 52500)
    assert "paus" in risk.hard_stop_reason(state, 52000, LIMITS)
