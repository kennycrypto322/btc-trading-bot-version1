import math

import numpy as np
import pandas as pd

from .common import ART, OUT, REPORT, REGIMES, VERSIONS, atomic, minute, read_json, stamp, write_json
from .data import candles, settlements
from .execution import costs
from .research import write_csv
from .simulation import metrics


def wilson(wins, n):
    if not n:
        return None, None
    p, z = wins/n, 1.95996398454
    middle = (p+z*z/(2*n))/(1+z*z/n)
    spread = z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/(1+z*z/n)
    return max(0, middle-spread), min(1, middle+spread)


def forecast_score(f):
    q = f[f.actual.ge(0)]
    if q.empty:
        return {"n": 0}
    predicted, current, actual = [q[k].to_numpy(dtype=int) for k in ("forecast","current","actual")]
    p = q[[f"p{i}" for i in range(6)]].to_numpy()
    truth = np.eye(6)[actual]
    change_probability = 1-p[np.arange(len(q)),current]
    changed = actual!=current
    return {"n": len(q), "accuracy": float(np.mean(predicted==actual)),
            "persistence_accuracy": float(np.mean(current==actual)),
            "brier": float(np.mean(np.sum((p-truth)**2, axis=1))),
            "persistence_brier": float(np.mean(np.sum((np.eye(6)[current]-truth)**2, axis=1))),
            "transition_accuracy":float(np.mean((predicted!=current)==changed)),
            "persistence_transition_accuracy":float(np.mean(~changed)),
            "transition_brier":float(np.mean((change_probability-changed)**2)),
            "persistence_transition_brier":float(np.mean(changed)),
            "transitions": int((actual!=current).sum()), "false_alarms": int(((predicted!=current)&(actual==current)).sum()),
            "misses": int(((predicted==current)&(actual!=current)).sum()),
            "persistence_misses": int((actual!=current).sum()), "persistence_false_alarms": 0}


def benchmark(c, m, run):
    begin = minute(c["run_a_start"]) if run == "A" else m["contract_start"]
    cash = price_only = c["initial_equity"]
    events = settlements(m)
    for market in (["spot","perp"] if run == "A" else ["perp"]):
        first = last = entry = None
        funding_unit = 0.
        fee, slip = costs(c, market)
        for month in m["months"]:
            if month["market"] != market or month["requested"][1] <= begin:
                continue
            f = candles(market, month["month"]).loc[begin:]
            if f.empty:
                continue
            if first is None:
                first = float(f.open.iloc[0])
            last = float(f.close.iloc[-1])
            tradable = f[f.mo.notna()]
            if tradable.empty:
                continue
            if entry is None:
                entry = float(tradable.open.iloc[0])
                entry_t = int(tradable.index[0])
            if market == "perp":
                for t, (rate, mark) in events.items():
                    if max(f.index[0], entry_t+1) <= t <= f.index[-1]:
                        funding_unit -= rate*(mark or f.at[t, "mo"])
        price_only *= last/first
        qty = cash/(entry*(1+slip)*(1+fee))
        cash = qty*(last*(1-slip)*(1-fee)+funding_unit)
    return {"price_only_end": float(price_only), "unlevered_costed_end": float(cash)}


def paired_summary(rows):
    cut = [r for r in rows if r["paired_exit"] == "early"]
    diff = [r["paired_pnl"]-r["pnl"] for r in cut]
    return {"entries": len(rows), "cuts": len(cut), "improved": sum(x > 1e-8 for x in diff),
            "worsened": sum(x < -1e-8 for x in diff), "improvement_dollars": sum(x for x in diff if x>0),
            "sacrifice_dollars": -sum(x for x in diff if x<0),
            "losses_reduced": sum(r["paired_pnl"] > r["pnl"] and r["pnl"] < 0 for r in cut),
            "losing_cuts_that_recovered_to_win": sum(r["paired_pnl"] < 0 < r["pnl"] for r in cut),
            "net_delta": sum(diff)}


def table(headers, body):
    def line(row):
        return "| " + " | ".join(map(str,row)) + " |"
    return "\n".join([line(headers), line(["---"]*len(headers)), *map(line,body)])


def money(x):
    return "—" if x is None else f"{x:,.2f}"


def pct(x):
    return "—" if x is None else f"{100*x:.1f}%"


def grouped(records, run, name, phase, bins, per_regime, by_family):
    f = pd.DataFrame(records)
    if f.empty:
        return
    labels = ["0–35%", "35–45%", "45–55%", "55–65%", "65–100%"]
    f["band"] = pd.cut(f.p_win, [-.00001, .35, .45, .55, .65, 1.00001], labels=labels, right=False)
    for col, dest in [("regime", per_regime), ("band", bins), ("family", by_family)]:
        groups = REGIMES if col=="regime" else labels if col=="band" else sorted(f.family.unique())
        for key in groups:
            g = f[f[col] == key]
            wins = int((g.pnl > 0).sum())
            low, high = wilson(wins, len(g))
            dest.append({"run":run, "account":name, "phase":phase, col:key, "n":len(g),
                         "net":float(g.pnl.sum()), "predicted":float(g.p_win.mean()) if len(g) else None,
                         "realized":wins/len(g) if len(g) else None, "wilson_low":low, "wilson_high":high,
                         "predicted_expectancy":float(g.expected_return.mean()) if len(g) else None,
                         "realized_net_return":float((g.pnl/(g.qty*g.entry_reference)).mean()) if len(g) else None})


def report(c, m, sid):
    out, directory = OUT/sid, REPORT/sid
    meta, deploy = read_json(out/"completed.json"), read_json(ART/sid/"deployment.json")
    f = pd.read_csv(out/"forecasts.csv.gz")
    all_stats, years, bins, regimes, families, forecast = [], [], [], [], [], []
    summary = {"study":sid, "end_day":m["end_day"], "selection":deploy, "runs":{}}
    from .diagnostics import equity_export, setup_evidence
    equity_export(c,out,directory,meta)
    setup_evidence(c,m,meta,directory)
    for run in "AB":
        a, w, z, end = meta["begin"][run], meta["walk"], meta["final"], meta["end"]
        phases = {"full":(a,end), "development":(a,w), "walk-forward":(w,z), "final":(z,end),
                  "proxy":(a,m["contract_start"])} if run == "A" else {
                      "full":(a,end), "development":(a,w), "walk-forward":(w,z), "final":(z,end)}
        rd = {"benchmark":benchmark(c,m,run), "versions":{}, "early":{}}
        summary["runs"][run] = rd
        for name in [*VERSIONS, *(v+"-stress" for v in VERSIONS), "headline","headline-stress"]:
            acc = pd.read_pickle(out/f"run-{run}-{name}.pkl")
            ledger = pd.DataFrame(acc.ledger)
            if ledger.empty:
                ledger = pd.DataFrame(columns=["trade_id","entry_utc","exit_utc","planned_risk","pnl","overrun_cause"])
            write_csv(out/f"run-{run}-{name}-trades.csv", ledger)
            write_csv(out/f"run-{run}-{name}-decisions.csv.gz",
                      pd.DataFrame(acc.decisions, columns=["decision_minute_utc","status","trial"]))
            rd["versions"][name] = part = {}
            for phase, (start, stop) in phases.items():
                row = metrics(acc,start,stop)
                part[phase] = row
                all_stats.append(dict(run=run, account=name, phase=phase, **row))
                chosen = [r for r in acc.ledger if start <= r["exit_t"] < stop]
                if "stress" not in name:
                    grouped(chosen, run, name, phase, bins, regimes, families)
                if name == "headline":
                    rd["early"][phase] = paired_summary(chosen)
            for y in range(int(stamp(a)[:4]), int(stamp(end-1)[:4])+1):
                start, stop = max(a,minute(f"{y}-01-01")), min(end,minute(f"{y+1}-01-01"))
                years.append(dict(run=run, account=name, year=y, **metrics(acc,start,stop)))
            if name == "headline":
                write_csv(out/f"run-{run}-continuation.csv.gz", pd.DataFrame(acc.hold_decisions,
                          columns=["trade_id","decision_minute","state","prior_count","expected_incremental_return"]))
                write_csv(directory/f"overruns-{run}.csv", ledger.loc[ledger.overrun_cause.ne(""),[
                          "trade_id","entry_utc","exit_utc","planned_risk","pnl","overrun_cause"]])
        rf = f[f.market.eq("perp")] if run=="B" else f
        for phase, (start, stop) in phases.items():
            q = rf[rf.t.ge(start) & rf.t.lt(stop)]
            forecast.append(dict(run=run, phase=phase, regime="all", **forecast_score(q)))
            for i, regime in enumerate(REGIMES):
                forecast.append(dict(run=run, phase=phase, regime=regime, **forecast_score(q[q.current==i])))
    for name, data in [("accounts",all_stats),("years",years),("confidence",bins),("regimes",regimes),
                       ("families",families),("forecasts",forecast)]:
        write_csv(directory/(name+".csv"),pd.DataFrame(data))
    write_json(directory/"summary.json",summary)
    overall = next(r for r in forecast if r["run"]=="B" and r["phase"]=="full" and r["regime"]=="all")
    perpetual = summary["runs"]["B"]["versions"]
    paired = summary["runs"]["B"]["early"]["full"]
    lines = ["# BTCUSDT Phase 1 results", f"UTC coverage ends {m['end_day']}. Both accounts began with $1,000. "
             "All dollar figures assume 1 USDT = 1 USD. The headline follows the version available at each quarterly selection, "
             "then uses the frozen selection throughout the holdout.",
             table(["Run","End equity ($)","Net ($)","Return","Max drawdown ($ / %)","Worst day ($)","Worst trade ($)","Trades","Win rate"],
                   [[run,money((r:=summary["runs"][run]["versions"]["headline"]["full"])["end"]),money(r["net"]),
                     f"{r['net_pct']:.2f}%",f"{money(r['dd'])} / {r['dd_pct']:.2f}%",money(r["worst_day"]),
                     money(r["worst_trade"]),r["trades"],pct(r["win_rate"])] for run in "AB"]),
             f"Frozen candidate **{deploy['candidate']}**. Forward paper policy **{deploy['policy']}**. "
             f"Run B passed {sum(deploy['walk']['checks'].values())}/{len(deploy['walk']['checks'])} walk-forward gates and "
             f"{sum(deploy['final']['checks'].values())}/{len(deploy['final']['checks'])} final gates. "
             "Gate-by-gate results are in summary.json. A failed walk-forward gate precludes qualification.",
             f"On the perpetual contract, change/stay accuracy was {pct(overall['transition_accuracy'])} against "
             f"{pct(overall['persistence_accuracy'])} for persistence. Accuracy on the exact destination label was "
             f"{pct(overall['accuracy'])}. Adding forecasts to the current-regime strategy changed full-period net P&L by "
             f"${money(perpetual['C']['full']['net']-perpetual['B']['full']['net'])}. Confidence sizing ended at "
             f"${money(perpetual['D']['full']['end'])} with a {perpetual['D']['full']['dd_pct']:.2f}% drawdown. "
             f"Early exits changed P&L by ${money(paired['net_delta'])} across {paired['cuts']} cuts on matched headline entries.",
             "![Daily marked account equity](equity.png)",
             "## Account details"]
    for run, rd in summary["runs"].items():
        h = rd["versions"]["headline"]
        r = h["full"]
        lines += [f"### Run {run}", f"First eligible signal {r['first_eligible_signal']}. First fill {r['first_fill']}. "
                  f"Average win ${money(r['average_win'])}, average loss ${money(r['average_loss'])}. Fees ${money(r['fees'])}, "
                  f"spread ${money(r['spread'])}, modeled slippage ${money(r['slippage'])}, signed funding ${money(r['funding'])} "
                  f"and proxy financing ${money(r['financing'])}. Peak open trades {r['peak_open']}. Maximum planned risk "
                  f"${money(r['max_planned_risk'])}. Realized losses over $15 occurred {r['overruns']} times. "
                  f"Ambiguous stop/target minutes {r['ambiguities']}. Worst UTC day {r['worst_day_utc']}.",
                  table(["Period","Beginning ($)","Ending ($)","Net ($)","Trades","Max drawdown"],
                        [[k,money(v["begin"]),money(v["end"]),money(v["net"]),v["trades"],f"{v['dd_pct']:.2f}%"]
                         for k,v in h.items() if k!="full"]),
                  table(["Year","Beginning ($)","Ending ($)","Net ($)","Trades","Max drawdown"],
                        [[r["year"],money(r["begin"]),money(r["end"]),money(r["net"]),r["trades"],f"{r['dd_pct']:.2f}%"]
                         for r in years if r["run"]==run and r["account"]=="headline"]),
                  table(["Version","Full net ($)","Full drawdown","Walk-forward net ($)","Final net ($)","Final drawdown","Double-cost final net ($)"],
                        [[v,money((p:=rd["versions"][v])["full"]["net"]),f"{p['full']['dd_pct']:.2f}%",money(p["walk-forward"]["net"]),
                          money(p["final"]["net"]),f"{p['final']['dd_pct']:.2f}%",money(rd["versions"][v+"-stress"]["final"]["net"])]
                         for v in VERSIONS]),
                  table(["Regime at entry","Trades","Net ($)","Predicted wins","Realized wins"],
                        [[r["regime"],r["n"],money(r["net"]),pct(r["predicted"]),pct(r["realized"])] for r in regimes
                         if r["run"]==run and r["account"]=="headline" and r["phase"]=="full"]),
                  f"The BTC price-only benchmark ended at ${money(rd['benchmark']['price_only_end'])}. The fully paid long, "
                  f"with modeled entry/exit costs and perpetual funding, ended at ${money(rd['benchmark']['unlevered_costed_end'])}. "
                  "This benchmark holds cash before the first available contract mark and pays the instrument-switch costs in Run A.",
                  table(["Paired exits","Cuts","Improved / worsened","Losses reduced","Losing cuts that recovered to wins","Saved ($)","Sacrificed ($)","Net change ($)"],
                        [[p,e["cuts"],f"{e['improved']} / {e['worsened']}",e["losses_reduced"],e["losing_cuts_that_recovered_to_win"],
                          money(e["improvement_dollars"]),money(e["sacrifice_dollars"]),money(e["net_delta"])] for p,e in rd["early"].items() if p in ("full","final")])]
    lines += ["## Forecasts and calibration",
              table(["Run","Period","Scored","Forecast accuracy","Persistence","Brier / persistence","False alarms","Missed / actual changes"],
                    [[r["run"],r["phase"],r["n"],pct(r["accuracy"]),pct(r["persistence_accuracy"]),
                      f"{r['brier']:.3f} / {r['persistence_brier']:.3f}",r["false_alarms"],f"{r['misses']} / {r['transitions']}"]
                     for r in forecast if r["regime"]=="all" and r["n"] and r["phase"] in ("full","final")]),
              "The multiclass Brier score is the summed squared probability error. Lower is better. Accuracy credits the most probable endpoint. "
              "The persistence baseline always predicts the current label. forecasts.csv gives false alarms and misses for every starting regime.",
              table(["Run","Period","Change / stay accuracy","Always stay","Transition Brier / persistence"],
                    [[r["run"],r["phase"],pct(r["transition_accuracy"]),pct(r["persistence_transition_accuracy"]),
                      f"{r['transition_brier']:.3f} / {r['persistence_transition_brier']:.3f}"]
                     for r in forecast if r["regime"]=="all" and r["n"] and r["phase"] in ("full","final")]),
              "Change/stay accuracy credits a correct call that the regime will change, even when the predicted destination is wrong. "
              "Transition Brier uses one minus the probability assigned to the current label.",
              "Full-history results include model warm-up. A quarterly forecast with zero previous regime observations assigns all "
              "six endpoints equal probability. Its deterministic tie break picks the first label. The walk-forward and final rows "
              "in forecasts.csv isolate periods with contract training history.",
              table(["Run","Confidence","Trades","Predicted wins","Realized wins","95% Wilson interval"],
                    [[r["run"],r["band"],r["n"],pct(r["predicted"]),pct(r["realized"]),
                      f"{pct(r['wilson_low'])} to {pct(r['wilson_high'])}" if r["n"] else "—"] for r in bins
                     if r["account"]=="headline" and r["phase"]=="full"]),
              "Intervals describe the sample of closed trades. Serial dependence can make these intervals too narrow.",
              "## Dated regime examples",
              "Each row uses the completed hourly bar ending at the stated UTC time. Within each directional pair the 24-hour return is similar. "
              "Efficiency measures how directly the price moved. Within the sideways pair, compare six-hour and 168-hour volatility."]
    examples = []
    pre = f[f.market.eq("perp") & f.phase.eq("walk-forward")]
    for i, target in enumerate([.012,.012,-.012,-.012,.001,.001]):
        choice = pre[pre.current.eq(i)]
        if len(choice):
            r = choice.loc[(choice.r24-target).abs().idxmin()]
            examples.append([r.utc,REGIMES[i],pct(r.r24),f"{r.efficiency:.3f}",pct(r.rms6),pct(r.rms168)])
    lines += [table(["UTC","Regime","24h log return","Efficiency","6h RMS","168h RMS"],examples),
              "## Reading the evidence",
              "accounts.csv and years.csv contain all costs, extrema, win/loss sizes and drawdowns for each account. regimes.csv, "
              "families.csv and confidence.csv detail net performance and calibration. trials.csv includes every attempted setup and its preceding "
              "validation count, score and selection. setup-estimates.csv gives training-sample win probability, winner and nonwinner returns "
              "and net expectancy for every family and width under its actual bracket and expiry. The selection files list the version chosen using earlier results. "
              "Each overruns CSV lists every headline trade whose realized loss exceeded $15.",
              "Marked equity uses each available minute close while a position is open and booked net proceeds at exit. Known study, instrument "
              "and final-test boundaries flatten positions. Positions spanning a data outage remain exposed until the next observation. "
              "Binance’s contract trade history starts at "+stamp(m["contract_start"])+" and one-minute marks start at "+stamp(m["mark_start"])+
              ". Source gaps and checksum evidence are in the data manifest. Borrowing, spread, slippage, fee tiers, maintenance and order constraints "
              "are simulation assumptions. No historical order-book queue or exchange fill is observed.",
              f"Local detailed outputs are in `outputs/{sid}/`. Run-A and Run-B headline trade CSVs include every fill and matched early-exit P&L. "
              "The compressed decisions and forecast files retain per-decision history. The audit report traces raw source candles and reconciles the accounts."]
    atomic(directory/"report.md", lambda p:p.write_text("\n\n".join(lines)+"\n",encoding="utf8"))
    return directory/"report.md"
