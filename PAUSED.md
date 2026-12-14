# CS04 paper trade: PAUSED 2026-12-14

Paused by Cameron after 20 graded bets: "not seeing a consistent opportunity". No pre-registered verdict was
reached (the rule needs 300 bets, or 150 for the futility stop), so this is a pause, not a PASS or FAIL.

At pause (series through 2026-12-14 15:00 UTC):
- Record 8-12, -7.84 units, ROI -39.2% (95% range -72.8% to -4.3%), average odds taken 1.93
- Closing line value vs Pinnacle: -3.3 points on average over all 20 bets (prices taken were worse than the close)
- 58 tier S/A series seen, 52 eligible

The workflow no longer runs on a schedule, and timer-triggered runs are skipped. The ledger in data/live/cs04 is
kept as it was. To resume: restore the `schedule` block in .github/workflows/cs04.yml and remove the job's `if:` line.
