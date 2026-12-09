#!/bin/bash
# Commit the CS07 line log back to the repo (if changed). Same pattern as save.sh (CS04).
set -e
git config user.name "cs07-bot"
git config user.email "cs07-bot@users.noreply.github.com"
git add data/live/cs07 logs/cs07.log 2>/dev/null || true
if git diff --cached --quiet; then echo "nothing to save"; exit 0; fi
git commit -q -m "$1 $(date -u '+%Y-%m-%d %H:%M UTC')"
for i in 1 2 3 4 5; do
  git pull -q --rebase origin "${GITHUB_REF_NAME:-main}" && git push -q origin HEAD:"${GITHUB_REF_NAME:-main}" && exit 0
  sleep $((5 * i))
done
echo "push failed"; exit 1
