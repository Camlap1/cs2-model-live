# cs2-model-live — CS04 paper trade (cloud)

Forward paper test of the CS03 CS2 power rating (round-share model) against Thunderpick match-winner prices.
Pre-registered 2026-11-28 (`docs/CS04_preregistration.md`). **Paper money only.**

Rule: bet the side with the higher expected value if P(model) x Thunderpick odds > 1.05; flat 1 unit; price = last
snapshot before the scheduled start (within 3 h). Tier S/A, Bo1/3/5. PASS = ROI 95% CI above 0 after 300 bets.

## What runs when
| Workflow step | When | What it does |
| --- | --- | --- |
| Refit | Mondays (first run after 00:00 UTC) | Updates bo3.gg results/lineups and refits the frozen CS03 model (`ratings.json`) |
| Paper trade | every 30 min | Snapshots Thunderpick prices, decides series that have started, grades finished series, writes dashboard files |
| Closing line value | daily ~06:00 UTC | Pinnacle closing prices for graded bets via OddsPapi (free historical odds; ~4 quota calls/month, capped at 15) |

Each run commits `data/live/cs04/` back to the repo.

## Secrets (Settings → Secrets and variables → Actions)
- `ODDSPAPI_KEY` — OddsPapi key (optional; only for closing line value)

## Files
- `code/cs04_refit.py` — data update + frozen CS03 M2 model (reproduces the CS03 test predictions to <1 pt)
- `code/cs04.py` — snapshots, betting rule, grading, CLV, dashboard files
- `data/live/cs04/decisions.csv` — every series seen: prices, model probability, EV, bet, result, CLV
- `data/live/cs04/snapshots.csv` — every price snapshot
- `data/live/cs04/dash/` — summary.json, decisions.json, upcoming.json

---

# CS07 Step 0 — PrizePicks headshot line logger

Is the PrizePicks maps 1-2 **headshot** line just the kills line x the player's usual headshot rate (no opponent
pricing)? Step 0 needs real closing lines, and history is not available on our KashRock plan, so this logs forward.
Pre-registration (draft): `~/Documents/cs2-model/hypotheses/CS07_headshot_lines/` on the Mac.

| Workflow | When | What it does |
| --- | --- | --- |
| `cs07_lines.yml` | every 30 min (:12/:42) | Pulls the KashRock CS2 DFS board; keeps maps 1-2 kills + headshot lines from MA-legal DFS books (PrizePicks = test book; Underdog/Betr/etc. for comparison); logs every new/changed line; at the scheduled start writes the last pregame line to `closing.csv` |

Secret: `KASHROCK_KEY` (Settings → Secrets and variables → Actions). The run fails with a clear message if missing.

Files (append-only; never edited):
- `data/live/cs07/events_YYYY-MM.csv` — every new or changed line (line, price, payout multiplier, promo flag)
- `data/live/cs07/closing.csv` — one row per line at its scheduled start: the closing line Step 0 tests
- `data/live/cs07/state.json` — open lines (working file; changes only when lines change)

Count so far: Actions → CS07 line logger → Run workflow → mode `summary`.
