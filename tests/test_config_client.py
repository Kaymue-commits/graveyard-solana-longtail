import pytest
from longtail.config import load_config
from longtail.client import CoinGeckoClient, ApiError


def test_no_key_uses_keyless_public_endpoint():
    c = load_config({})
    assert c.plan == "public" and c.key_header is None and "geckoterminal" in c.base_url


def test_pro_key_switches_to_pro_api_and_header():
    c = load_config({"COINGECKO_API_KEY": "k", "COINGECKO_PLAN": "pro"})
    assert c.base_url == "https://pro-api.coingecko.com/api/v3/onchain" and c.key_header == "x-cg-pro-api-key"


def test_demo_key_uses_demo_header():
    c = load_config({"COINGECKO_API_KEY": "k", "COINGECKO_PLAN": "demo"})
    assert c.base_url.startswith("https://api.coingecko.com/") and c.key_header == "x-cg-demo-api-key"


def test_bad_plan_rejected():
    with pytest.raises(ValueError):
        load_config({"COINGECKO_API_KEY": "k", "COINGECKO_PLAN": "enterprise"})


class FakeResp:
    def __init__(self, status, body=None, headers=None):
        self.status_code, self._b, self.headers, self.text = status, body, headers or {}, "x"
    def json(self):
        return self._b


class FakeSession:
    def __init__(self, resps):
        self.resps, self.headers, self.urls = list(resps), {}, []
    def get(self, url, params=None, timeout=0):
        self.urls.append((url, params))
        return self.resps.pop(0)


def test_client_sends_key_header_and_builds_urls(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda s: None)
    cfg = load_config({"COINGECKO_API_KEY": "secret", "COINGECKO_PLAN": "pro"})
    s = FakeSession([FakeResp(200, {"data": [{"id": "a"}]})])
    c = CoinGeckoClient(cfg, s)
    assert c.new_pools(2) == [{"id": "a"}]
    assert s.headers["x-cg-pro-api-key"] == "secret"
    assert s.urls[0] == ("https://pro-api.coingecko.com/api/v3/onchain/networks/solana/new_pools", {"page": 2})


def test_client_retries_on_429_then_succeeds_and_404_is_none(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda s: None)
    s = FakeSession([FakeResp(429, headers={"retry-after": "1"}), FakeResp(200, {"data": {"attributes": {"ohlcv_list": [[2, 1, 1, 1, 1, 1], [1, 1, 1, 1, 1, 1]]}}}), FakeResp(404)])
    c = CoinGeckoClient(load_config({}), s)
    assert [x[0] for x in c.ohlcv("p", "minute", 15)] == [1, 2]    # sorted oldest first
    assert c.pool("zzz") is None


def test_client_raises_on_auth_error(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda s: None)
    c = CoinGeckoClient(load_config({}), FakeSession([FakeResp(401)]))
    with pytest.raises(ApiError):
        c.new_pools()
