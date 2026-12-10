#!/usr/bin/env bash
# Render the site and publish it to GitHub Pages.
#
# GitHub Pages serves a repository named <user>.github.io at the root of that
# address, which is why this publishes into a repository of its own rather
# than a branch of this one: at the root, every link the build writes
# ("/archive", "/static/…") is already correct, with no rewriting and nothing
# to go stale.
#
#   ./scripts/publish.sh
#
# The source stays here. Only the rendered output goes across, as a single
# commit each time — the published repository is an artefact, not a history.
set -o errexit
set -o nounset
set -o pipefail

cd "$(dirname "$0")/.."

USER_NAME="${PAGES_USER:-parth-vader314159}"
REPO="${PAGES_REPO:-https://github.com/${USER_NAME}/${USER_NAME}.github.io.git}"
PUBLIC_URL="${PAGES_URL:-https://${USER_NAME}.github.io}"

echo "building for ${PUBLIC_URL}"
BASE_URL="$PUBLIC_URL" .venv/bin/python -m scripts.build_static

if [ ! -f dist/index.html ]; then
  echo "build produced no index.html — stopping" >&2
  exit 1
fi

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

echo "publishing to ${REPO}"
if ! git clone --depth 1 --quiet "$REPO" "$WORK" 2>/dev/null; then
  echo "  (no published repository yet — creating the first commit)"
  git -C "$WORK" init --quiet
  git -C "$WORK" remote add origin "$REPO"
fi

# Mirror the build across, deletions included: a photograph removed here must
# disappear there too, which a plain copy would never do. The repository's
# own .git is excluded, so only published content is touched.
rsync --archive --delete --exclude '.git' dist/ "$WORK"/

git -C "$WORK" add -A
if git -C "$WORK" diff --cached --quiet 2>/dev/null; then
  echo "nothing changed since the last publish"
  exit 0
fi

git -C "$WORK" commit --quiet -m "Publish $(date -u '+%Y-%m-%d %H:%M UTC')"
git -C "$WORK" branch -M main
git -C "$WORK" push --quiet --force origin main

echo
echo "published — live in a minute or two at ${PUBLIC_URL}"
