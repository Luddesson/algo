"""Inställningar. Allt läses från miljövariabler (filen .env), inget står i koden."""
from __future__ import annotations

import os
from dataclasses import dataclass

from .risk import Limits

BASE_URLS = {
    "demo": "https://demo-api.ig.com/gateway/deal",
    "live": "https://api.ig.com/gateway/deal",
}
# Måste skrivas ordagrant i ALLOW_LIVE för att boten ska få röra ett riktigt konto.
LIVE_PHRASE = "ja-riktiga-pengar"


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class Config:
    environment: str
    base_url: str
    api_key: str
    username: str
    password: str
    account_id: str | None
    epic: str
    currency: str
    expiry: str
    webhook_secret: str
    limits: Limits
    state_path: str = "state.json"
    log_path: str = "bot.log"


def load_dotenv(path: str = ".env") -> None:
    """Läser KEY=VALUE-rader till miljön. Redan satta variabler skrivs inte över."""
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip())


def _required(env: dict, key: str) -> str:
    value = env.get(key, "").strip()
    if not value:
        raise ConfigError(f"{key} saknas i .env")
    return value


def from_env(env: dict | None = None) -> Config:
    env = dict(os.environ) if env is None else env
    environment = env.get("IG_ENVIRONMENT", "demo").strip().lower()
    if environment not in BASE_URLS:
        raise ConfigError("IG_ENVIRONMENT måste vara demo eller live")
    if environment == "live" and env.get("ALLOW_LIVE", "") != LIVE_PHRASE:
        raise ConfigError(
            "IG_ENVIRONMENT=live kräver ALLOW_LIVE=" + LIVE_PHRASE + ". Boten startar inte mot riktigt konto av misstag."
        )
    secret = _required(env, "WEBHOOK_SECRET")
    if len(secret) < 16:
        raise ConfigError("WEBHOOK_SECRET måste vara minst 16 tecken")
    limits = Limits(
        risk_per_trade_sek=float(env.get("RISK_PER_TRADE_SEK", 500)),
        daily_soft_sek=float(env.get("DAILY_SOFT_LIMIT_SEK", 1500)),
        daily_hard_sek=float(env.get("DAILY_HARD_LIMIT_SEK", 3000)),
        drawdown_pause_sek=float(env.get("DRAWDOWN_PAUSE_SEK", 5000)),
        drawdown_stop_sek=float(env.get("DRAWDOWN_STOP_SEK", 10000)),
        max_trades_per_day=int(env.get("MAX_TRADES_PER_DAY", 2)),
        sek_per_point=float(env.get("SEK_PER_POINT", 10.5)),
        min_size=float(env.get("MIN_SIZE", 1)),
        size_step=float(env.get("SIZE_STEP", 1)),
    )
    return Config(
        environment=environment,
        base_url=BASE_URLS[environment],
        api_key=_required(env, "IG_API_KEY"),
        username=_required(env, "IG_USERNAME"),
        password=_required(env, "IG_PASSWORD"),
        account_id=env.get("IG_ACCOUNT_ID", "").strip() or None,
        epic=_required(env, "IG_EPIC"),
        currency=env.get("IG_CURRENCY", "USD").strip(),
        expiry=env.get("IG_EXPIRY", "-").strip(),
        webhook_secret=secret,
        limits=limits,
        state_path=env.get("STATE_PATH", "state.json"),
        log_path=env.get("LOG_PATH", "bot.log"),
    )
