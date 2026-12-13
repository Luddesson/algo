from datetime import datetime, timezone

import pytest

from bot import risk
from bot.app import Bot, create_app
from bot.config import Config, ConfigError, from_env

SECRET = "ett-langt-hemligt-ord"
OPEN = datetime(2026, 12, 15, 16, 0, tzinfo=timezone.utc)  # 11:00 New York


class FakeIG:
    def __init__(self, equity=50000.0):
        self.equity_value = equity
        self.open = []
        self.orders = []
        self.status = "ACCEPTED"

    def equity(self):
        return self.equity_value

    def positions(self, epic=None):
        return list(self.open)

    def open_position(self, epic, direction, size, stop_distance, limit_distance, currency, expiry):
        self.orders.append((direction, size, stop_distance, limit_distance))
        if self.status == "ACCEPTED":
            self.open.append({"position": {"dealId": "D1", "direction": direction, "size": size}})
        return {"dealStatus": self.status, "reason": "SUCCESS" if self.status == "ACCEPTED" else "MARKET_CLOSED", "level": 26000}

    def close_all(self, epic=None):
        closed, self.open = self.open, []
        return closed


class Clock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now


@pytest.fixture
def setup(tmp_path):
    config = Config("demo", "http://x", "k", "u", "p", None, "EPIC", "USD", "-", SECRET, risk.Limits(),
                    state_path=str(tmp_path / "state.json"))
    ig = FakeIG()
    clock = Clock(OPEN)
    bot = Bot(config, ig, risk.StateStore(config.state_path), now=clock)
    return create_app(bot).test_client(), ig, bot, clock


def post(client, path="/webhook", **body):
    body.setdefault("secret", SECRET)
    return client.post(path, json=body)


def test_wrong_secret_is_refused_and_no_order_sent(setup):
    client, ig, _, _ = setup
    resp = post(client, secret="fel", action="buy", stop_points=40, target_points=80)
    assert resp.status_code == 403 and ig.orders == []


def test_buy_places_order_with_stop_and_target(setup):
    client, ig, bot, _ = setup
    resp = post(client, action="buy", stop_points=40, target_points=80)
    assert resp.get_json()["ok"] is True
    assert ig.orders == [("BUY", 1, 40.0, 80.0)]
    assert bot.store.load().trades_today == 1


def test_second_signal_refused_while_position_open(setup):
    client, ig, _, _ = setup
    post(client, action="buy", stop_points=40, target_points=80)
    resp = post(client, action="sell", stop_points=40, target_points=80)
    assert resp.get_json()["ok"] is False and len(ig.orders) == 1


def test_order_without_stop_refused(setup):
    client, ig, _, _ = setup
    resp = post(client, action="buy", target_points=80)
    assert resp.get_json()["ok"] is False and ig.orders == []


def test_rejected_deal_does_not_count_as_trade(setup):
    client, ig, bot, _ = setup
    ig.status = "REJECTED"
    resp = post(client, action="buy", stop_points=40, target_points=80)
    assert resp.get_json() == {"ok": False, "reason": "MARKET_CLOSED", "size": 1, "level": 26000}
    assert bot.store.load().trades_today == 0


def test_max_two_trades_per_day(setup):
    client, ig, _, _ = setup
    for _ in range(3):
        post(client, action="buy", stop_points=40, target_points=80)
        post(client, action="close")
    assert len(ig.orders) == 2


def test_emergency_stop_closes_and_locks_until_unlocked(setup):
    client, ig, _, _ = setup
    post(client, action="buy", stop_points=40, target_points=80)
    assert post(client, "/stop").get_json() == {"ok": True, "closed": 1}
    assert ig.open == []
    assert post(client, action="buy", stop_points=40, target_points=80).get_json()["ok"] is False
    post(client, "/unlock")
    post(client, action="close")
    assert post(client, action="buy", stop_points=40, target_points=80).get_json()["ok"] is True


def test_watchdog_flattens_and_locks_at_daily_cap(setup):
    client, ig, bot, _ = setup
    post(client, action="buy", stop_points=40, target_points=80)
    ig.equity_value = 50000 - 3000
    assert "dagstaket" in bot.watchdog_tick()
    assert ig.open == [] and bot.store.load().locked


def test_watchdog_closes_at_flat_time_without_locking(setup):
    client, ig, bot, clock = setup
    post(client, action="buy", stop_points=40, target_points=80)
    clock.now = datetime(2026, 12, 15, 20, 45, tzinfo=timezone.utc)  # 15:45 New York
    assert bot.watchdog_tick() == "stängningstid"
    assert ig.open == [] and not bot.store.load().locked


def test_ig_failure_is_reported_not_swallowed(setup):
    client, ig, _, _ = setup

    def boom():
        raise RuntimeError("IG svarar inte")

    ig.equity = boom
    resp = post(client, action="buy", stop_points=40, target_points=80)
    assert resp.status_code == 502 and "IG svarar inte" in resp.get_json()["reason"]


ENV = {"IG_API_KEY": "k", "IG_USERNAME": "u", "IG_PASSWORD": "p", "IG_EPIC": "E", "WEBHOOK_SECRET": SECRET}


def test_config_defaults_to_demo():
    assert from_env(dict(ENV)).base_url.startswith("https://demo-api.ig.com")


def test_live_requires_explicit_phrase():
    with pytest.raises(ConfigError):
        from_env({**ENV, "IG_ENVIRONMENT": "live"})
    assert from_env({**ENV, "IG_ENVIRONMENT": "live", "ALLOW_LIVE": "ja-riktiga-pengar"}).environment == "live"


def test_short_secret_refused():
    with pytest.raises(ConfigError):
        from_env({**ENV, "WEBHOOK_SECRET": "kort"})


def test_rejected_login_exits_with_code_that_the_schedule_does_not_retry(monkeypatch, tmp_path):
    import bot.app as app_module
    import bot.ig as ig_module

    monkeypatch.chdir(tmp_path)
    for key, value in {"IG_API_KEY": "k", "IG_USERNAME": "u", "IG_PASSWORD": "p", "IG_EPIC": "E", "WEBHOOK_SECRET": "x" * 20}.items():
        monkeypatch.setenv(key, value)

    def rejected(self):
        raise ig_module.IGError("nekad")

    monkeypatch.setattr(ig_module.IGClient, "login", rejected)
    with pytest.raises(SystemExit) as exit_info:
        app_module.main()
    assert exit_info.value.code == app_module.LOGIN_FAILED_EXIT == 78
