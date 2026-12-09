"""Deterministic lookup models, fitted only on purged historical observations."""
import numpy as np
import pandas as pd

from .common import FAMILIES, REGIMES
from .features import levels, vote


def context_key(version, side, regime, direction):
    fields = [int(side), int(regime), int(direction)]
    return ",".join(map(str, fields[:{"A": 1, "B": 2, "C": 3, "D": 3}[version]]))


def totals(group):
    x = group.net.to_numpy()
    return np.array([len(x), (x > 0).sum(), x[x > 0].sum(), -x[x <= 0].sum()], dtype=float)


def estimates(sums):
    n, wins, gain, loss = sums
    return [float(wins/n), float(gain/wins) if wins else 0.,
            float(loss/(n-wins)) if n > wins else 0., float((gain-loss)/n)]


def fit_model(samples, holds, cutoff, forecast, c):
    split = cutoff - 1440*c["validation_days"]
    purge = max(c["hold_minutes"], c["forecast_hours"]*60) + c["entry_delay_minutes"]
    train = samples[(samples.t >= cutoff-1440*c["fit_days"]) & (samples.t+purge < split) &
                    (samples.exit_t < split)]
    valid = samples[(samples.t >= split) & (samples.t+purge < cutoff) & (samples.exit_t < cutoff)]
    model = {"asof": int(cutoff), "forecast": forecast, "setups": {}, "continuation": {}}
    attempts = []
    for trial in range(c["trial_count"]):
        a = train[train.trial == trial]
        v = valid[valid.trial == trial]
        usable = len(a) >= c["min_training"] and len(v) >= c["min_validation"]
        attempts.append({"trial": trial, "family": FAMILIES[trial//len(c["stop_atr"])],
                         "train": len(a), "validation": len(v),
                         "validation_mean_net": float(v.net.mean()) if len(v) else None,
                         "eligible": usable, "selected": False})
    for family in FAMILIES:
        choices = [a for a in attempts if a["family"] == family and a["eligible"]]
        if not choices:
            continue
        chosen = max(choices, key=lambda a: (a["validation_mean_net"], -a["trial"]))
        chosen["selected"] = True
        trial = chosen["trial"]
        a = train[train.trial == trial]
        prior = totals(a)
        lookup = {"prior": estimates(prior)}
        for version, keys in [("A", ["side"]), ("B", ["side", "regime"]), ("C", ["side", "regime", "vote"])]:
            cells = {}
            for key, group in a.groupby(keys):
                key = key if isinstance(key, tuple) else (key,)
                tag = ",".join(str(int(k)) for k in key)
                cells[tag] = estimates(totals(group) + c["shrinkage"]*prior/prior[0])
            lookup[version] = cells
        model["setups"][str(trial)] = lookup
    if len(holds):
        h = holds[(holds.t >= cutoff-1440*c["fit_days"]) & (holds.t+purge < split) & (holds.exit_t < split)]
        for key, g in h.groupby("key"):
            if len(g) >= c["min_training"]:
                model["continuation"][key] = [len(g), float(g.delta.mean())]
    return model, attempts


def predict(row, model, version, c):
    """Only fields available when the signal candle has closed enter this function."""
    if row.regime < 0:
        return None, None, "indicator warm-up or gap"
    probs = model["forecast"][int(row.regime)][int(row.state)]
    if not row.mark_ready or pd.isna(row.mark_ready):
        return None, probs, "mark unavailable"
    direction = vote(probs)
    best = None
    reason = "no active setup"
    for tag, lookup in model["setups"].items():
        trial = int(tag)
        side, stop, target = levels(row, trial, c)
        if not side or stop <= 0 or target <= 0:
            continue
        key = context_key(version, side, row.regime, direction)
        p, gain, loss, ev = lookup["C" if version == "D" else version].get(key, lookup["prior"])
        if ev <= 0:
            reason = "nonpositive expectancy"
            continue
        score = ev / (abs(row.close-stop)/row.close)
        if best is None or (score, -trial) > (best["score"], -best["trial"]):
            family = FAMILIES[trial//len(c["stop_atr"])]
            best = {"trial": trial, "family": family, "side": side, "stop": stop, "target": target,
                    "p_win": p, "avg_win_return": gain, "avg_loss_return": loss, "expected_return": ev,
                    "score": score, "regime": REGIMES[int(row.regime)], "probs": probs,
                    "reason_entry": family + " signal with positive estimated net return",
                    "invalidation": "traded price reaches structural ATR stop"}
    return best, probs, "reserved" if best else reason


def hold_key(underwater, adverse_momentum, remaining, c):
    return f"{int(underwater)},{int(adverse_momentum)},{int(remaining > c['hold_minutes']/2)}"
