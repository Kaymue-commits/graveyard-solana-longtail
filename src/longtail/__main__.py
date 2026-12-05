"""python -m longtail <command>: collect | candles | report | serve | status"""
from __future__ import annotations

import sys


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else "help"
    rest = argv[1:]
    if cmd == "collect":
        from . import collector
        sys.argv = ["collector"] + rest
        runpy_main(collector)
    elif cmd == "candles":
        from . import ohlcv_fetch
        sys.argv = ["ohlcv_fetch"] + rest
        runpy_main(ohlcv_fetch)
    elif cmd == "report":
        from . import report
        sys.argv = ["report"] + rest
        runpy_main(report)
    elif cmd == "serve":
        import functools
        import http.server
        from .config import ROOT
        port = int(rest[0]) if rest else 8000
        h = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT / "web"))
        print(f"Graveyard dashboard on http://127.0.0.1:{port}")
        http.server.ThreadingHTTPServer(("127.0.0.1", port), h).serve_forever()
    elif cmd == "status":
        from .config import load_config
        from .store import connect
        cfg = load_config()
        con = connect(cfg.db_path)
        print("source:", cfg.source_label)
        for q, label in [("SELECT count(*) FROM pools", "pools"), ("SELECT count(*) FROM pools WHERE tracked=1", "tracked"),
                         ("SELECT count(*) FROM snaps", "snapshots"), ("SELECT count(*) FROM tokinfo", "token infos"),
                         ("SELECT count(DISTINCT pool_id) FROM ohlcv", "pools with candles")]:
            print(f"{label:>20}: {con.execute(q).fetchone()[0]}")
    else:
        print(__doc__)
        return 0 if cmd == "help" else 2
    return 0


def runpy_main(mod) -> None:
    import runpy
    runpy.run_module(mod.__name__, run_name="__main__")


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
