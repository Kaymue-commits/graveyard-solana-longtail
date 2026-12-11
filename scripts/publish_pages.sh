#!/usr/bin/env bash
# Publish web/ to the gh-pages branch (GitHub Pages "deploy from branch", no Actions needed).
# Adds a commit on top of the existing gh-pages branch (never force-pushes).
set -euo pipefail
cd "$(dirname "$0")/.."
remote=$(git remote get-url origin)
tmp=$(mktemp -d)
if git ls-remote --exit-code --heads "$remote" gh-pages >/dev/null 2>&1; then
  git -c credential.helper= -c credential.helper="!gh auth git-credential" clone -q --depth 1 -b gh-pages "$remote" "$tmp"
  find "$tmp" -mindepth 1 -maxdepth 1 ! -name .git -exec rm -rf {} +
else
  git -C "$tmp" init -q -b gh-pages
fi
cp -r web/. "$tmp"/
rm -f "$tmp/package.json"
touch "$tmp/.nojekyll"
git -C "$tmp" add -A
git -C "$tmp" -c user.name="Kaymue" -c user.email="222456753+Kaymue-commits@users.noreply.github.com" commit -qm "publish dashboard $(date -u +%FT%TZ)" || echo "nothing to publish"
git -C "$tmp" -c credential.helper= -c credential.helper="!gh auth git-credential" push -q "$remote" gh-pages
rm -rf "$tmp"
echo "pushed gh-pages"
