# Phase 1 audit

All 15 automated cases passed. Reconstructing 109 monthly chunks from the original Binance archives and REST pages reproduced every stored minute hash. Verified 7,940 funding events. Each of the 20 independent base, stress and headline account ledgers reconciled to cash and final marked equity. Largest absolute difference $2.27e-13.

## Risk and execution

The maximum observed slot count was 1. The largest committed planned loss was $14.999951. Across all account ledgers there were 12 realized losses exceeding their individual planned estimate and 0 exceeding the fixed $15 ceiling. Account copies of the same market event are counted separately. risk-overruns.csv identifies each instance and cause. reconciliation.csv reports each account individually. For every trade, the audit recomputed signed funding from crossed settlements and the UTC daily risk allowance from the preceding marked equity.

The largest excess over an individual estimate was $0.0221, on 2020-09-02T10:28Z in Run A, version B. The realized loss was $14.9615 against $14.9395 planned. Settled funding exceeded entry allowance.

Tests cover both requested sizing examples, funding signs and entry-boundary settlement, gapped and ambiguous stops, target and expiry ordering, liquidation against mark prices, competing setups, single-fill enforcement, rejected scale-ins, risk and margin limits, purging, future-data mutation, and durable paper restarts with simultaneous pollers.

## Raw trade traces

The same positions occurred in both headline accounts. Each trace rebuilds the hourly signal, ATR stop and model prediction from source minutes. An independent minute-by-minute calculation checks the first executable exit, settlement, fees and net P&L.

| Run | Trace | Entry UTC | BTC | Raw entry → fill | Raw exit → fill | Exit | Gross ($) | Spread + impact ($) | Fees ($) | Funding ($) | Net ($) | Equity ($) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A | winner | 2023-07-05T15:01Z | 0.047 | 30,407.10 → 30,416.22 | 30,478.50 → 30,469.36 | expiry | 3.36 | 0.86 | 1.43 | -0.14 | 0.92 | 966.39 |
| A | loser | 2023-07-02T15:01Z | 0.065 | 30,599.10 → 30,608.28 | 30,442.66 → 30,433.52 | stop | -10.17 | 1.19 | 1.98 | 0.00 | -13.34 | 986.66 |
| A | worst loss | 2023-07-06T09:01Z | 0.028 | 31,471.90 → 31,481.34 | 30,999.20 → 30,989.90 | stop | -13.24 | 0.52 | 0.87 | 0.00 | -14.63 | 967.03 |
| B | winner | 2023-07-05T15:01Z | 0.047 | 30,407.10 → 30,416.22 | 30,478.50 → 30,469.36 | expiry | 3.36 | 0.86 | 1.43 | -0.14 | 0.92 | 966.39 |
| B | loser | 2023-07-02T15:01Z | 0.065 | 30,599.10 → 30,608.28 | 30,442.66 → 30,433.52 | stop | -10.17 | 1.19 | 1.98 | 0.00 | -13.34 | 986.66 |
| B | worst loss | 2023-07-06T09:01Z | 0.028 | 31,471.90 → 31,481.34 | 30,999.20 → 30,989.90 | stop | -13.24 | 0.52 | 0.87 | 0.00 | -14.63 | 967.03 |

audit.json includes the source URLs, signal close, stop, target, settlement marks, exit candle OHLC and unrounded arithmetic. Multiplying all later prices in each traced window by 1.37 left the earlier features, fitted forecast and entry decision unchanged. The recorded quarterly version choices also reproduced using only the equity prefix available at each cutoff.

## Scope of verification

Historical minutes establish trigger ranges but cannot establish tick order inside a minute. The conservative ordering rule was tested on controlled candles. Fill prices, bid-ask spread, impact and liquidation costs are modeled. Forward live fills and the profitability of the frozen candidate in the final period remain unobserved because the candidate generated no final trades. The original pre-holdout registration is retained alongside the frozen artifact. A serialization fix compared every model value, gate and selected version to that registration before releasing the final-period calculation.
