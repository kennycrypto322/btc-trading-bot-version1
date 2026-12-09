# BTCUSDT Phase 1 results

UTC coverage ends 2026-12-08. Both accounts began with $1,000. All dollar figures assume 1 USDT = 1 USD. The headline follows the version available at each quarterly selection, then uses the frozen selection throughout the holdout.

| Run | End equity ($) | Net ($) | Return | Max drawdown ($ / %) | Worst day ($) | Worst trade ($) | Trades | Win rate |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A | 808.24 | -191.76 | -19.18% | 209.40 / 20.94% | -25.64 | -14.63 | 72 | 33.3% |
| B | 808.24 | -191.76 | -19.18% | 209.40 / 20.94% | -25.64 | -14.63 | 72 | 33.3% |

Frozen candidate **A**. Forward paper policy **cash**. Run B passed 1/5 walk-forward gates and 1/4 final gates. Gate-by-gate results are in summary.json. A failed walk-forward gate precludes qualification.

On the perpetual contract, change/stay accuracy was 57.8% against 55.2% for persistence. Accuracy on the exact destination label was 53.4%. Adding forecasts to the current-regime strategy changed full-period net P&L by $0.00. Confidence sizing ended at $509.26 with a 49.52% drawdown. Early exits changed P&L by $-35.47 across 33 cuts on matched headline entries.

![Daily marked account equity](equity.png)

## Account details

### Run A

First eligible signal 2023-07-02T15:00Z. First fill 2023-07-02T15:01Z. Average win $8.51, average loss $-8.25. Fees $110.44, spread $22.09, modeled slippage $44.18, signed funding $-1.71 and proxy financing $0.00. Peak open trades 1. Maximum planned risk $15.00. Realized losses over $15 occurred 0 times. Ambiguous stop/target minutes 0. Worst UTC day 2023-08-07.

| Period | Beginning ($) | Ending ($) | Net ($) | Trades | Max drawdown |
| --- | --- | --- | --- | --- | --- |
| development | 1,000.00 | 1,000.00 | 0.00 | 0 | 0.00% |
| walk-forward | 1,000.00 | 808.24 | -191.76 | 72 | 20.94% |
| final | 808.24 | 808.24 | 0.00 | 0 | 0.00% |
| proxy | 1,000.00 | 1,000.00 | 0.00 | 0 | 0.00% |

| Year | Beginning ($) | Ending ($) | Net ($) | Trades | Max drawdown |
| --- | --- | --- | --- | --- | --- |
| 2019 | 1,000.00 | 1,000.00 | 0.00 | 0 | 0.00% |
| 2020 | 1,000.00 | 1,000.00 | 0.00 | 0 | 0.00% |
| 2021 | 1,000.00 | 1,000.00 | 0.00 | 0 | 0.00% |
| 2022 | 1,000.00 | 1,000.00 | 0.00 | 0 | 0.00% |
| 2023 | 1,000.00 | 808.24 | -191.76 | 72 | 20.94% |
| 2024 | 808.24 | 808.24 | 0.00 | 0 | 0.00% |
| 2025 | 808.24 | 808.24 | 0.00 | 0 | 0.00% |
| 2026 | 808.24 | 808.24 | 0.00 | 0 | 0.00% |

| Version | Full net ($) | Full drawdown | Walk-forward net ($) | Final net ($) | Final drawdown | Double-cost final net ($) |
| --- | --- | --- | --- | --- | --- | --- |
| A | -191.76 | 20.94% | -191.76 | 0.00 | 0.00% | 0.00 |
| B | -869.86 | 87.45% | -814.84 | -55.02 | 35.20% | -5.50 |
| C | -869.86 | 87.45% | -814.84 | -55.02 | 35.20% | -5.50 |
| D | -490.74 | 49.52% | -429.67 | -61.08 | 12.43% | -96.53 |

| Regime at entry | Trades | Net ($) | Predicted wins | Realized wins |
| --- | --- | --- | --- | --- |
| orderly uptrend | 4 | -5.22 | 43.9% | 50.0% |
| choppy uptrend | 19 | -101.39 | 43.9% | 21.1% |
| orderly downtrend | 1 | 0.92 | 43.9% | 100.0% |
| choppy downtrend | 2 | 1.70 | 43.9% | 50.0% |
| quiet consolidation | 35 | -57.15 | 43.9% | 37.1% |
| volatile sideways | 11 | -30.61 | 43.9% | 27.3% |

The BTC price-only benchmark ended at $13,235.78. The fully paid long, with modeled entry/exit costs and perpetual funding, ended at $3,707.59. This benchmark holds cash before the first available contract mark and pays the instrument-switch costs in Run A.

| Paired exits | Cuts | Improved / worsened | Losses reduced | Losing cuts that recovered to wins | Saved ($) | Sacrificed ($) | Net change ($) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| full | 33 | 15 / 18 | 14 | 5 | 87.33 | 122.80 | -35.47 |
| final | 0 | 0 / 0 | 0 | 0 | 0.00 | 0.00 | 0.00 |

### Run B

First eligible signal 2023-07-02T15:00Z. First fill 2023-07-02T15:01Z. Average win $8.51, average loss $-8.25. Fees $110.44, spread $22.09, modeled slippage $44.18, signed funding $-1.71 and proxy financing $0.00. Peak open trades 1. Maximum planned risk $15.00. Realized losses over $15 occurred 0 times. Ambiguous stop/target minutes 0. Worst UTC day 2023-08-07.

| Period | Beginning ($) | Ending ($) | Net ($) | Trades | Max drawdown |
| --- | --- | --- | --- | --- | --- |
| development | 1,000.00 | 1,000.00 | 0.00 | 0 | 0.00% |
| walk-forward | 1,000.00 | 808.24 | -191.76 | 72 | 20.94% |
| final | 808.24 | 808.24 | 0.00 | 0 | 0.00% |

| Year | Beginning ($) | Ending ($) | Net ($) | Trades | Max drawdown |
| --- | --- | --- | --- | --- | --- |
| 2019 | 1,000.00 | 1,000.00 | 0.00 | 0 | 0.00% |
| 2020 | 1,000.00 | 1,000.00 | 0.00 | 0 | 0.00% |
| 2021 | 1,000.00 | 1,000.00 | 0.00 | 0 | 0.00% |
| 2022 | 1,000.00 | 1,000.00 | 0.00 | 0 | 0.00% |
| 2023 | 1,000.00 | 808.24 | -191.76 | 72 | 20.94% |
| 2024 | 808.24 | 808.24 | 0.00 | 0 | 0.00% |
| 2025 | 808.24 | 808.24 | 0.00 | 0 | 0.00% |
| 2026 | 808.24 | 808.24 | 0.00 | 0 | 0.00% |

| Version | Full net ($) | Full drawdown | Walk-forward net ($) | Final net ($) | Final drawdown | Double-cost final net ($) |
| --- | --- | --- | --- | --- | --- | --- |
| A | -191.76 | 20.94% | -191.76 | 0.00 | 0.00% | 0.00 |
| B | -869.86 | 87.45% | -814.84 | -55.02 | 35.20% | -5.50 |
| C | -869.86 | 87.45% | -814.84 | -55.02 | 35.20% | -5.50 |
| D | -490.74 | 49.52% | -429.67 | -61.08 | 12.43% | -96.53 |

| Regime at entry | Trades | Net ($) | Predicted wins | Realized wins |
| --- | --- | --- | --- | --- |
| orderly uptrend | 4 | -5.22 | 43.9% | 50.0% |
| choppy uptrend | 19 | -101.39 | 43.9% | 21.1% |
| orderly downtrend | 1 | 0.92 | 43.9% | 100.0% |
| choppy downtrend | 2 | 1.70 | 43.9% | 50.0% |
| quiet consolidation | 35 | -57.15 | 43.9% | 37.1% |
| volatile sideways | 11 | -30.61 | 43.9% | 27.3% |

The BTC price-only benchmark ended at $4,730.65. The fully paid long, with modeled entry/exit costs and perpetual funding, ended at $1,328.59. This benchmark holds cash before the first available contract mark and pays the instrument-switch costs in Run A.

| Paired exits | Cuts | Improved / worsened | Losses reduced | Losing cuts that recovered to wins | Saved ($) | Sacrificed ($) | Net change ($) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| full | 33 | 15 / 18 | 14 | 5 | 87.33 | 122.80 | -35.47 |
| final | 0 | 0 / 0 | 0 | 0 | 0.00 | 0.00 | 0.00 |

## Forecasts and calibration

| Run | Period | Scored | Forecast accuracy | Persistence | Brier / persistence | False alarms | Missed / actual changes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A | full | 68675 | 53.8% | 55.4% | 0.614 / 0.891 | 3912 | 24945 / 30600 |
| A | final | 16964 | 54.6% | 54.1% | 0.615 / 0.919 | 708 | 6429 / 7791 |
| B | full | 63375 | 53.4% | 55.2% | 0.617 / 0.896 | 3810 | 22957 / 28385 |
| B | final | 16964 | 54.6% | 54.1% | 0.615 / 0.919 | 708 | 6429 / 7791 |

The multiclass Brier score is the summed squared probability error. Lower is better. Accuracy credits the most probable endpoint. The persistence baseline always predicts the current label. forecasts.csv gives false alarms and misses for every starting regime.

| Run | Period | Change / stay accuracy | Always stay | Transition Brier / persistence |
| --- | --- | --- | --- | --- |
| A | full | 58.0% | 55.4% | 0.248 / 0.446 |
| A | final | 57.9% | 54.1% | 0.243 / 0.459 |
| B | full | 57.8% | 55.2% | 0.248 / 0.448 |
| B | final | 57.9% | 54.1% | 0.243 / 0.459 |

Change/stay accuracy credits a correct call that the regime will change, even when the predicted destination is wrong. Transition Brier uses one minus the probability assigned to the current label.

Full-history results include model warm-up. A quarterly forecast with zero previous regime observations assigns all six endpoints equal probability. Its deterministic tie break picks the first label. The walk-forward and final rows in forecasts.csv isolate periods with contract training history.

| Run | Confidence | Trades | Predicted wins | Realized wins | 95% Wilson interval |
| --- | --- | --- | --- | --- | --- |
| A | 0–35% | 0 | — | — | — |
| A | 35–45% | 72 | 43.9% | 33.3% | 23.5% to 44.8% |
| A | 45–55% | 0 | — | — | — |
| A | 55–65% | 0 | — | — | — |
| A | 65–100% | 0 | — | — | — |
| B | 0–35% | 0 | — | — | — |
| B | 35–45% | 72 | 43.9% | 33.3% | 23.5% to 44.8% |
| B | 45–55% | 0 | — | — | — |
| B | 55–65% | 0 | — | — | — |
| B | 65–100% | 0 | — | — | — |

Intervals describe the sample of closed trades. Serial dependence can make these intervals too narrow.

## Dated regime examples

Each row uses the completed hourly bar ending at the stated UTC time. Within each directional pair the 24-hour return is similar. Efficiency measures how directly the price moved. Within the sideways pair, compare six-hour and 168-hour volatility.

| UTC | Regime | 24h log return | Efficiency | 6h RMS | 168h RMS |
| --- | --- | --- | --- | --- | --- |
| 2023-01-02T08:00Z | orderly uptrend | 1.2% | 0.433 | 0.3% | 0.2% |
| 2021-04-09T22:00Z | choppy uptrend | 1.2% | 0.180 | 0.2% | 0.5% |
| 2022-12-04T00:00Z | orderly downtrend | -1.2% | 0.514 | 0.1% | 0.4% |
| 2024-02-05T02:00Z | choppy downtrend | -1.2% | 0.226 | 0.4% | 0.4% |
| 2021-09-05T09:00Z | quiet consolidation | 0.1% | 0.012 | 0.5% | 0.6% |
| 2021-03-11T16:00Z | volatile sideways | 0.1% | 0.006 | 1.1% | 0.8% |

## Reading the evidence

accounts.csv and years.csv contain all costs, extrema, win/loss sizes and drawdowns for each account. regimes.csv, families.csv and confidence.csv detail net performance and calibration. trials.csv includes every attempted setup and its preceding validation count, score and selection. setup-estimates.csv gives training-sample win probability, winner and nonwinner returns and net expectancy for every family and width under its actual bracket and expiry. The selection files list the version chosen using earlier results. Each overruns CSV lists every headline trade whose realized loss exceeded $15.

Marked equity uses each available minute close while a position is open and booked net proceeds at exit. Known study, instrument and final-test boundaries flatten positions. Positions spanning a data outage remain exposed until the next observation. Binance’s contract trade history starts at 2019-09-08T17:57Z and one-minute marks start at 2019-12-23T11:58Z. Source gaps and checksum evidence are in the data manifest. Borrowing, spread, slippage, fee tiers, maintenance and order constraints are simulation assumptions. No historical order-book queue or exchange fill is observed.

Local detailed outputs are in `outputs/phase1-bbf670646f50/`. Run-A and Run-B headline trade CSVs include every fill and matched early-exit P&L. The compressed decisions and forecast files retain per-decision history. The audit report traces raw source candles and reconciles the accounts.
