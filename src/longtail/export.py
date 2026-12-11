"""Export a compact, shareable dataset snapshot so anyone can rebuild results.json without an API key."""
from __future__ import annotations

import argparse
import gzip
import shutil
import sqlite3
from pathlib import Path

from .store import SCHEMA


def export(src: str, dst: str, cutoff: int | None = None) -> dict:
    """Copy all pools (+ discovery snapshots) and tracked pools' snaps/tokinfo/candles into a fresh DB, then gzip it.
    `cutoff` freezes the dataset: only pools created at or before it are kept."""
    out = Path(dst)
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        out.unlink()
    con = sqlite3.connect(out)
    con.executescript(SCHEMA)
    con.execute("ATTACH DATABASE ? AS s", (src,))
    # every pool seen (with its discovery snapshot) so cohort counts and graduation links rebuild exactly;
    # follow-up snapshots, token facts and candles for tracked pools
    where = "1=1" + (f" AND created_at <= {int(cutoff)}" if cutoff else "")
    upto = f" AND ts <= {int(cutoff)}" if cutoff else ""     # nothing observed after the freeze
    con.execute(f"INSERT INTO pools SELECT * FROM s.pools WHERE {where}")
    con.execute("""INSERT INTO snaps SELECT * FROM s.snaps WHERE pool_id IN (SELECT id FROM pools)
                   AND (mark='disc' OR pool_id IN (SELECT id FROM pools WHERE tracked=1))""" + upto)
    con.execute("INSERT INTO tokinfo SELECT * FROM s.tokinfo WHERE pool_id IN (SELECT id FROM pools WHERE tracked=1)" + upto)
    con.execute("INSERT INTO ohlcv SELECT * FROM s.ohlcv WHERE pool_id IN (SELECT id FROM pools WHERE tracked=1)"
                + (f" AND ts + 900 <= {int(cutoff)}" if cutoff else ""))
    con.execute("INSERT INTO meta SELECT * FROM s.meta WHERE k='source' OR k LIKE 'gap:%' OR k LIKE 'outage:%'")
    con.commit()
    stats = {t: con.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in ("pools", "snaps", "tokinfo", "ohlcv")}
    con.execute("VACUUM")
    con.close()
    with open(out, "rb") as f_in, gzip.open(str(out) + ".gz", "wb", 9) as f_out:
        shutil.copyfileobj(f_in, f_out)
    out.unlink()
    stats["gz_bytes"] = Path(str(out) + ".gz").stat().st_size
    return stats


def unpack(gz: str, dst: str) -> None:
    with gzip.open(gz, "rb") as f_in, open(dst, "wb") as f_out:
        shutil.copyfileobj(f_in, f_out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("--out", default="data/snapshot.db")
    ap.add_argument("--cutoff", type=int, default=None)
    a = ap.parse_args()
    print(export(a.src, a.out, a.cutoff))
