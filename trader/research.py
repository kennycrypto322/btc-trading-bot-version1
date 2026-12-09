"""Chronological development, serialized selection, and a single frozen holdout evaluation."""
from functools import partial
from pathlib import Path

import numpy as np
import pandas as pd

from .common import ART, OUT, REPORT, WORK, REGIMES, VERSIONS, atomic, digest, fingerprint, minute, read_json, revision, stamp, write_json
from .data import settlements
from .history import History, code_key
from .simulation import Account, metrics, simulate


def study_id(c, manifest):
    return "phase1-" + fingerprint([c, manifest["id"]])[:12]


def quarters(start, end):
    s = pd.Timestamp(stamp(start)).tz_localize(None).to_period("Q").start_time.tz_localize("UTC")
    return [int(d.timestamp()//60) for d in pd.date_range(s, pd.Timestamp(stamp(end)), freq="QS")]


def write_csv(path, frame):
    compressed = str(path).endswith(".gz")
    atomic(path, lambda p: frame.to_csv(p, index=False, compression="gzip" if compressed else None))


def rank(scores, tolerance):
    high = max(scores.values())
    return next(v for v in VERSIONS if scores.get(v, -np.inf) >= high-tolerance)


def choose(accounts, start, end, c, acceptable=VERSIONS):
    if end <= start:
        return "A"
    scores = {}
    for v in acceptable:
        r = metrics(accounts[v], start, end)
        scores[v] = r["net"] - .75*r["dd"]
    return rank(scores, c["simplicity_dollars"])


def gates(account, stressed, start, end, c, final=False):
    r = metrics(account, start, end)
    pnl = [x["pnl"] for x in account.ledger if start <= x["exit_t"] < end and x["pnl"] > 0]
    top = sum(sorted(pnl, reverse=True)[:c["concentration_count"]])
    checks = {"sample": r["trades"] >= c["min_final_trades" if final else "min_walk_trades"],
              "net_without_five_best": r["net"]-top > 0,
              "stress_profitable": metrics(stressed, start, end)["net"] > 0,
              "drawdown": r["dd_pct"] <= c["max_drawdown_pct"]}
    if not final:
        years = range(int(stamp(start)[:4]), int(stamp(end-1)[:4])+1)
        good = sum(metrics(account, max(start, minute(f"{y}-01-01")),
                           min(end, minute(f"{y+1}-01-01")))["net"] > 0 for y in years)
        checks["profitable_years"] = good >= c["min_profitable_walk_years"]
    return {"passed": all(checks.values()), "checks": checks, "net_without_five_best": r["net"]-top}


def forecast_rows(h, models, start, end, phase, c):
    b = h.b
    horizon = c["forecast_hours"]*60
    future = b.regime.shift(-horizon//c["decision_minutes"])
    chunks = []
    times = sorted(models)
    for i, t in enumerate(times):
        lower, upper = max(start, t), min(end, times[i+1] if i+1 < len(times) else end)
        f = b[(b.index >= lower) & (b.index < upper) & (b.regime >= 0)]
        if f.empty:
            continue
        probabilities = np.asarray(models[t]["forecast"])[f.regime.astype(int), f.state.astype(int)]
        result = pd.DataFrame(probabilities, columns=[f"p{i}" for i in range(6)], index=f.index)
        result["t"], result["market"], result["phase"] = f.index, h.market, phase
        result["utc"] = [stamp(v) for v in f.index]
        result["current"], result["forecast"] = f.regime, probabilities.argmax(axis=1)
        result["actual"] = future.reindex(f.index).where(f.index+horizon < min(end, h.boundary+1))
        result["r24"], result["efficiency"] = f.r24, f.efficiency
        result["rms6"], result["rms168"] = f.rms6, f.rms168
        chunks.append(result)
    return pd.concat(chunks, ignore_index=True) if chunks else pd.DataFrame()


def cached(path, calculate):
    if path.exists():
        return pd.read_pickle(path)
    value = calculate()
    atomic(path, lambda p: pd.to_pickle(value, p))
    return value


def research(c, workers=4, development_only=False):
    m = read_json(REPORT / "data-manifest.json")
    if fingerprint({k: v for k, v in m.items() if k != "id"}) != m["id"]:
        raise ValueError("Manifest fingerprint mismatch")
    final, walk, end = minute(c["final_start"]), minute(c["walk_start"]), m["end_exclusive"]
    if not minute(c["run_a_start"]) < walk < final < end:
        raise ValueError("Study needs development, walk-forward and holdout coverage")
    sid = study_id(c, m)
    model_dir, out = ART / sid, OUT / sid
    engine = fingerprint([code_key(), digest(Path(__file__)), digest(Path(__file__).with_name("simulation.py"))])
    tmp = WORK / "runs" / sid / engine[:12]
    freeze_path = model_dir / "freeze.json"
    done = out / "completed.json"
    if freeze_path.exists() and read_json(freeze_path)["engine"] != engine:
        raise ValueError("Frozen study uses a different engine. Preserve it and register a new experiment version.")
    if done.exists():
        check = read_json(done)
        if check["freeze_sha256"] != digest(freeze_path) or check["engine"] != engine:
            raise ValueError("Completed study fingerprint mismatch")
        print("Using completed frozen evaluation", sid, flush=True)
        return sid
    events = settlements(m)
    begin = {"A": minute(c["run_a_start"]), "B": m["contract_start"]}
    hists, fits, trial_log, forecast = {}, {}, [], []
    for market in ("spot", "perp"):
        h = History(market, m, c, events, final)
        hists[market] = h
        def fitted():
            h.examples(workers)
            times = quarters(h.start, final if market == "perp" else h.boundary)
            return h.models(times)
        models, attempts = cached(tmp/f"fits-{market}.pkl", fitted)
        fits[market] = models
        trial_log.extend(attempts)
        for phase, a, b in [("development", begin["A"] if market == "spot" else begin["B"], walk),
                            ("walk-forward", walk, final)]:
            f = forecast_rows(h, models, a, b, phase, c)
            if len(f):
                forecast.append(f)
    write_csv(REPORT/sid/"trials.csv", pd.DataFrame(trial_log))

    def pre_account(run, schedule, stress, paired):
        a = Account(begin[run], c)
        for market in (["spot", "perp"] if run == "A" else ["perp"]):
            h = hists[market]
            simulate(h, fits[market], schedule, max(begin[run], h.start), min(final, h.boundary+1),
                     a, c, stress=stress, paired=paired)
        return a

    accounts = {}
    for run in "AB":
        accounts[run] = {}
        for v in VERSIONS:
            for stress in (False, True):
                name = v + ("-stress" if stress else "")
                accounts[run][name] = cached(tmp/f"pre-{run}-{name}.pkl",
                    partial(pre_account, run, {begin[run]: v}, stress, False))
        dates = [begin[run]] + [t for t in quarters(begin[run], final) if begin[run] < t < final]
        # Only the curve prefix ending strictly before t enters the historical version decision.
        schedule = {t: choose(accounts[run], begin[run], t, c) for t in dates}
        for stress in (False, True):
            name = "headline" + ("-stress" if stress else "")
            accounts[run][name] = cached(tmp/f"pre-{run}-{name}.pkl",
                partial(pre_account, run, schedule, stress, not stress))
        write_json(REPORT/sid/f"selection-{run}.json", {stamp(t): v for t, v in schedule.items()})
        print("Walk-forward accounts complete", run, flush=True)

    qualification = {v: gates(accounts["B"][v], accounts["B"][v+"-stress"], walk, final, c) for v in VERSIONS}
    passing = [v for v in VERSIONS if qualification[v]["passed"]]
    selected = choose(accounts["B"], walk, final, c, passing or VERSIONS)
    candidate = {"schema": 1, "study": sid, "config": c, "manifest_id": m["id"], "engine": engine,
                 "frozen_at_boundary": stamp(final), "version": selected, "walk_gates": qualification,
                 "model": fits["perp"][final]}
    if freeze_path.exists():
        frozen = read_json(freeze_path)
        if candidate != {k: v for k, v in frozen.items() if k != "code_revision"}:
            raise ValueError("Recomputed development selection differs from the frozen decision")
    else:
        registration = model_dir/"registration.json"
        if registration.exists():
            registered = read_json(registration)
            fields = {k for k in registered if k not in ("engine", "code_revision")}
            if any(candidate[k] != registered[k] for k in fields):
                raise ValueError("The frozen model, selection or walk-forward evidence changed")
        write_json(freeze_path, dict(candidate, code_revision=revision()))
        # Match the repository's LF representation for portable artifact hashes.
        atomic(freeze_path, lambda p: p.write_bytes(freeze_path.read_bytes().replace(b"\r\n", b"\n")))
    print("Frozen", selected, freeze_path, flush=True)
    if development_only:
        return sid
    frozen = read_json(freeze_path)
    # This is the first access to final-period features or simulated trades.
    h = History("perp", m, c, events, end)
    final_models = {final: frozen["model"]}
    forecast.append(forecast_rows(h, final_models, final, end, "final", c))
    write_csv(out/"forecasts.csv.gz", pd.concat(forecast, ignore_index=True))
    for run in "AB":
        for name, acc in accounts[run].items():
            def finish():
                simulate(h, final_models, {final: selected if name.startswith("headline") else name[0]},
                         final, end, acc, c, stress=name.endswith("-stress"), paired=name == "headline")
                return acc
            accounts[run][name] = cached(out/f"run-{run}-{name}.pkl", finish)
        print("Frozen-period accounts complete", run, flush=True)
    final_gate = gates(accounts["B"]["headline"], accounts["B"]["headline-stress"], final, end, c, final=True)
    deployment = {"schema": 1, "study": sid, "freeze_sha256": digest(freeze_path), "candidate": selected,
                  "walk": qualification[selected], "final": final_gate,
                  "policy": selected if qualification[selected]["passed"] and final_gate["passed"] else "cash"}
    write_json(model_dir/"deployment.json", deployment)
    write_json(done, {"study": sid, "engine": engine, "freeze_sha256": digest(freeze_path),
                      "begin": begin, "end": end, "final": final, "walk": walk, "code_revision": revision()})
    return sid
