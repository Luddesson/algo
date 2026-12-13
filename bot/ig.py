"""Tunn koppling mot IG:s REST-API. Bara det boten behöver: logga in, kontovärde,
öppna position med stopp och mål, lista positioner, stänga.
"""
from __future__ import annotations

import time as time_module

import requests


class IGError(Exception):
    pass


class IGClient:
    def __init__(self, base_url, api_key, username, password, account_id=None, http=None, sleep=time_module.sleep):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.username = username
        self.password = password
        self.account_id = account_id
        self.http = http or requests.Session()
        self.sleep = sleep
        self._tokens: dict[str, str] = {}

    def _headers(self, version: int) -> dict[str, str]:
        headers = {
            "X-IG-API-KEY": self.api_key,
            "Version": str(version),
            "Content-Type": "application/json; charset=UTF-8",
            "Accept": "application/json; charset=UTF-8",
        }
        headers.update(self._tokens)
        return headers

    def login(self) -> None:
        self._tokens = {}
        resp = self.http.post(
            self.base_url + "/session",
            json={"identifier": self.username, "password": self.password},
            headers=self._headers(2),
            timeout=15,
        )
        if resp.status_code != 200:
            raise IGError(f"inloggning misslyckades ({resp.status_code}): {_error_code(resp)}")
        cst = resp.headers.get("CST")
        token = resp.headers.get("X-SECURITY-TOKEN")
        if not cst or not token:
            raise IGError("inloggningen gav inga sessionsnycklar")
        self._tokens = {"CST": cst, "X-SECURITY-TOKEN": token}
        current = (resp.json() or {}).get("currentAccountId")
        if self.account_id and current != self.account_id:
            self._switch_account()

    def _switch_account(self) -> None:
        """Order läggs på sessionens aktiva konto. Byt till det valda, annars vaktar gränserna fel konto."""
        resp = self.http.request(
            "PUT",
            self.base_url + "/session",
            json={"accountId": self.account_id, "defaultAccount": False},
            headers=self._headers(1),
            params=None,
            timeout=15,
        )
        if resp.status_code != 200:
            self._tokens = {}
            raise IGError(f"kunde inte byta till konto {self.account_id} ({resp.status_code}): {_error_code(resp)}")
        token = resp.headers.get("X-SECURITY-TOKEN")
        if token:
            self._tokens["X-SECURITY-TOKEN"] = token

    def _request(self, method: str, path: str, version: int, body=None, extra_headers=None, params=None):
        if not self._tokens:
            self.login()
        for attempt in (1, 2):
            headers = self._headers(version)
            headers.update(extra_headers or {})
            resp = self.http.request(
                method, self.base_url + path, json=body, headers=headers, params=params, timeout=15
            )
            if resp.status_code == 401 and attempt == 1:
                self.login()  # sessionen har gått ut, försök en gång till
                continue
            if resp.status_code != 200:
                raise IGError(f"{method} {path} gav {resp.status_code}: {_error_code(resp)}")
            return resp.json()
        raise IGError(f"{method} {path} misslyckades efter ny inloggning")

    def equity(self) -> float:
        """Kontovärde inklusive orealiserat resultat."""
        accounts = self._request("GET", "/accounts", 1).get("accounts", [])
        chosen = None
        for account in accounts:
            if self.account_id and account.get("accountId") == self.account_id:
                chosen = account
            elif not self.account_id and account.get("preferred"):
                chosen = account
        if chosen is None:
            raise IGError("hittade inte kontot hos IG")
        balance = chosen["balance"]
        return float(balance["balance"]) + float(balance.get("profitLoss") or 0)

    def positions(self, epic: str | None = None) -> list[dict]:
        rows = self._request("GET", "/positions", 2).get("positions", [])
        if epic:
            rows = [r for r in rows if r.get("market", {}).get("epic") == epic]
        return rows

    def open_position(self, epic, direction, size, stop_distance, limit_distance, currency, expiry) -> dict:
        body = {
            "epic": epic,
            "expiry": expiry,
            "direction": direction,
            "size": size,
            "orderType": "MARKET",
            "currencyCode": currency,
            "forceOpen": True,
            "guaranteedStop": False,
            "stopDistance": stop_distance,
            "limitDistance": limit_distance,
        }
        ref = self._request("POST", "/positions/otc", 2, body)["dealReference"]
        return self.confirm(ref)

    def close_position(self, position: dict) -> dict:
        pos = position["position"]
        body = {
            "dealId": pos["dealId"],
            "direction": "SELL" if pos["direction"] == "BUY" else "BUY",
            "size": pos["size"],
            "orderType": "MARKET",
        }
        # IG tar emot stängning som POST med _method: DELETE, eftersom DELETE med innehåll ofta stoppas på vägen.
        ref = self._request("POST", "/positions/otc", 1, body, {"_method": "DELETE"})["dealReference"]
        return self.confirm(ref)

    def close_all(self, epic: str | None = None) -> list[dict]:
        return [self.close_position(p) for p in self.positions(epic)]

    def confirm(self, deal_reference: str) -> dict:
        last_error = None
        for _ in range(5):
            try:
                return self._request("GET", f"/confirms/{deal_reference}", 1)
            except IGError as exc:
                last_error = exc
                self.sleep(1)
        raise IGError(f"ingen bekräftelse för {deal_reference}: {last_error}")


def _error_code(resp) -> str:
    try:
        return str(resp.json().get("errorCode", "okänt fel"))
    except ValueError:
        return "okänt fel"
