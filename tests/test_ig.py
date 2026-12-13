import pytest

from bot.ig import IGClient, IGError


class Resp:
    def __init__(self, status=200, body=None, headers=None):
        self.status_code, self._body, self.headers = status, body or {}, headers or {}

    def json(self):
        return self._body


class FakeHTTP:
    """Spelar upp förberedda svar och sparar varje anrop."""

    def __init__(self, replies):
        self.replies, self.calls = list(replies), []

    def post(self, url, json=None, headers=None, timeout=None):
        return self.request("POST", url, json=json, headers=headers, timeout=timeout)

    def request(self, method, url, json=None, headers=None, timeout=None):
        self.calls.append({"method": method, "url": url, "json": json, "headers": dict(headers)})
        return self.replies.pop(0)


LOGIN = Resp(headers={"CST": "c1", "X-SECURITY-TOKEN": "x1"})


def client(replies):
    http = FakeHTTP(replies)
    return IGClient("https://demo/gateway/deal", "KEY", "user", "pw", http=http, sleep=lambda _: None), http


def test_login_stores_tokens_and_sends_them_on_next_call():
    ig, http = client([LOGIN, Resp(body={"positions": []})])
    assert ig.positions() == []
    assert http.calls[0]["json"] == {"identifier": "user", "password": "pw"}
    assert http.calls[1]["headers"]["CST"] == "c1"
    assert http.calls[1]["headers"]["X-IG-API-KEY"] == "KEY"


def test_expired_session_logs_in_again_once():
    ig, http = client([LOGIN, Resp(401), Resp(headers={"CST": "c2", "X-SECURITY-TOKEN": "x2"}), Resp(body={"positions": []})])
    assert ig.positions() == []
    assert http.calls[3]["headers"]["CST"] == "c2"


def test_failed_login_raises_with_error_code():
    ig, _ = client([Resp(401, {"errorCode": "error.security.invalid-details"})])
    with pytest.raises(IGError, match="invalid-details"):
        ig.login()


def test_equity_is_balance_plus_open_result_of_preferred_account():
    accounts = {"accounts": [
        {"accountId": "A", "preferred": False, "balance": {"balance": 1, "profitLoss": 0}},
        {"accountId": "B", "preferred": True, "balance": {"balance": 50000, "profitLoss": -250.5}},
    ]}
    ig, _ = client([LOGIN, Resp(body=accounts)])
    assert ig.equity() == 49749.5


def test_open_position_sends_stop_and_target_and_returns_confirmation():
    ig, http = client([LOGIN, Resp(body={"dealReference": "R1"}), Resp(body={"dealStatus": "ACCEPTED"})])
    assert ig.open_position("EPIC", "BUY", 1, 40, 80, "USD", "-") == {"dealStatus": "ACCEPTED"}
    body = http.calls[1]["json"]
    assert (body["stopDistance"], body["limitDistance"], body["orderType"], body["forceOpen"]) == (40, 80, "MARKET", True)
    assert http.calls[1]["headers"]["Version"] == "2"
    assert http.calls[2]["url"].endswith("/confirms/R1")


def test_close_sends_opposite_direction_with_delete_override():
    position = {"position": {"dealId": "D1", "direction": "BUY", "size": 1}, "market": {"epic": "EPIC"}}
    ig, http = client([LOGIN, Resp(body={"positions": [position]}), Resp(body={"dealReference": "R2"}), Resp(body={"dealStatus": "ACCEPTED"})])
    assert len(ig.close_all("EPIC")) == 1
    call = http.calls[2]
    assert call["json"] == {"dealId": "D1", "direction": "SELL", "size": 1, "orderType": "MARKET"}
    assert call["headers"]["_method"] == "DELETE"
