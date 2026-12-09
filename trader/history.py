"""Chunked feature and resolved-training-example caches. The holdout is opened separately."""
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from .common import FAMILIES, WORK, atomic, digest, fingerprint, stamp
from .data import candles, month_path
from .execution import Tape, bracket_ok, resolve
from .features import aggregate, features, forecast_fit, levels, vote
from .models import fit_model, hold_key


SAMPLE = ["t", "trial", "exit_t", "side", "regime", "net"]
HOLDS = ["t", "exit_t", "key", "delta"]


def code_key():
    return fingerprint({p.name: digest(p) for p in sorted(Path(__file__).parent.glob("*.py"))
                        if p.stem in {"history", "data", "execution", "features", "common", "models"}})[:16]


@lru_cache(maxsize=4096)
def month_of_day(day):
    return stamp(day*1440)[:7]


def tape_for(market, key, keys, events, horizon):
    i = keys.index(key)
    parts = []
    if i > 0:
        parts.append(candles(market, keys[i-1]).tail(1))
    parts.append(candles(market, key))
    if i+1 < len(keys):
        parts.append(candles(market, keys[i+1]).head(horizon+2))
    return Tape(pd.concat(parts), events)


def sample_month(args):
    market, key, keys, events, rows, c, boundary, cache = args
    if cache.exists():
        return cache
    tape = tape_for(market, key, keys, events, c["hold_minutes"])
    samples, holds = [], []
    width = c["decision_minutes"]
    bar_rows = {int(r.Index): r for r in rows.itertuples()}
    for t, row in bar_rows.items():
        if month_of_day(t//1440) != key or row.regime < 0 or not row.mark_ready:
            continue
        t0 = t+c["entry_delay_minutes"]
        if t0+c["hold_minutes"] >= boundary:
            continue
        j = tape.t.searchsorted(t0)
        if j >= len(tape.t) or tape.t[j] != t0:
            continue
        for trial in range(c["trial_count"]):
            side, stop, target = levels(row, trial, c)
            if not side or not bracket_ok(tape, j, side, stop, target):
                continue
            out = resolve(tape, j, side, stop, target, c, market, boundary)
            exit_t = int(tape.t[out.end])
            samples.append((t, trial, exit_t, side, row.regime, out.net/out.ref))
            for d in range(t+width, exit_t, width):
                later = bar_rows.get(d)
                due = d+c["entry_delay_minutes"]
                if later is None or not np.isfinite(later.r1) or due > exit_t or due >= t0+c["hold_minutes"]:
                    continue
                k = tape.t.searchsorted(due)
                if k >= len(tape.t) or tape.t[k] != due:
                    continue
                alt = resolve(tape, j, side, stop, target, c, market, boundary, early=due)
                cell = hold_key(side*(later.close-out.entry) < 0, side*later.r1 < 0,
                                t0+c["hold_minutes"]-due, c)
                holds.append((t, exit_t, cell, (out.net-alt.net)/out.ref))
    atomic(cache, lambda p: pd.to_pickle((pd.DataFrame(samples, columns=SAMPLE),
                                         pd.DataFrame(holds, columns=HOLDS)), p))
    return cache


class History:
    def __init__(self, market, manifest, c, events, limit):
        self.market, self.c, self.manifest = market, c, manifest
        self.events = events if market == "perp" else {}
        self.funding_times = np.array(sorted(self.events), dtype="int64")
        self.boundary = min(limit, manifest["end_exclusive"] if market == "perp" else manifest["contract_start"])-1
        months = [x for x in manifest["months"] if x["market"] == market and x["requested"][0] <= self.boundary]
        self.keys = [x["month"] for x in months]
        self.cache = WORK / "features" / fingerprint([manifest["id"], c, code_key()])[:20] / market
        self.cache.mkdir(parents=True, exist_ok=True)
        path = self.cache / f"bars-{self.boundary}.pkl"
        if not path.exists():
            chunks = []
            for x in months:
                if digest(month_path(market, x["month"])) != x["local_sha256"]:
                    raise ValueError(f"Minute cache differs from manifest: {market} {x['month']}")
                chunks.append(aggregate(candles(market, x["month"]).loc[:self.boundary], c["decision_minutes"]))
            bars = features(pd.concat(chunks), c)
            atomic(path, lambda p: bars.to_pickle(p))
        self.b = pd.read_pickle(path)
        self.start = months[0]["requested"][0]
        self.tape = lru_cache(maxsize=2)(self._tape)

    def _tape(self, key):
        return tape_for(self.market, key, self.keys, self.events, self.c["hold_minutes"])

    def last_rate(self, t):
        i = self.funding_times.searchsorted(t, side="left")
        return self.events[self.funding_times[i-1]][0] if i else 0.

    def examples(self, workers):
        jobs = []
        for i, key in enumerate(self.keys):
            lower = pd.Timestamp(key + "-01", tz="UTC")
            start = int(lower.timestamp()//60)
            end = int((lower+pd.offsets.MonthBegin()).timestamp()//60)
            rows = self.b.loc[start:end+self.c["hold_minutes"]]
            path = self.cache / f"samples-{key}-{min(end+self.c['hold_minutes']+2,self.boundary)}.pkl"
            # Include the adjacent month so a late-month entry can reach its natural expiry.
            local_events = {t: v for t, v in self.events.items() if start-2 <= t <= end+self.c["hold_minutes"]+2}
            jobs.append((self.market, key, self.keys, local_events, rows, self.c, self.boundary, path))
        missing = [job for job in jobs if not job[-1].exists()]
        if missing:
            if workers > 1:
                with ProcessPoolExecutor(max_workers=workers) as pool:
                    list(pool.map(sample_month, missing))
            else:
                for job in missing:
                    sample_month(job)
        frames = [pd.read_pickle(job[-1]) for job in jobs]
        self.samples = pd.concat([x for x, _ in frames if len(x)], ignore_index=True)
        self.holds = pd.concat([y for _, y in frames if len(y)], ignore_index=True)

    def models(self, cutoffs):
        forecasts = {t: forecast_fit(self.b, t-self.c["validation_days"]*1440, self.c) for t in cutoffs}
        votes = pd.Series(-1, index=self.b.index, dtype="int8")
        for i, t in enumerate(cutoffs):
            stop = cutoffs[i+1] if i+1 < len(cutoffs) else self.boundary+1
            part = self.b[(self.b.index >= t) & (self.b.index < stop) & (self.b.regime >= 0)]
            matrix = np.array(forecasts[t]).reshape(6, 4, 3, 2).sum(axis=3).argmax(axis=2)
            votes.loc[part.index] = matrix[part.regime.astype(int), part.state.astype(int)].astype("int8")
        self.samples["vote"] = votes.reindex(self.samples.t).to_numpy()
        models, attempts = {}, []
        for t in cutoffs:
            model, rows = fit_model(self.samples, self.holds, t, forecasts[t], self.c)
            models[t] = model
            attempts.extend(dict(asof=stamp(t), market=self.market, **r) for r in rows)
        return models, attempts
