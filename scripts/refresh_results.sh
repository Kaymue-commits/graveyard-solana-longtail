#!/usr/bin/env bash
# Freeze the live dataset and rebuild everything that is committed from it:
#   data/snapshot.db.gz (shareable dataset), web/data/results.json, docs/img/*.png (real screenshots).
# The results are built FROM the exported snapshot with a fixed --now, so anyone can reproduce them byte for byte.
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PY:-../../venv-lt/bin/python}
NOW=${NOW:-$(date +%s)}
tmp=$(mktemp -d)
PYTHONPATH=src $PY -c "import sqlite3,sys; s=sqlite3.connect('data/longtail.db', timeout=120); d=sqlite3.connect(sys.argv[1]); s.backup(d)" "$tmp/live.db"
PYTHONPATH=src $PY -m longtail.export "$tmp/live.db" --out data/snapshot.db --cutoff "$NOW"
PYTHONPATH=src $PY -c "from longtail.export import unpack; unpack('data/snapshot.db.gz', '$tmp/snap.db')"
PYTHONPATH=src $PY -m longtail report --db "$tmp/snap.db" --now "$NOW" --out web/data/results.json
echo "$NOW" > data/FREEZE_NOW
rm -rf "$tmp"
if [ -n "${PW_DIR:-}" ]; then
  PYTHONPATH=src $PY -m longtail serve 8765 >/dev/null 2>&1 & srv=$!
  sleep 1
  node scripts/screenshots.mjs http://127.0.0.1:8765/index.html docs/img || true
  kill $srv
fi
echo "frozen at $NOW ($(date -d @"$NOW" -u +%FT%TZ))"
