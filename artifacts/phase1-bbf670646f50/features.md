# Frozen Phase 1 features and decision record

Study `phase1-bbf670646f50` uses UTC minutes. A row indexed by decision time T contains candles from [T − 60 minutes, T). Historical entries can first fill at the open of T + 1 minute. Paper decisions and contingent exits use the same functions. The frozen artifact records the exact engine fingerprint and code revision. [Frozen model](freeze.json) · [Field calculations](../../trader/features.py) · [Decision function](../../trader/models.py)

| Field | Calculation and units |
|---|---|
| Bar | First open, maximum high, minimum low, last close, summed BTC volume, summed taker-buy BTC and summed trade count. The decision grid retains missing intervals. A complete bar requires every constituent minute. |
| Returns | Natural log of current close divided by previous close. Three-bar and 24-bar returns sum those one-bar returns. |
| Efficiency | Absolute 24-bar net return divided by the sum of the 24 absolute returns. A zero-length path has zero efficiency. |
| Volatility | Square root of the mean squared one-bar return over the last 6 or 168 bars. The classifier requires a full 168-return window. |
| ATR | Fourteen-bar arithmetic mean of the largest of high minus low, absolute high minus previous close, and absolute low minus previous close. Units are USDT per BTC. |
| Taker-buy share | Taker-buy BTC divided by total BTC. A zero-volume bar gets the neutral share of 0.5. |
| Breakout | Compare the closing price with the high and low of the preceding twelve bars. |
| Reversion | Latest close minus its 24-bar mean, divided by the 24-bar population standard deviation. Strict thresholds are +1.2 and −1.2. |
| Pressure | Taker-buy share above 0.55 or below 0.45, agreeing with the sign of the three-bar return, with trade count above its previous 24-bar mean. |
| Pullback | A one-bar move opposite to the 24-bar move signals a trade in the 24-bar direction. |

At efficiency ≥ 0.18 the sign of the 24-bar move gives the trend direction. Efficiency ≥ 0.42 gives an orderly trend. At lower efficiencies the sideways label is volatile when six-bar RMS exceeds 168-bar RMS. The six probabilities in the artifact are ordered as orderly up, choppy up, orderly down, choppy down, quiet consolidation and volatile sideways.

The forecaster counts actual four-hour endpoint labels for the current regime and a four-state combination of three-bar direction and taker-buy share. It adds 24 pseudo-observations distributed by the starting regime’s historical endpoint frequencies. Those parent frequencies use one pseudocount per endpoint. A change call occurs when the most probable endpoint differs from the current label. Version C groups the six probabilities into three directional totals and uses the largest total as a setup-model input.

For each trade setup the outcome is net P&L per BTC divided by the raw entry reference price. Winners have positive net return. The win probability and average winner and nonwinner returns come from past resolved examples. Conditional outcome counts and sums shrink toward the setup-wide estimates. The ledger reports positive loss magnitudes in `avg_loss_return`. Fees, spread, impact, actual funding and proxy financing enter the net outcomes once. The separate continuation estimate is the expected incremental net return of holding the original bracket compared with closing on the next executable open.

The quarter's trade model trains on up to 730 days ending before the 90-day validation segment. The last outcome and holding window must both clear the next boundary. The regime forecaster fits on available endpoint pairs before the start of that validation segment. Probabilities used to train trading contexts come from forecasts generated at their historical quarterly cutoffs. The January 2025 freeze holds all model tables constant through the final period and in the paper account. [Registered settings](../../config/phase1.json) · [Quarterly trial records](../../reports/phase1-bbf670646f50/trials.csv)
