"""Kontroll mot IG utan att lägga någon order.

Kör:  python -m bot.check
Skriver ut kontot, marknader som matchar sökordet och handelsreglerna för IG_EPIC.
Utskriften innehåller inga lösenord eller nycklar och kan klistras in i chatten.
"""
from __future__ import annotations

import sys

from .config import ConfigError, from_env, load_dotenv
from .ig import IGClient, IGError

SEARCH_TERM = "US Tech 100"


def describe_market(details: dict) -> list[str]:
    instrument = details.get("instrument", {})
    rules = details.get("dealingRules", {})
    snapshot = details.get("snapshot", {})
    currencies = ", ".join(c.get("code", "?") for c in instrument.get("currencies") or [])

    def rule(name: str) -> str:
        value = rules.get(name) or {}
        return f"{value.get('value')} {value.get('unit', '')}".strip()

    return [
        f"  namn: {instrument.get('name')}",
        f"  typ: {instrument.get('type')}, förfall: {instrument.get('expiry')}",
        f"  kontraktsstorlek: {instrument.get('contractSize')}, värde per punkt: {instrument.get('valueOfOnePip')}",
        f"  valutor: {currencies}",
        f"  minsta storlek: {rule('minDealSize')}",
        f"  minsta stoppavstånd: {rule('minNormalStopOrLimitDistance')}",
        f"  status: {snapshot.get('marketStatus')}, köp {snapshot.get('offer')}, sälj {snapshot.get('bid')}",
    ]


def run(ig: IGClient, epic: str, out=print) -> None:
    accounts = ig._request("GET", "/accounts", 1).get("accounts", [])
    out("Konton:")
    for account in accounts:
        balance = account.get("balance", {})
        out(
            f"  {account.get('accountId')} {account.get('accountType')} {account.get('currency')} "
            f"saldo {balance.get('balance')} förvalt: {account.get('preferred')}"
        )
    out(f"Marknader som matchar '{SEARCH_TERM}':")
    found = ig._request("GET", "/markets", 1, params={"searchTerm": SEARCH_TERM}).get("markets", [])
    for market in found:
        out(f"  {market.get('epic')}  {market.get('instrumentName')}  {market.get('instrumentType')}  {market.get('expiry')}")
    out(f"Handelsregler för IG_EPIC={epic}:")
    try:
        for line in describe_market(ig._request("GET", f"/markets/{epic}", 3)):
            out(line)
    except IGError as exc:
        out(f"  kunde inte läsa marknaden: {exc}")
        out("  Välj en epic ur listan ovan och skriv in den som IG_EPIC i .env.")


def main() -> int:
    load_dotenv()
    try:
        config = from_env()
    except ConfigError as exc:
        print(f"Fel i .env: {exc}")
        return 1
    ig = IGClient(config.base_url, config.api_key, config.username, config.password, config.account_id)
    try:
        ig.login()
        print(f"Inloggad mot IG {config.environment}.")
        run(ig, config.epic)
    except IGError as exc:
        print(f"IG svarade med fel: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
