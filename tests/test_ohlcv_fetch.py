import time

from longtail.ohlcv_fetch import fetch_pool, pending
from longtail.store import connect


class FakeClient:
    def __init__(self, rows): self.rows = rows
    def ohlcv(self, *a, **k): return self.rows


def _db(tmp_path, created):
    con = connect(str(tmp_path / "t.db"))
    cols = [r[1] for r in con.execute("PRAGMA table_info(pools)")]
    vals = {c: None for c in cols}
    vals.update(id="solana_P", address="P", created_at=created, first_seen=created, tracked=1)
    con.execute(f"INSERT INTO pools ({','.join(vals)}) VALUES ({','.join('?' * len(vals))})", list(vals.values()))
    con.commit()
    return con


def test_early_fetch_is_refreshed_once_pool_matures(tmp_path):
    now = int(time.time())
    con = _db(tmp_path, now - 3 * 3600)
    assert [r["id"] for r in pending(con, 2 * 3600, now, 10)] == ["solana_P"]
    fetch_pool(FakeClient([[now - 900, 1, 1, 1, 1, 10]]), con, "solana_P", "P")
    assert pending(con, 2 * 3600, now, 10) == []          # fetched after maturity at 2h
    assert len(pending(con, 96 * 3600, now + 100 * 3600, 10)) == 1   # but stale for the 96h run


def test_empty_candles_are_marked_and_not_refetched(tmp_path):
    now = int(time.time())
    con = _db(tmp_path, now - 3 * 3600)
    fetch_pool(FakeClient([]), con, "solana_P", "P")
    assert con.execute("SELECT v FROM meta WHERE k='nocandle:solana_P'").fetchone()
    assert pending(con, 2 * 3600, now, 10) == []
