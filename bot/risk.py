"""Riskreglerna. Ren logik utan nätverk, så att varje regel kan testas för sig.

Reglerna ligger här och inte i TradingView: en signal kan be om en affär,
men den kan aldrig ändra en gräns.
"""
from __future__ import annotations

import json
import math
import os
from dataclasses import asdict, dataclass
from datetime import datetime, time
from zoneinfo import ZoneInfo

NEW_YORK = ZoneInfo("America/New_York")
# Boten räknar i New York-tid eftersom USA och Sverige byter till sommartid olika veckor.
MARKET_OPEN = time(9, 30)
FLAT_TIME = time(15, 45)  # 21:45 svensk tid. Inga nya affärer, allt stängs.


@dataclass(frozen=True)
class Limits:
    risk_per_trade_sek: float = 500
    daily_soft_sek: float = 1500
    daily_hard_sek: float = 3000
    drawdown_pause_sek: float = 5000
    drawdown_stop_sek: float = 10000
    max_trades_per_day: int = 2
    sek_per_point: float = 10.5
    min_size: float = 1
    size_step: float = 1


@dataclass
class State:
    day: str = ""
    trades_today: int = 0
    day_start_equity: float | None = None
    peak_equity: float | None = None
    locked: bool = False
    lock_reason: str = ""
    # Toppen som gällde när pausen senast kvitterades. Pausregeln vilar tills kontot når en ny topp.
    pause_ack_peak: float | None = None


@dataclass(frozen=True)
class Decision:
    allow: bool
    reason: str
    size: float = 0.0


def trading_day(now: datetime) -> str:
    return now.astimezone(NEW_YORK).date().isoformat()


def is_weekend(now: datetime) -> bool:
    return now.astimezone(NEW_YORK).weekday() >= 5


def entries_open(now: datetime) -> bool:
    ny = now.astimezone(NEW_YORK)
    return ny.weekday() < 5 and MARKET_OPEN <= ny.time() < FLAT_TIME


def past_flat_time(now: datetime) -> bool:
    return now.astimezone(NEW_YORK).time() >= FLAT_TIME


def roll_day(state: State, now: datetime, equity: float) -> State:
    """Nollställer dagsräknarna vid ny handelsdag och följer högsta kontovärdet."""
    day = trading_day(now)
    if state.day != day:
        state.day = day
        state.trades_today = 0
        state.day_start_equity = equity
    if state.day_start_equity is None:
        state.day_start_equity = equity
    if state.peak_equity is None or equity > state.peak_equity:
        state.peak_equity = equity
    return state


def day_loss(state: State, equity: float) -> float:
    if state.day_start_equity is None:
        return 0.0
    return max(0.0, state.day_start_equity - equity)


def drawdown(state: State, equity: float) -> float:
    if state.peak_equity is None:
        return 0.0
    return max(0.0, state.peak_equity - equity)


def position_size(stop_points: float, limits: Limits) -> float | None:
    """Största storlek som håller risken inom taket. None om inte ens minsta storlek gör det."""
    if stop_points <= 0:
        return None
    raw = limits.risk_per_trade_sek / (stop_points * limits.sek_per_point)
    steps = math.floor(raw / limits.size_step + 1e-9)
    size = round(steps * limits.size_step, 6)
    if size < limits.min_size:
        return None
    return size


def hard_stop_reason(state: State, equity: float, limits: Limits) -> str | None:
    """Skäl att stänga allt och låsa boten, eller None."""
    if day_loss(state, equity) >= limits.daily_hard_sek:
        return f"dagstaket {limits.daily_hard_sek:.0f} kr är nått"
    if drawdown(state, equity) >= limits.drawdown_stop_sek:
        return f"total nedgång {limits.drawdown_stop_sek:.0f} kr är nådd, strategin ska läggas ner"
    paused_before = state.pause_ack_peak is not None and state.pause_ack_peak == state.peak_equity
    if drawdown(state, equity) >= limits.drawdown_pause_sek and not paused_before:
        return f"total nedgång {limits.drawdown_pause_sek:.0f} kr är nådd, paus och granskning"
    return None


def decide_entry(
    state: State,
    limits: Limits,
    now: datetime,
    equity: float,
    stop_points: float,
    target_points: float,
    has_open_position: bool,
) -> Decision:
    if state.locked:
        return Decision(False, f"boten är låst: {state.lock_reason}")
    if not entries_open(now):
        return Decision(False, "utanför handelstiden 09:30 till 15:45 New York-tid")
    if has_open_position:
        return Decision(False, "det finns redan en öppen position")
    if state.trades_today >= limits.max_trades_per_day:
        return Decision(False, f"högst {limits.max_trades_per_day} affärer per dag")
    if day_loss(state, equity) >= limits.daily_soft_sek:
        return Decision(False, f"botens dagsgräns {limits.daily_soft_sek:.0f} kr är nådd")
    if hard_stop_reason(state, equity, limits):
        return Decision(False, hard_stop_reason(state, equity, limits) or "")
    if stop_points <= 0 or target_points <= 0:
        return Decision(False, "order utan stopp eller mål avvisas")
    size = position_size(stop_points, limits)
    if size is None:
        risk = stop_points * limits.sek_per_point * limits.min_size
        return Decision(
            False,
            f"stoppen {stop_points:g} punkter ger risk {risk:.0f} kr med minsta storlek, över taket {limits.risk_per_trade_sek:.0f} kr",
        )
    return Decision(True, "ok", size)


class StateStore:
    """Sparar läget i en liten JSON-fil så att räknarna överlever en omstart."""

    def __init__(self, path: str):
        self.path = path

    def load(self) -> State:
        if not os.path.exists(self.path):
            return State()
        with open(self.path, encoding="utf-8") as f:
            return State(**json.load(f))

    def save(self, state: State) -> None:
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(asdict(state), f, ensure_ascii=False, indent=2)
        os.replace(tmp, self.path)
