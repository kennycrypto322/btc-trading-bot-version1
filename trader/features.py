import numpy as np
import pandas as pd

from .common import FAMILIES


def aggregate(frame, width):
    g = frame.groupby(frame.index.to_numpy() // width * width + width)
    bars = g.agg({"open": "first", "high": "max", "low": "min", "close": "last",
                  "volume": "sum", "buy": "sum", "trades": "sum", "mc": "last"})
    bars["complete"] = g.size() == width
    # Last valid mark must belong to the last minute of the signal bar.
    bars["mark_ready"] = frame.mc.notna().groupby(frame.index // width * width + width).sum() == width
    return bars


def features(bars, c):
    w = c["decision_minutes"]
    b = bars.reindex(range(int(bars.index.min()), int(bars.index.max()) + 1, w)).copy()
    b.loc[~b.complete.eq(True), ["open", "high", "low", "close", "volume", "buy", "trades"]] = np.nan
    price = b.close
    r = np.log(price).diff()
    drift = r.rolling(24).sum()
    efficiency = drift.abs() / r.abs().rolling(24).sum().replace(0, np.nan)
    efficiency = efficiency.mask(r.abs().rolling(24).sum().eq(0), 0)
    fast_vol = np.sqrt(r.pow(2).rolling(6).mean())
    slow_vol = np.sqrt(r.pow(2).rolling(168).mean())
    ready = slow_vol.notna() & efficiency.notna()
    trend = efficiency >= .18
    orderly = efficiency >= .42
    b["regime"] = np.select([~ready, trend & (drift > 0) & orderly, trend & (drift > 0),
                             trend & orderly, trend, fast_vol <= slow_vol], [-1, 0, 1, 2, 3, 4], default=5)
    prev = price.shift()
    b["atr"] = pd.concat([b.high - b.low, (b.high-prev).abs(), (b.low-prev).abs()], axis=1).max(axis=1).rolling(14).mean()
    share = (b.buy / b.volume.replace(0, np.nan)).fillna(.5)
    r3 = r.rolling(3).sum()
    z = (price - price.rolling(24).mean()) / price.rolling(24).std(ddof=0).replace(0, np.nan)
    b["r1"], b["r24"], b["efficiency"] = r, drift, efficiency
    b["rms6"], b["rms168"], b["share"] = fast_vol, slow_vol, share
    b["state"] = (r3 > 0).astype(int)*2 + (share > .5).astype(int)
    b["pullback"] = np.where(r*drift < 0, np.sign(drift), 0)
    b["breakout"] = np.select([price > b.high.shift().rolling(12).max(),
                                price < b.low.shift().rolling(12).min()], [1, -1], default=0)
    b["reversion"] = np.select([z < -1.2, z > 1.2], [1, -1], default=0)
    active = b.trades > b.trades.shift().rolling(24).mean()
    b["pressure"] = np.select([active & (share > .55) & (r3 > 0),
                                active & (share < .45) & (r3 < 0)], [1, -1], default=0)
    b.loc[~ready, FAMILIES] = 0
    b[FAMILIES] = b[FAMILIES].astype("int8")
    return b


def forecast_fit(b, cutoff, c):
    h = c["forecast_hours"]*60 // c["decision_minutes"]
    labels = b.regime
    future = labels.shift(-h)
    mask = ((b.index >= cutoff - c["fit_days"]*1440) &
            (b.index + h*c["decision_minutes"] < cutoff) & (labels >= 0) & (future >= 0))
    counts = np.zeros((6, 4, 6))
    np.add.at(counts, (labels[mask].astype(int), b.state[mask].astype(int), future[mask].astype(int)), 1)
    parent = counts.sum(axis=1) + 1
    parent /= parent.sum(axis=1, keepdims=True)
    weights = counts + c["shrinkage"] * parent[:, None, :]
    return (weights / weights.sum(axis=2, keepdims=True)).tolist()


def vote(probs):
    return int(np.argmax(np.asarray(probs).reshape(3, 2).sum(axis=1)))


def levels(row, trial, c):
    side = int(getattr(row, FAMILIES[trial // len(c["stop_atr"])]))
    width = row.atr * c["stop_atr"][trial % len(c["stop_atr"])]
    return side, float(row.close - side*width), float(row.close + side*c["target_r"]*width)
