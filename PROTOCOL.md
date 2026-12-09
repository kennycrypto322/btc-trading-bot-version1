# Phase 1 registered experiment · version 1

Freeze this protocol before the first strategy search. All times are UTC. The revised fee schedule of an exchange or the speed of a computer does not change these assumptions. The eight deterministic trials have seed 314159. No random search or extension is allowed.

## Calendar and eligibility

Run A starts with $1,000 on 2019-01-01. Use Binance spot minutes from 2018 for earlier evidence, then close the proxy at the last proxy minute and switch to the contract with the same equity. Run B starts independently with $1,000 at the first verified perpetual trade minute. Only contract history trains contract decisions. Require a previous mark for a contract entry. Outages and the initial absence of mark history are recorded. Model hypothetical spot longs and shorts as linear claims with up to 2× exposure, 10 bp taker fees per leg and 8% simple annual financing on all notional while held. Proxy funding is zero.

Development ends 2019-12-31. Walk-forward runs 2020-01-01 through 2024-12-31. The final period begins 2025-01-01 and ends at the pinned completed day. At UTC calendar-quarter boundaries fit each market independently on up to 730 prior days, holding the last 90 days apart for variant selection. Purge the full maximum holding or forecast window plus the execution delay at each boundary. Historical forecast covariates come from earlier quarterly models. The final model, setup choices and version are frozen before final-period outcomes are evaluated. Historical equity carries across quarters, years and phases.

## Features, setups and forecasts

Aggregate only complete decision bars. Use log close returns. Over 24 bars calculate net log return, path length (sum of absolute log returns), and efficiency |net|/path. A signed move with efficiency at least 0.18 is a trend. Efficiency at least 0.42 makes it orderly, otherwise choppy. In a sideways regime, classify recent six-bar RMS return above its trailing 168-bar RMS as volatile, otherwise quiet. A classification needs the entire history. Regime examples and features use the configured bar interval.

Forecast six endpoint probabilities from frequencies conditioned on the current label, sign of the last three-bar return, and whether taker-buy share exceeds 50%. Shrink toward the transition distribution for the current label, with unit pseudocounts. Persistence predicts a point mass on the current label. Score argmax accuracy, multiclass Brier score, false alarms and misses. The transition decision uses the winning endpoint label. Score only exact horizon pairs on an uninterrupted bar timeline.

Each family has two structural stop widths, 1.25 and 2.0 trailing 14-bar ATR. The target is 1.6 initial stop distances. Place levels around the completed signal close before sizing. Up/down rules are symmetric.

| Family | Entry premise and signed direction |
|---|---|
| Pullback | Follow the sign of the 24-bar return when the last bar moves against it. |
| Breakout | Follow a close beyond the previous twelve bars' high or low. |
| Reversion | Fade a close at least 1.2 trailing 24-bar standard deviations from its mean. |
| Pressure | Follow taker imbalance beyond 55/45% when the three-bar return agrees and trade count exceeds its prior 24-bar mean. |

For each family, keep the width with the best mean net unit return among the preceding validation signals with at least eight resolved observations. Break ties by trial order. Training requires 30 resolved samples per setup. Estimate win probability and conditional gain/loss from past net outcomes, shrinking conditional cell counts and payoff sums toward their setup-wide distribution with 24 pseudo-observations. A conditions on side, B adds present regime, C adds the forecast's directional vote (up, down or sideways), D uses C's estimates with a confidence risk budget of $15 × clip((p−0.35)/0.30, 0.25, 1). Admit only positive estimated expectancy. Among simultaneous signals choose the highest expected net return per unit stop risk, breaking ties by trial order.

## Accounts and execution

The minute after a decision's boundary is the scheduled market entry. A one-minute delay allows a live process to reserve the slot. Discard a missed entry. Reject an opening price outside the original bracket. An entry fills once or is canceled. Scale-ins and partial fills are unsupported. Stop and target triggers use traded-price minutes. Gapped stops use the worse opening price. Targets receive at most the limit level, then incur the same modeled exit friction as market exits. Stop wins a within-minute tie. A maintenance breach on the adverse mark extreme has priority. Account for both legs' fees, 1 bp half-spread and 2 bp impact per leg. Futures taker fee is 5 bp per leg. Double the fees and impact for stress. Use the reference open for a timed exit after four hours. Truncate only at known study or instrument boundaries. Across data gaps, an existing bracket remains active until the next observation.

Round down in 0.001 BTC steps, require 0.001 BTC and $100 minimum, and cap exposure at $2,000 and 2× equity with room for entry fees. Assume cross maintenance of 0.5% of mark notional plus 0.5% liquidation fee. Model settlements at their minute boundary, before entries and exits, on positions already open. Positive funding debits longs. Use the official settlement mark where supplied, otherwise the official one-minute mark open. Size with at least 3 bp per possible eight-hour settlement or the latest absolute known funding rate, whichever is larger. Deduct financing only when incurred. Limit new planned risk to remaining room above the UTC day-opening equity less $45. Actual gaps can exceed either limit.

## Selection and qualification

Give A/B/C/D independent continuous accounts per run. The headline uses A initially, then at each quarter chooses a version from prior completed out-of-sample account results. Rank by cumulative net profit less 0.75 times the maximum dollar drawdown. Prefer the simplest version within $5 of the best score. At the final boundary use Run B walk-forward evidence, prioritizing versions passing all development gates. Evaluate the selected challenger once even if none passes. Attribute earlier profits only to choices actually available then.

Run B qualification requires 100 walk-forward trades, positive net profit after removing the five largest winners, positive stressed net, at least three profitable walk-forward years, and maximum marked drawdown at most 25%. Final confirmation requires 30 trades, positive net after removing five winners, positive stressed net and at most 25% drawdown. Deploy cash if the frozen selection fails either gate. The long-only benchmark invests once, unlevered, in comparable BTC prices, with modeled transaction costs and contract funding where applicable.

Match each selected trade against its original bracket and expiry. At subsequent completed decision bars, train a continuation table on previous surviving examples, grouped by whether the trade is underwater, signed last-bar momentum and remaining holding time. Cut on negative expected incremental net value versus closing at the next executable open, with at least 30 prior examples. Keep the original entries and quantities and reserve each original slot for this paired attribution. Early exits are an experiment separate from the qualification decision.
