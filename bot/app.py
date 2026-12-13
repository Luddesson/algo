"""Webhook-mottagaren: tar emot larm från TradingView, kontrollerar riskreglerna
och lägger ordern hos IG. Programmet räknar aldrig ut en signal själv.

Larmets innehåll (JSON):
    {"secret": "...", "action": "buy" | "sell" | "close", "stop_points": 40, "target_points": 80}
"""
from __future__ import annotations

import hmac
import json
import logging
import threading
import time as time_module
from dataclasses import asdict
from datetime import datetime, timezone

from flask import Flask, jsonify, request

from . import risk
from .config import Config

log = logging.getLogger("bot")


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Bot:
    """Håller ihop läge, riskregler och IG-koppling. Ett lås gör att ett larm hanteras i taget."""

    def __init__(self, config: Config, ig, store: risk.StateStore, now=utc_now):
        self.config = config
        self.ig = ig
        self.store = store
        self.now = now
        self.lock = threading.Lock()

    def _event(self, kind: str, **fields) -> None:
        log.info(json.dumps({"tid": self.now().isoformat(), "händelse": kind, **fields}, ensure_ascii=False))

    def _refresh(self) -> tuple[risk.State, float]:
        state = self.store.load()
        equity = self.ig.equity()
        risk.roll_day(state, self.now(), equity)
        self.store.save(state)
        return state, equity

    def _lock_and_flatten(self, state: risk.State, reason: str) -> list[dict]:
        state.locked = True
        state.lock_reason = reason
        self.store.save(state)  # lås först, så att inget nytt larm slinker igenom om stängningen krånglar
        closed = self.ig.close_all(self.config.epic)
        self._event("låst", skäl=reason, stängda=len(closed))
        return closed

    def enter(self, direction: str, stop_points: float, target_points: float) -> dict:
        with self.lock:
            state, equity = self._refresh()
            hard = None if state.locked else risk.hard_stop_reason(state, equity, self.config.limits)
            if hard:
                self._lock_and_flatten(state, hard)
                return {"ok": False, "reason": hard}
            has_position = bool(self.ig.positions(self.config.epic))
            decision = risk.decide_entry(
                state, self.config.limits, self.now(), equity, stop_points, target_points, has_position
            )
            if not decision.allow:
                self._event("avvisad", riktning=direction, skäl=decision.reason)
                return {"ok": False, "reason": decision.reason}
            confirm = self.ig.open_position(
                self.config.epic,
                direction,
                decision.size,
                stop_points,
                target_points,
                self.config.currency,
                self.config.expiry,
            )
            accepted = confirm.get("dealStatus") == "ACCEPTED"
            if accepted:
                state.trades_today += 1
                self.store.save(state)
            self._event(
                "order",
                riktning=direction,
                storlek=decision.size,
                stopp=stop_points,
                mål=target_points,
                status=confirm.get("dealStatus"),
                skäl=confirm.get("reason"),
                nivå=confirm.get("level"),
            )
            return {"ok": accepted, "reason": confirm.get("reason"), "size": decision.size, "level": confirm.get("level")}

    def close(self) -> dict:
        with self.lock:
            closed = self.ig.close_all(self.config.epic)
            self._event("stängd på signal", antal=len(closed))
            return {"ok": True, "closed": len(closed)}

    def emergency_stop(self) -> dict:
        with self.lock:
            state = self.store.load()
            closed = self._lock_and_flatten(state, "nödstopp")
            return {"ok": True, "closed": len(closed)}

    def unlock(self) -> dict:
        with self.lock:
            state = self.store.load()
            state.locked = False
            state.lock_reason = ""
            # Pausen är kvitterad för den här toppen. Stoppgränsen vid större nedgång gäller fortfarande.
            state.pause_ack_peak = state.peak_equity
            self.store.save(state)
            self._event("upplåst")
            return {"ok": True}

    def status(self) -> dict:
        with self.lock:
            state, equity = self._refresh()
            return {
                "miljö": self.config.environment,
                "kontovärde": equity,
                "dagsförlust": risk.day_loss(state, equity),
                "nedgång": risk.drawdown(state, equity),
                "öppna_positioner": len(self.ig.positions(self.config.epic)),
                **asdict(state),
            }

    def watchdog_tick(self) -> str | None:
        """Körs var 30:e sekund. Stänger allt vid dagstak, nedgångsgräns och stängningstid."""
        with self.lock:
            now = self.now()
            if risk.is_weekend(now):
                return None
            state, equity = self._refresh()
            if not state.locked:
                reason = risk.hard_stop_reason(state, equity, self.config.limits)
                if reason:
                    self._lock_and_flatten(state, reason)
                    return reason
            if risk.past_flat_time(now) and self.ig.positions(self.config.epic):
                closed = self.ig.close_all(self.config.epic)
                self._event("stängd på tid", antal=len(closed))
                return "stängningstid"
            return None


def create_app(bot: Bot) -> Flask:
    app = Flask(__name__)
    secret = bot.config.webhook_secret

    def authorized(payload: dict) -> bool:
        given = str(payload.get("secret", ""))
        return hmac.compare_digest(given.encode(), secret.encode())

    def guarded(handler):
        payload = request.get_json(silent=True) or {}
        if not authorized(payload):
            return jsonify({"ok": False, "reason": "fel hemligt ord"}), 403
        try:
            return jsonify(handler(payload))
        except Exception as exc:  # felet ska synas i loggen och i svaret, aldrig tystas
            log.exception("fel vid hantering av anrop")
            return jsonify({"ok": False, "reason": f"fel: {exc}"}), 502

    def handle_webhook(payload: dict) -> dict:
        action = str(payload.get("action", "")).lower()
        if action == "close":
            return bot.close()
        if action not in ("buy", "sell"):
            return {"ok": False, "reason": "action måste vara buy, sell eller close"}
        try:
            stop_points = float(payload.get("stop_points", 0))
            target_points = float(payload.get("target_points", 0))
        except (TypeError, ValueError):
            return {"ok": False, "reason": "stop_points och target_points måste vara tal"}
        return bot.enter("BUY" if action == "buy" else "SELL", stop_points, target_points)

    @app.post("/webhook")
    def webhook():
        return guarded(handle_webhook)

    @app.post("/stop")
    def stop():
        return guarded(lambda _: bot.emergency_stop())

    @app.post("/unlock")
    def unlock():
        return guarded(lambda _: bot.unlock())

    @app.post("/status")
    def status():
        return guarded(lambda _: bot.status())

    return app


def run_watchdog(bot: Bot, interval: float = 30.0) -> None:
    while True:
        try:
            bot.watchdog_tick()
        except Exception:
            log.exception("vakthunden kunde inte kontrollera kontot")
        time_module.sleep(interval)


LOGIN_FAILED_EXIT = 78


def main() -> None:
    from waitress import serve

    from .config import from_env, load_dotenv
    from .ig import IGClient, IGError

    load_dotenv()
    config = from_env()
    logging.basicConfig(
        level=logging.INFO,
        format="%(message)s",
        handlers=[logging.FileHandler(config.log_path, encoding="utf-8"), logging.StreamHandler()],
    )
    ig = IGClient(config.base_url, config.api_key, config.username, config.password, config.account_id)
    try:
        ig.login()
    except IGError as exc:
        # Egen felkod så att schemat inte försöker igen: upprepade felaktiga inloggningar kan låsa kontot.
        logging.error("Startar inte: %s", exc)
        raise SystemExit(LOGIN_FAILED_EXIT)
    bot = Bot(config, ig, risk.StateStore(config.state_path))
    print(f"Boten kör mot IG {config.environment}. Kontovärde: {ig.equity():.0f}")
    threading.Thread(target=run_watchdog, args=(bot,), daemon=True).start()
    serve(app=create_app(bot), host="127.0.0.1", port=8787)


if __name__ == "__main__":
    main()
