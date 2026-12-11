# CS04 Amendment 1: closing-EV futility stop
Drafted and LOCKED 2026-12-11 (approved by Cameron). Adds a stop rule; changes nothing else in preregistration.md.

## Why
ROI is a very noisy judge of a betting rule: one bet's profit has an SD of about 0.79 units, so 300 bets are needed
before ROI says much. Checking each bet's price against Pinnacle's closing line is about 11 times less noisy
(SD about 0.07 per bet), because it measures whether we got a good price, not whether the coin landed.

## Disclosure
Drafted after seeing CS04's first 18 bets, whose CLV was negative on 16 of them (dashboard average -3.2%), and after
E1/E2 showed CS03 not beating Pinnacle's close. The rule below can only stop CS04 as a FAIL. It can never create or
speed up a PASS, so seeing the early numbers cannot bias it toward a false PASS.

## Measure
**Closing EV** of a bet = (Pinnacle de-vigged closing probability of the side we bet) x (Thunderpick decimal odds we
took) - 1. This is the bet's expected profit per unit if Pinnacle's close is the fair price. It uses close_p_bet,
which CS04's daily clv step already records.
Bets without a Pinnacle close are left out of this measure (they still count for ROI).

## Rule
- Checkpoints: when 50 bets have a closing EV, then every 25 more (75, 100, ...) up to 300.
- At each checkpoint: mean closing EV with a 95% bootstrap CI over bets (5,000 resamples, seed 2026).
- **STOP as FAIL (futility)** if the CI upper bound is below 0. That means we are confident the bets are worse than
  the sharp closing price, after Thunderpick's margin.
- Otherwise continue. The existing rules still apply unchanged: ROI futility stop at 150 bets (ROI <= -10%), the
  300-bet ROI verdict, the 600-bet extension, the 2027-08-31 cap.
- Looking up to 11 times only raises the chance of wrongly stopping a rule that really is break-even or better. With
  a 95% upper bound, a rule with true closing EV of 0 is stopped by mistake well under 10% of the time.

## Where it stands now (for information; no checkpoint reached)
18 bets with a close: mean closing EV -6.4%, 95% CI [-9.5%, -3.4%]. If the next 32 bets look like these, the
50-bet checkpoint (likely late December or January at the current pace) would stop CS04 as a FAIL.

## Implementation (after locking)
code/cs04.py: dash() adds closing-EV n, mean and CI to summary.json, and sends an ntfy alert when a checkpoint is
reached saying CONTINUE or STOP. A STOP is confirmed by Cameron and logged in decisions.md before the workflow is
switched off.
