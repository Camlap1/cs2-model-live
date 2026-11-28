# Pre-registration: CS04 (CS03 rating + positive-EV rule, paper-traded at Thunderpick) 
Drafted 2026-11-28. LOCKED 2026-11-28 (approved by Cameron). Forward test starts with series on/after 2026-11-29.
Paper money only. No real bets during CS04.

## 1. The idea in one sentence
Betting the CS03 round-share model's side whenever its probability gives 5%+ expected value at Thunderpick's
pre-match price makes money over a long, forward-only sample.

## 2. Why it might work / why it might not
- For: CS03 matched Pinnacle's closing line on 511 series (log loss 0.590 vs 0.592) and a model + close blend beat
  both, so the model carries information the market doesn't fully price. Thunderpick is a softer book than Pinnacle.
- Against: matching the sharpest close is not beating a book's vig. Thunderpick's margin is larger than Pinnacle's
  (~5%), prices move before the start, and the backtest's gap-betting ROIs were exploratory and in-sample.

## 3. Prices and timing
- Price: Thunderpick decimal match-winner odds from the bo3.gg public API (bet_updates), snapshotted every 30 min.
- Bet price = the last snapshot taken before the scheduled start. No snapshot within 3 hours of the start -> no bet.
- Forward only: series scheduled to start on/after 2026-11-29 00:00 UTC.

## 4. Eligible series
bo3.gg tier S or A; Bo1, Bo3 or Bo5; both Thunderpick prices present; both teams with >= 15 rated maps in the
previous 120 days (the CS03 evaluation rule).

## 5. Model (CS03 M2, frozen)
- Ratings: least squares on round-share log-odds, recency half-life 75 days, online x0.8, weight x rounds/24,
  ridge lambda 1, roster rule (3 of 5 players; returning lineups rejoin their old identity). Refit every Monday
  00:00 UTC on all maps from 2025-09-01 up to that time (bo3.gg universe as in CS03, rebuilt each Monday).
- Map P = 1/(1+e^(-k (rA - rB))), k fit by maximum likelihood on the previous 120 days at each refit.
- Series P: Bo1 q; Bo3 q^2 (3 - 2q); Bo5 q^3 (1 + 3(1-q) + 6(1-q)^2).
- Known difference from the CS03 backtest: a team's identity for an upcoming match is its current identity
  (lineup known from its last map), because bo3.gg lineups appear only after maps are played.

## 6. Betting rule
EV(side) = P(side) x Thunderpick odds(side). Bet the side with the higher EV if it is > 1.05. Flat 1 unit.
At most one bet per series. Void if the series is cancelled, forfeited or awarded as a walkover.

## 7. Primary test and decision rules
ROI at the recorded Thunderpick prices over the first 300 bets (units won / units staked).
95% CI by bootstrap over bets, 5,000 resamples, seed 2026.
- PASS: CI lower bound > 0 -> real money can be considered (a separate decision, small stakes first).
- FAIL: ROI <= 0 -> stop; CS03 stays a modelling tool (kill props, map work), not a moneyline bet.
- AMBIGUOUS: ROI > 0 but CI includes 0 -> continue to 600 bets and apply the same rules once more; still
  ambiguous at 600 -> FAIL for betting purposes.
- Early stop (futility): at 150 bets, stop as FAIL if ROI <= -10%.
- Time cap: 2027-08-31. Whatever count is reached is judged by the rules above (PASS needs CI lower bound > 0).
Expected pace (rough): ~65 eligible tier S/A series a month in season; at Pinnacle close 47% passed the EV rule
in the backtest, likely fewer at Thunderpick -> roughly 20-30 bets a month, so 300 bets takes ~10-15 months.

## 8. Secondary (reported, never decide)
- Closing line value vs Pinnacle (OddsPapi historical close, de-vigged): average (model-side Pinnacle close
  probability - implied probability of the Thunderpick price we took).
- ROI and CLV by tier (S/A), format (Bo1/Bo3/Bo5), favourite vs underdog, EV bucket (1.05-1.10, 1.10-1.20, 1.20+).
- Log loss of the model vs Thunderpick's de-vigged price on all eligible series (bet or not).
- How often the bet price moved against us by the start (last snapshot vs earlier snapshots).

## 9. What happens after each outcome
PASS -> small real stakes at the best available legal price, reviewed after 100 real bets. FAIL -> stop CS04.
AMBIGUOUS -> continue as in section 7.

## 10. Where it runs
GitHub Actions in a private repository (same pattern as H04's cbb-model-live): every 30 minutes snapshot prices and
place paper bets; Monday refit; grade results; ledger committed to the repo. A Claude scheduled task refreshes a
CS04 dashboard from the repo daily. Code, ledger and this file are mirrored to ~/Documents/cs2-model.
