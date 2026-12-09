# BTC trading research glossary

## Prices and accounts

**Perpetual** means a futures contract without an expiry. BTCUSDT quotes one bitcoin in USDT. Reporting values one USDT at one US dollar.

**Proxy** means a substitute price series. Before the contract existed, Run A uses spot BTCUSDT to price a hypothetical financed trade.

**Notional** is BTC quantity times entry price. Buying 0.02 BTC at $50,000 gives $1,000 of exposure.

**Equity** is account cash plus open profit or loss. **Effective leverage** is entry notional divided by equity immediately before entry. Exposure of $1,500 against $1,000 of equity is 1.5× leverage.

**Margin** is the collateral supporting exposure. **Liquidation** is a forced exit when marked equity reaches the assumed maintenance requirement.

**Mark price** is Binance's reference valuation for the contract. The last traded price can differ from it. **Funding** is the signed cash transfer at a perpetual settlement. A positive rate charges a long and credits a short.

**Slippage** is the difference between the reference execution price and the modeled fill. A **spread** is the gap between bid and ask. This study charges half the assumed spread on each market fill.

## Evidence and decisions

**Regime** is one of six observable labels describing the direction, efficiency and volatility of the recent BTC price path. The formula is in PROTOCOL.md.

**Transition** means the label at the end of the forecast horizon differs from the label at the decision. An intervening change that reverses by the horizon counts as persistence.

**Confidence** is the estimated probability that a setup will earn positive net P&L under its specified exit policy. The six regime probabilities instead predict market conditions.

**Expectancy** is expected net return per unit of entry exposure. With a 50% chance of gaining 2% and a 50% chance of losing 1%, expectancy is 0.5%.

**Out-of-sample** means a prediction or trade evaluated on observations later than the evidence used to fit and select its rules. **Purging** removes overlapping outcome windows before a split. **Walk-forward** testing repeats fitting on past evidence and trading on the following period.

**Persistence** forecasts that the current regime will still apply at the horizon. A **false alarm** predicts a change that fails to happen. A **miss** is an actual transition forecast as persistence.

**Basis point (bp)** means 0.01% of notional. **ATR** is the average true range, including gaps from the preceding close.

**Calibration** compares predicted win probabilities to observed win rates. A 60% band is well calibrated if about 60 in 100 comparable trades win. A **Wilson interval** gives a range of plausible win rates from a finite count of winners and trades.

**Brier score** measures probability error. For the six regimes, sum the squared differences between each probability and its observed 0 or 1 outcome, then average across forecasts. A perfect forecast scores zero.

**Efficiency** is the absolute 24-bar log price move divided by the sum of the absolute one-bar log moves. A straight path scores one. **RMS volatility** is the square root of the mean squared log return over the stated window.

**Taker-buy share** is the volume of BTC bought by traders crossing the spread divided by total traded BTC volume. A share of 0.55 means buyers initiated 55% of the volume.

**Holdout** is the reserved final chronological **out-of-sample** period. **Ablation** compares versions differing by a single modeling feature. A **paired exit** applies a different exit to the same entry and BTC quantity.

## Loss and execution

**Invalidation** is the price or condition at which the setup's premise fails. A **protective stop** instructs the simulator to exit at that level or the first available price beyond it.

**Planned risk** is the entry-time dollar estimate of loss at the stop, including adverse execution, fees and an allowance for financing. One entire trade gets at most $15.

**Realized loss** is the negative net result actually booked on close, including fees, financing and the simulated fills. A price gap can take it beyond planned risk.

**Drawdown** is the decline from a prior marked-equity high. A fall from $1,100 to $990 is a $110 or 10% drawdown.

**Reserved slot** is an accepted entry awaiting its one fill. It occupies the account's sole trade slot. The simulator uses indivisible market entries with a rounded BTC quantity.
