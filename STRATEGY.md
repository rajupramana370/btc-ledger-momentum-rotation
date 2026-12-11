# Strategy — 12h momentum rotation behind a 24h trend gate

## The problem the score sets

The score is `final BTC × (1 − worst drawdown)` over 288 fifteen-minute
candles of ETH, SOL and RAY quoted in BTC, starting from 1 BTC of paper
money, with a 0.3% fee on every fill and a 20% minimum trade size. That
formula punishes two things at once: finishing poor, and ever having been
deep underwater on the way. A bot that churns on every candle pays the
fee hundreds of times and manufactures drawdown; the kit's own candle
momentum baseline, replayed on the practice window (1–4 Dec), finishes
near 0.79 BTC with a 21% worst drawdown — a score around 0.62. Cash, by
contrast, scores exactly 1.0 but is ineligible without one filled trade.
So the bar to beat is not "trade a lot", it is "only be invested when the
evidence for an uptrend against BTC is strong, and get out when it fades".

## The rule

- **Two-hourly re-rank.** Every 8 steps, rank ETH/SOL/RAY by 12-hour
  (48-candle) momentum of the BTC-quoted close.
- **Eligibility gate.** An asset qualifies only if its 12-hour momentum is
  above **+2%** *and* its close is above its **24-hour (96-candle) EMA**.
  The momentum term demands sustained thrust against BTC; the EMA term
  demands that the thrust agrees with the day-long trend. Either alone
  whipsaws; together, at these slow horizons, they kept the
  practice-window trade count to 5 fills.
- **One position, strongest asset.** Hold at most one asset — the
  strongest qualifier — sized up to the full BTC balance. Concentration
  is deliberate: with a drawdown-multiplied score, spreading across three
  correlated alts mostly diversifies the upside while keeping the
  downside, and the gate already decides *whether* to be invested at all.
- **Switch hysteresis.** A challenger must beat the held asset's momentum
  by **0.2 percentage points** to force a rotation, so near-ties do not
  burn two 0.3% fees for noise. The ranking is computed once per check
  step, on its first line, so the target cannot flip mid-step as the
  three closes arrive one at a time.
- **Exit on gate failure.** At a re-rank, if the held asset no longer
  qualifies (momentum faded or price fell through the EMA), sell it
  entirely and return to cash until something qualifies again.
- **Cash-aware sizing.** Buys are sized from the tracked BTC balance,
  reserving the spend of any buy still waiting to fill, so a buy is never
  rejected for insufficient BTC while a switch sell is still pending;
  rotations sell first and buy once the proceeds have landed.
- **Drawdown guard.** If equity ever falls **8%** under its peak, exit
  whatever is held and stay out for 8 hours. The score multiplies by
  (1 − worst drawdown), so a deep slide is doubly expensive; the guard
  caps how much of it one misread regime can cause. It never tripped on
  the practice window (worst drawdown 3.4%) — it is insurance, not signal.
- **Eligibility fallback.** If nothing has traded by step 264, buy 20% of
  the strongest asset once, guaranteeing the one-filled-trade bar even in
  a flat or falling window where the gate never opens.

## Why these parameters

They were chosen on the kit's practice window by testing the actual bot
end-to-end, and the lesson of that testing was that fast signals are
fragile: 3-hour momentum gates that looked excellent in a frictionless
simulation churned once real fill timing (next-open fills, one line per
asset per step) was applied, scoring 0.87–0.95. Slowing down fixed it —
12-hour momentum above +2% with the 24-hour EMA was stable across
neighbouring parameter values (lookbacks 32–64, thresholds 1.5–3% all
scored 0.97–1.02) instead of being a single lucky point. On the full
practice window the shipped rule finishes around 1.06 BTC with a worst
drawdown near 3.4% (score ≈ 1.02, 5 fills), versus ≈ 0.62 for the
candle-momentum baseline. That window had every alt beating BTC by
7–10%, which the final window is under no obligation to repeat; the
gate's job is precisely the opposite regime — when alts bleed against
BTC it sits in cash and protects the drawdown term, accepting a score
near 1.0 instead of gambling it. The first possible entry is after the
24-hour EMA warms up, leaving 48 hours of the 72-hour window to trade;
that patience is the point.

## Determinism and bookkeeping

The bot tracks cash and quantities in float BTC terms purely to size
orders and detect holdings; decisions are a deterministic function of the
candles seen, with no randomness, no clock and no network, so the two
graded runs produce identical action logs. Malformed lines are answered
with a hold to stay in lockstep.
