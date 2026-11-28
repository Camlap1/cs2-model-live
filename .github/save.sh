#!/bin/bash
# Commit the CS04 ledger, cache and dashboard files back to the repo (if changed).
set -e
git config user.name "cs04-bot"
git config user.email "cs04-bot@users.noreply.github.com"
git add data/live/cs04 logs 2>/dev/null || true
if git diff --cached --quiet; then echo "nothing to save"; exit 0; fi
git commit -q -m "$1 $(date -u '+%Y-%m-%d %H:%M UTC')"
for i in 1 2 3; do
  git pull -q --rebase origin "${GITHUB_REF_NAME:-main}" && git push -q origin HEAD:"${GITHUB_REF_NAME:-main}" && exit 0
  sleep 5
done
echo "push failed"; exit 1
