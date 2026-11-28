# Pre-registration: CS03 (KenPom-style CS2 power rating)
Drafted 2026-11-27. LOCKED 2026-11-27 (approved by Cameron, before any model was fit on the main period).
Changes after locking need a dated entry in notes/decisions.md and make the changed part exploratory.

What has already been looked at (declared so it can't sneak into the test):
- Pilot: maps 2026-08-27 to 2026-11-25 (Excel Phase 1/2 fits, quick walk-forward, lambda choice).
- History pull 2025-09-01 to 2026-11-26 (data/raw/bo3gg/2026-11-27-history/): only row counts,
  monthly coverage and a score cross-check were inspected. No model was fit on 2026-01-01 to 2026-08-26.

## 1. The idea in one sentence
An opponent-adjusted rating built on round share per map (the KenPom "efficiency margin" idea) predicts
CS2 map and series results better than a plain win/loss Elo, and well enough to sit close to the
closing market, making it a foundation for map-level and veto-based edges later.

## 2. Why it might work / why it might not
- For: rounds are ~20-30 data points per map vs 1 win/loss; public rankings (HLTV, VRS) measure
  achievement, not prediction; esports books spread traders across many titles.
- Against (honest prior): sharp bettors have run Elo/Glicko-on-rounds models for years, so beating the
  close on tier-1 moneylines is unlikely. The pilot walk-forward was weak (map log loss 0.678-0.685 vs
  0.693 coin flip) with only 6-12 weeks of history per fold.

## 3. Periods (by match start, UTC)
| Role | Period |
| --- | --- |
| History only (ratings warm-up, never scored) | 2025-09-01 to 2025-12-31 |
| Main test, Tests 1 and 3 (run once) | 2026-01-01 to 2026-08-26 |
| Pilot (already seen; never scored) | 2026-08-27 to 2026-11-25 |
| Market test, Test 2 | see section 8 (depends on the odds source) |

## 4. Data and inclusion
- Source: bo3.gg public API via code/pull_bo3_history.py (pull of 2026-11-27).
- Universe: teams that played a tier S or A match in the window, plus teams with 5+ matches vs those
  teams. Every map between two universe teams feeds the ratings (any tier).
- Dropped before anything is fit: series whose map results don't add up to the series score, maps
  with an unresolvable winner, invalid scores (forfeits, unfinished maps). See issues_hist.csv.
- Scored maps (the evaluation set): main-period maps from tier S or A events where both teams have
  >= 15 rated maps in the previous 120 days.

## 5. Models (all walk-forward: refit every Monday 00:00 UTC on maps before that time)
- M0 baseline: map Elo, start 1500, K = 20, no recency decay (same as CS01). Map P = 1/(1+10^(-diff/400)).
- M1 (Phase 1): Bradley-Terry on map wins. Recency half-life 75 days, online maps x0.8, ridge lambda 1.
- M2 (Phase 2, PRIMARY): least squares on round-share log-odds, (rounds + 0.5)/(played + 1), weight =
  recency x LAN x rounds/24, ridge lambda 1. Map win P = 1/(1+e^(-k * (rA - rB))), with k fit by
  maximum likelihood on the previous 120 days of maps at each refit.
- Roster rule (all models): a team keeps its rating while at least 3 of its last map's 5 players are
  in the current lineup. Otherwise it starts again at 0 (Elo 1500) under a new identity. Maps without
  a lineup inherit the team's last known identity.
- Settings above are frozen. No tuning on the main period.

## 6. Primary test (the ONE that decides Test 1)
Mean map log loss on the evaluation set: M2 vs M0.
Difference d = LL(M0) - LL(M2) (positive = M2 better). 95% CI by cluster bootstrap over matches,
2000 resamples, seed 2026.

## 7. Decision rules (Test 1)
- PASS: d >= 0.005 AND CI lower bound > 0 -> rating concept is worth building on (go to Test 2 and
  map-level adjustments).
- FAIL: d <= 0 -> the round-share rating adds nothing over a plain Elo; stop CS03 as a match-winner idea
  (round ratings may still feed kill-prop projections).
- AMBIGUOUS: anything else -> record; no market test until a longer history or map-level version.

## 8. Test 2: market comparison (separate decision, needs real closing odds)
Bo3 match-winner probability from M2 (q^2 (3 - 2q) with q = map P; Bo1 = q; Bo5 analogous) vs the
de-vigged closing price.
- PASS (foundation is market-grade): M2 log loss <= 1.02 x closing-line log loss on the same matches.
- Otherwise: record the gap; do not bet; list the matches where model and market disagree most.
- Odds source (chosen by Cameron 2026-11-27): OddsPortal average closing match-winner odds, de-vigged
  proportionally (p_i = (1/o_i) / sum(1/o)).
- Matches: Bo3 (and Bo1/Bo5) series in the main period whose maps are in the Test 1 evaluation set and that
  have OddsPortal closing odds. Odds are collected and matched to series by team names + date BEFORE the
  model's match probabilities are computed for those series.
- Minimum sample: 150 series. Fewer -> Test 2 is reported as exploratory only (no PASS/FAIL).

## 9. Secondary checks (reported, never decide)
- M1 vs M0 and M2 vs M1 map log loss; Brier scores.
- Round-margin accuracy: correlation and mean absolute error of predicted vs actual round margin (M2).
- Calibration: 10 buckets of predicted map P vs actual win rate (M2).
- Bo3 match log loss, M2 vs M0.
- Stability: d by calendar quarter, by LAN vs online, by tier S vs A.
- Effect of the roster rule: M2 with and without it.

## 10. What happens after each outcome
PASS -> Test 2 on real closing odds; build map-specific ratings and the veto model (Phase 4) as new
pre-registered hypotheses. No money before Test 2 passes.
AMBIGUOUS -> record; extend history and rerun only as an exploratory analysis.
FAIL -> record; close CS03 as a match-winner idea; keep the data and ratings for kill-prop work.

## Amendment 1 (2026-11-27, approved by Cameron, BEFORE any OddsPapi odds were pulled)
Reason: the pre-registered Test 2 source (OddsPortal) has closing odds for only ~16-20 main-period series
(minimum is 150). Test 2 has not been computed on any data.
- New Test 2 odds source: OddsPapi historical odds, bookmaker Pinnacle, match-winner market.
- Closing price: the last Pinnacle match-winner snapshot before the series' scheduled start time.
  De-vigged proportionally (p_i = (1/o_i) / sum(1/o)).
- Matching: OddsPapi fixtures are matched to the Test 1 evaluation series by team names + date (+/- 1 day),
  with every match written to data/clean/cs03_oddspapi_targets.csv BEFORE odds are pulled.
- Order: fixtures matched -> odds pulled -> closing prices extracted and saved -> only then are M2 series
  probabilities computed. (Map-level M2 predictions already exist in test1_main_predictions.csv from Test 1;
  series probabilities and any model-vs-market comparison have not been computed.)
- Unchanged: same series set, same model, same 150-series minimum, same PASS rule (M2 log loss <= 1.02 x
  closing-line log loss). Secondary: series with no Pinnacle price are listed, not imputed.
