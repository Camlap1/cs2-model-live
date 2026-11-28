# CS03 result: Test 1 (round-share rating vs map Elo)
Run once on 2026-11-27 on the main period (2026-01-01 to 2026-08-26), per preregistration.md (locked 2026-11-27).

**Verdict: PASS** - d = LL(M0) - LL(M2) = 0.0299, 95% CI [0.0193, 0.0417] (needed d >= 0.005 and CI lower bound > 0).

| Model | Map log loss | Brier |
| --- | --- | --- |
| Coin flip | 0.6931 | 0.2500 |
| M0 map Elo (CS01 style) | 0.6753 | 0.2411 |
| M1 Phase 1 (map W/L, recency, ridge) | 0.6629 | 0.2353 |
| M2 Phase 2 (round share) - primary | 0.6454 | 0.2272 |

Evaluation set: 1,663 tier S/A maps in 725 series, both teams with 15+ rated maps in the previous 120 days.
Each step helps: recency + ridge (M0 -> M1) +0.012, round share (M1 -> M2) +0.018.

Secondary (never decide):
- Consistent: d = 0.031 (Q1), 0.034 (Q2), 0.017 (Q3 to Aug 26); online 0.039, LAN 0.027; tier A 0.035, tier S 0.027.
- Round margin: corr(M2 rating gap, actual round margin) = 0.32.
- Calibration is decent in the middle; the top decile is overconfident (predicted 81%, actual 77%) and the
  second decile underconfident (36% vs 42%). k is fit in-sample at each refit (median 3.87).
- Pilot period (Aug 27 - Nov 25 2026, debug only, does not count) showed no edge: d = -0.002, CI [-0.018, 0.013].
  Not part of the verdict, but a caution: the edge may be weaker in the most recent months.

Bug fix before the main run (pilot, mechanical): one-map bad lineups in the source created false roster
resets; a lineup that matches an earlier identity of the same team now returns to it. Logged in decisions.md.

## Test 2 (market) - 2026-11-27: INSUFFICIENT SAMPLE, no verdict
OddsPortal closing odds (the pre-registered source) exist for only ~16-20 main-period series (IEM Cologne Major 9/48,
Esports World Cup 6/25, BLAST Rivals Spring 1; IEM Atlanta, IEM Rio, PGL Astana, XSE Pro League, PGL Cluj-Napoca: 0).
The pre-registered minimum is 150, so Test 2 is exploratory only; with this few series it was not computed.
OddsPortal coverage is complete from about Sep 2026, so a forward market test is feasible (needs its own pre-registration).
No money: the model has not been compared with the market.

## Test 2 (market), Amendment 1 source - 2026-11-28: PASS
Pinnacle closing match-winner prices from OddsPapi (last quote before scheduled start, median 2 min before;
de-vigged; median overround 1.048). 667 of 725 series matched to fixtures; 511 had a pre-start Pinnacle price
(143 no history, 13 no pre-start price; listed in data/clean/cs03_pinnacle_missing.csv). Spot checks vs OddsPortal
averages agree (e.g. FURIA-Falcons 2.27/1.65 vs 2.35/1.55).

**Verdict: PASS** - series log loss M2 0.5899 vs Pinnacle close 0.5922; ratio 0.996 (needed <= 1.02),
bootstrap 95% CI [0.962, 1.031]. In plain terms: the model is about as accurate as Pinnacle's closing line.

Secondary (never decide):
- Brier: model 0.2034, close 0.2037. A 50/50 blend of model and close scores 0.5842, better than either alone,
  so the model carries information the closing line doesn't fully contain.
- Model vs close by quarter: Q1 0.624 vs 0.639 (model better), Q2 0.575 vs 0.568 (close better), Q3 0.542 vs 0.548.
  Bo3 0.592 vs 0.592 (tie); Bo1 (49) and Bo5 (11) favour the model but are small.
- Leakage checks: every series' probability comes from a fit made before its week started; no in-series updating.
- The model is more confident than the close in 68% of series.
- EXPLORATORY only (several thresholds tried, not pre-registered, closing odds not bettable in practice):
  flat 1u at closing odds when model - close >= 0.05: 275 bets, ROI +5.6%; >= 0.10: 115 bets, +18.5%;
  >= 0.15: 34 bets, +48.1%. These are hypotheses for a forward test, not results.

Next: any betting rule needs its own pre-registration and a forward paper test at prices you can actually get.
