#!/usr/bin/env bash
# Publish web/ to the gh-pages branch (GitHub Pages "deploy from branch", no Actions needed).
set -euo pipefail
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
cp -r web/. "$tmp"/
rm -f "$tmp/package.json"
touch "$tmp/.nojekyll"
git -C "$tmp" init -q -b gh-pages
git -C "$tmp" add -A
git -C "$tmp" -c user.name="Kaymue" -c user.email="222456753+Kaymue-commits@users.noreply.github.com" commit -qm "publish dashboard $(date -u +%F)"
git -C "$tmp" -c credential.helper= -c credential.helper="!gh auth git-credential" push -qf "$(git remote get-url origin)" gh-pages
rm -rf "$tmp"
echo "pushed gh-pages"
