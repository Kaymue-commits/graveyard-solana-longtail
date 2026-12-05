from longtail.collector import discover, revisit, token_infos, should_track, in_sample, parse_ts, info_row
from longtail.store import connect

NOW = 1_800_000_000


def pool(i, reserve=5000.0, created=NOW - 60):
    return {"id": f"solana_P{i}", "attributes": {
        "address": f"P{i}", "name": f"T{i}/SOL", "pool_created_at": "2026-12-05T23:40:57Z",
        "reserve_in_usd": str(reserve), "base_token_price_usd": "0.001", "fdv_usd": "1000",
        "volume_usd": {"h1": "10", "h24": "20"}, "transactions": {"h1": {"buys": 1, "sells": 2, "unique_traders": 2}}},
        "relationships": {"base_token": {"data": {"id": f"solana_T{i}"}}, "quote_token": {"data": {"id": "solana_SOL"}},
                          "dex": {"data": {"id": "pumpswap"}}}}


class Fake:
    def __init__(self, pages): self.pages, self.calls = pages, 0
    def new_pools(self, page=1): return self.pages[page - 1] if page <= len(self.pages) else []
    def pools_multi(self, addrs): return [{"id": f"solana_{a}", "attributes": pool(0)["attributes"]} for a in addrs]
    def token_info(self, t): return {"gt_score": "70", "mint_authority": "no", "freeze_authority": "no",
                                     "holders": {"count": 10, "distribution_percentage": {"top_10": "25.5"}},
                                     "developer_holding_percentage": "0.0", "twitter_handle": "x", "websites": []}


def test_discover_stores_everything_and_stops_at_known(tmp_path):
    con = connect(str(tmp_path / "c.db"))
    c = Fake([[pool(1), pool(2)], [pool(3)]])
    assert discover(c, con, now=NOW) == 3
    assert con.execute("SELECT count(*) FROM snaps WHERE mark='disc'").fetchone()[0] == 3
    # second run sees only known pools -> no new rows, no gap
    assert discover(c, con, now=NOW + 240) == 0
    assert not con.execute("SELECT 1 FROM meta WHERE k LIKE 'gap:%'").fetchone()


def test_gap_is_recorded_when_all_pages_are_new(tmp_path):
    con = connect(str(tmp_path / "c.db"))
    discover(Fake([[pool(1)]]), con, now=NOW)
    discover(Fake([[pool(10)], [pool(11)]]), con, max_pages=2, now=NOW + 3000)
    assert con.execute("SELECT 1 FROM meta WHERE k LIKE 'gap:%'").fetchone()


def test_tracking_rule_is_by_launch_liquidity_or_hash_sample():
    assert should_track("x", 3000) and should_track("x", 1e6)
    assert not should_track("solana_definitely_not_sampled_0", 10) or in_sample("solana_definitely_not_sampled_0")
    assert in_sample("a") == in_sample("a")


def test_revisit_snapshots_due_marks_once(tmp_path):
    con = connect(str(tmp_path / "c.db"))
    discover(Fake([[pool(1)]]), con, now=NOW)
    created = con.execute("SELECT created_at FROM pools").fetchone()[0]
    n1 = revisit(Fake([]), con, now=created + 3700)
    n2 = revisit(Fake([]), con, now=created + 3800)
    marks = {r[0] for r in con.execute("SELECT mark FROM snaps")}
    assert n1 == 1 and n2 == 0 and marks == {"disc", "1h"}


def test_token_info_record_and_parse():
    assert parse_ts("2026-12-05T23:40:57Z") == parse_ts("2026-12-05T23:40:57.000Z")
    row = info_row("p", 100, 0, {"gt_score": "70", "mint_authority": "no", "freeze_authority": "yes",
                                 "holders": {"count": 5, "distribution_percentage": {"top_10": "33.3"}},
                                 "twitter_handle": None, "websites": ["a"]})
    assert row[3] == 1 and row[5] == "no" and row[6] == "yes" and row[8] == 33.3 and row[10] == 0 and row[11] == 1
    assert info_row("p", 100, 0, None)[3] == 0


def test_token_infos_only_after_one_hour(tmp_path):
    con = connect(str(tmp_path / "c.db"))
    discover(Fake([[pool(1)]]), con, now=NOW)
    created = con.execute("SELECT created_at FROM pools").fetchone()[0]
    assert token_infos(Fake([]), con, now=created + 600) == 0
    assert token_infos(Fake([]), con, now=created + 3700) == 1
    assert con.execute("SELECT top10_pct FROM tokinfo").fetchone()[0] == 25.5
