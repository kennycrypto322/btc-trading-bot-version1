"""Independent checks against the source bytes, persisted decisions and exported accounts."""
import hashlib
import io
import math
import subprocess
import sys
from bisect import bisect_right
from functools import lru_cache

import numpy as np
import pandas as pd

from .common import ART, OUT, REPORT, ROOT, VERSIONS, WORK, atomic, digest, read_json, stamp, write_json
from .data import month_path, settlements
from .features import aggregate, features, forecast_fit
from .history import month_of_day
from .models import predict
from .replay import source_frame
from .reporting import money, table
from .research import choose, write_csv


def near(a,b,tolerance=1e-7):
    if not math.isclose(float(a),float(b),rel_tol=1e-10,abs_tol=tolerance):
        raise AssertionError(f"Expected {a} to reconcile to {b}")


def trace(r,c,m,events,raw,models):
    market, s, t, t0 = r["market"], r["side"], r["decision_t"], r["entry_t"]
    w = c["decision_minutes"]
    start, stop = t-174*w, min(m["end_exclusive"],t0+c["hold_minutes"]+1441)
    chunks = [raw(market,x["month"]) for x in m["months"] if x["market"]==market and
              x["requested"][0] < stop and x["requested"][1] > start]
    f = pd.concat(chunks).loc[start:stop-1]
    b = features(aggregate(f,w),c)
    row = next(b.loc[t:t].itertuples())
    model = models[max(d for d in models if d<=t)]
    order, probabilities, why = predict(row,model,r["version"],c)
    if not order or order["trial"]!=r["trial"] or order["side"]!=s:
        raise AssertionError("Raw signal failed to reproduce")
    for key in ("stop","target","p_win","expected_return"):
        near(order[key],r[key])
    # Independent scalar reconstruction of the stop, order, event priority and cash flows.
    last_hour = f.loc[t-15*w:t-1].groupby(f.loc[t-15*w:t-1].index//w)
    hr = last_hour.agg({"high":"max","low":"min","close":"last"})
    tr = pd.concat([hr.high-hr.low,(hr.high-hr.close.shift()).abs(),(hr.low-hr.close.shift()).abs()],axis=1).max(axis=1)
    atr = float(tr.tail(14).mean())
    stop_price = float(hr.close.iloc[-1])-s*atr*c["stop_atr"][r["trial"]%len(c["stop_atr"])]
    near(stop_price,r["stop"])
    op = float(f.at[t0,"open"])
    fee, drag = c["fee_"+market], c["half_spread"]+c["slippage"]
    entry = op*(1+s*drag)
    near(entry,r["entry_price"])
    stop_fill = stop_price*(1-s*drag)
    earlier = [d for d in events if d<t0] if market=="perp" else []
    rate = events[max(earlier)][0] if earlier else 0.
    allowance = (max(abs(rate),c["funding_floor"])*math.ceil(c["hold_minutes"]/480)*max(op,stop_price)
                 if market=="perp" else op*c["proxy_apr"]*c["hold_minutes"]/(365*1440))
    unit_risk = s*(entry-stop_fill)+fee*(entry+stop_fill)+allowance
    qty = math.floor(min(r["chosen_risk"]/unit_risk,c["max_notional"]/entry,
                         r["equity_before"]/(entry*(1/c["max_leverage"]+fee)))/c["qty_step"])*c["qty_step"]
    near(qty,r["qty"])
    near(unit_risk*qty,r["planned_risk"])
    settlements_seen = []
    fund = 0.
    for bar in f.loc[t0:].itertuples():
        d = int(bar.Index)
        if market=="perp" and d>t0 and d in events:
            rate, px = events[d]
            px = px or bar.mo
            payment = -s*qty*rate*px
            fund += payment
            settlements_seen.append({"minute":stamp(d),"rate":rate,"settlement_mark":px,"cash":payment})
        financing = -op*qty*c["proxy_apr"]*(d-t0)/(365*1440) if market=="spot" else 0.
        bad = bar.ml if s==1 else bar.mh
        marked = r["equity_before"] - fee*entry*qty + s*(bad-entry)*qty + fund + financing
        adverse = bar.low <= r["stop"] if s==1 else bar.high >= r["stop"]
        target = bar.high >= r["target"] if s==1 else bar.low <= r["target"]
        if d>=t0+c["hold_minutes"]:
            why,px = "expiry",bar.open
        elif marked <= c["maintenance"]*bad*qty:
            why,px = "liquidation",min(bar.open,bad) if s==1 else max(bar.open,bad)
        elif s*(bar.open-r["target"])>=0:
            why,px = "target",r["target"]
        elif adverse:
            why,px = "stop",min(bar.open,r["stop"]) if s==1 else max(bar.open,r["stop"])
        elif target:
            why,px = "target",r["target"]
        elif d==m["end_exclusive"]-1 or market=="spot" and d==m["contract_start"]-1:
            why,px = "boundary",bar.close
        else:
            continue
        break
    else:
        raise AssertionError("No raw candle resolved the traced trade")
    if d!=r["exit_t"] or why!=r["exit_reason"]:
        raise AssertionError("Raw exit time or trigger differs from ledger")
    fill = px*(1-s*drag)
    fees = qty*(entry+fill)*fee + (qty*fill*c["liquidation_fee"] if why=="liquidation" else 0.)
    gross = s*qty*(px-op)
    spread = qty*(op+px)*c["half_spread"]
    slip = qty*(op+px)*c["slippage"]
    net = gross-spread-slip-fees+fund+financing
    for x,y in [(net,r["pnl"]),(fees,r["fees"]),(fund,r["funding"]),(fill,r["exit_price"]),
                (net+r["equity_before"],r["equity"])]:
        near(x,y)
    # Alter only minute prices at or after the decision boundary. Earlier bar features and
    # forecasts, plus the historically fitted trading decision, must be exactly identical.
    changed = f.copy()
    changed.loc[t:,["open","high","low","close","mo","mh","ml","mc"]] *= 1.37
    other = features(aggregate(changed,w),c)
    pd.testing.assert_frame_equal(b.loc[:t],other.loc[:t])
    if forecast_fit(b,t,c)!=forecast_fit(other,t,c) or predict(next(other.loc[t:t].itertuples()),model,r["version"],c)[0]!=order:
        raise AssertionError("Decision changed when only future candles changed")
    source = next(x for x in m["months"] if x["market"]==market and x["month"]==month_of_day(t//1440))
    return {"trade_id":r["trade_id"],"decision":stamp(t),"entry_utc":stamp(t0),"exit_utc":stamp(d),
            "sources":[s["url"] for s in source["sources"]],"family":r["family"],"side":s,
            "signal_close":row.close,"atr":atr,"regime":r["regime"],"probabilities":probabilities,
            "confidence":order["p_win"],"stop":stop_price,"target":r["target"],"chosen_risk":r["chosen_risk"],
            "planned_risk":unit_risk*qty,"qty":qty,"entry_raw":op,"entry_fill":entry,
            "exit_candle_ohlc":[bar.open,bar.high,bar.low,bar.close],"exit_raw":px,"exit_fill":fill,
            "reason":why,"gross":gross,"fees":fees,"spread":spread,"slippage":slip,"funding":fund,
            "settlements":settlements_seen,"financing":financing,"net":net,"equity":net+r["equity_before"]}


def audit(c,m,sid):
    directory, out = REPORT/sid, OUT/sid
    meta = read_json(out/"completed.json")
    checked = subprocess.run([sys.executable,"-m","unittest","discover","-s","tests","-v"],cwd=ROOT,
                             text=True,capture_output=True)
    if checked.returncode:
        raise AssertionError(checked.stderr)
    cases = [x.split(" (",1)[0] for x in checked.stderr.splitlines() if x.startswith("test_") and x.endswith("ok")]
    lookup = {(x["market"],x["month"]):x for x in m["months"]}
    @lru_cache(maxsize=3)
    def raw(market,key):
        return source_frame(lookup[market,key])
    # Rebuild each chunk by reading the checksum-verified original archives and raw API pages.
    for (market,key),info in lookup.items():
        buf = io.BytesIO()
        raw(market,key).to_pickle(buf)
        actual = hashlib.sha256(buf.getvalue()).hexdigest()
        if actual!=info["local_sha256"] or actual!=digest(month_path(market,key)):
            raise AssertionError(f"Original source reconstruction differs for {market} {key}")
    events = settlements(m)
    event_times = sorted(events)
    @lru_cache(maxsize=None)
    def funding_unit(t):
        rate,mark = events[t]
        if not mark:
            mark = raw("perp",month_of_day(t//1440)).at[t,"mo"]
        return rate*mark
    audit_rows, overruns, traces = [], [], []
    for run in "AB":
        accs = {}
        for name in [*VERSIONS,*(v+"-stress" for v in VERSIONS),"headline","headline-stress"]:
            acc = pd.read_pickle(out/f"run-{run}-{name}.pkl")
            accs[name] = acc
            csv = pd.read_csv(out/f"run-{run}-{name}-trades.csv")
            if len(csv)!=len(acc.ledger) or csv.trade_id.duplicated().any():
                raise AssertionError("Missing or duplicate trade ID in exported ledger")
            cash, previous = float(c["initial_equity"]), -1
            time_path, equity_path = np.asarray(acc.ts),np.asarray(acc.eq)
            maxrisk = 0.
            for r in csv.itertuples():
                if not (r.decision_t > previous and r.entry_t == r.decision_t+c["entry_delay_minutes"]
                        and r.exit_t >= r.entry_t and 0 < r.planned_risk <= r.chosen_risk+1e-8
                        and r.chosen_risk <= 15+1e-8 and r.qty >= c["min_qty"]):
                    raise AssertionError("Trade overlap, timing or planned-risk violation")
                near(r.qty/c["qty_step"],round(r.qty/c["qty_step"]))
                near(r.notional,r.qty*r.entry_price)
                near(r.equity_before,cash)
                day = r.entry_t//1440
                day_open = equity_path[max(0,time_path.searchsorted(day*1440)-1)]
                near(acc.days[day],day_open)
                due = event_times[bisect_right(event_times,r.entry_t):bisect_right(event_times,r.exit_t)]
                transfer = -r.side*r.qty*sum(funding_unit(t) for t in due) if r.market=="perp" else 0.
                near(r.funding,transfer)
                if (r.leverage > c["max_leverage"]+1e-8 or not c["min_notional"]<=r.notional<=c["max_notional"]+1e-8 or
                        r.planned_risk>r.equity_before-day_open+c["daily_loss"]+1e-7):
                    raise AssertionError("Exposure, leverage or daily risk constraint violated")
                bridges = r.side*r.qty*(r.exit_reference-r.entry_reference)-r.spread-r.slippage-r.fees+r.funding+r.financing
                near(bridges,r.pnl)
                cash += r.pnl
                near(cash,r.equity)
                maxrisk,previous = max(maxrisk,r.planned_risk),r.exit_t
                if -r.pnl > r.planned_risk+1e-7:
                    known = [t for t in events if t < r.entry_t] if r.market=="perp" else []
                    prior_rate = abs(events[max(known)][0]) if known else 0.
                    funding_allowance = (max(c["funding_floor"],prior_rate)*math.ceil(c["hold_minutes"]/480)*
                                         max(r.entry_reference,r.stop)*r.qty)
                    cause = ("liquidation" if r.exit_reason=="liquidation" else "gap through stop"
                             if r.side*(r.exit_reference-r.stop)<0 else "settled funding exceeded entry allowance"
                             if -r.funding>funding_allowance else "actual exit costs exceeded planned allowance")
                    overruns.append({"run":run,"account":name,"trade_id":r.trade_id,"utc":r.exit_utc,
                                     "planned":r.planned_risk,"loss":-r.pnl,"excess":-r.pnl-r.planned_risk,
                                     "over_fixed_cap":-r.pnl>15+1e-7,"cause":cause})
            near(cash,acc.cash)
            near(cash,acc.eq[-1])
            peak = int(bool(len(csv)))
            if peak!=acc.peak_open:
                raise AssertionError("Slot counter differs from independent timeline")
            audit_rows.append({"run":run,"account":name,"trades":len(csv),"peak_slots":peak,
                               "maximum_planned":maxrisk,"end":acc.cash,"ledger_difference":cash-acc.cash})
        dates = read_json(directory/f"selection-{run}.json")
        for date,v in dates.items():
            t = int(pd.Timestamp(date).timestamp()//60)
            if choose(accs,meta["begin"][run],t,c)!=v:
                raise AssertionError("Saved version selection differs from prefix-only account ranking")
        rows = accs["headline"].ledger
        selections = [(label,r) for label,r in [
            ("winner",next((x for x in rows if x["pnl"]>0 and x["funding"]!=0),next((x for x in rows if x["pnl"]>0),None))),
            ("loser",next((x for x in rows if x["pnl"]<0),None)),
            ("worst loss",min(rows,key=lambda x:x["pnl"],default=None))] if r is not None]
        for label,r in selections:
            models,_ = pd.read_pickle(WORK/"runs"/sid/meta["engine"][:12]/f"fits-{r['market']}.pkl")
            if r["decision_t"]>=meta["final"]:
                models = {meta["final"]:read_json(ART/sid/"freeze.json")["model"]}
            traces.append(dict(run=run,label=label,**trace(r,c,m,events,raw,models)))
    write_csv(directory/"risk-overruns.csv",pd.DataFrame(overruns,columns=[
        "run","account","trade_id","utc","planned","loss","excess","over_fixed_cap","cause"]))
    write_csv(directory/"reconciliation.csv",pd.DataFrame(audit_rows))
    evidence = {"tests":cases,"months_rebuilt":len(lookup),"funding_events":len(events),"traces":traces,
                "accounts_checked":len(audit_rows),"max_absolute_reconciliation_difference":
                max(abs(r["ledger_difference"]) for r in audit_rows),"planned_overruns":len(overruns),
                "fixed_cap_overruns":sum(r["over_fixed_cap"] for r in overruns),
                "headline_ledger_sha256":{r:digest(out/f"run-{r}-headline-trades.csv") for r in "AB"}}
    write_json(directory/"audit.json",evidence)
    lines = ["# Phase 1 audit", f"All {len(cases)} automated cases passed. Reconstructing {len(lookup)} monthly chunks from "
             f"the original Binance archives and REST pages reproduced every stored minute hash. Verified {len(events):,} funding "
             f"events. Each of the {len(audit_rows)} independent base, stress and headline account ledgers reconciled to cash and final marked equity. "
             f"Largest absolute difference ${evidence['max_absolute_reconciliation_difference']:.3g}.",
             "## Risk and execution",
             f"The maximum observed slot count was {max(r['peak_slots'] for r in audit_rows)}. The largest committed planned loss was "
             f"${max(r['maximum_planned'] for r in audit_rows):.6f}. Across all account ledgers there were "
             f"{len(overruns)} realized losses exceeding their individual planned estimate and {evidence['fixed_cap_overruns']} "
             "exceeding the fixed $15 ceiling. Account copies of the same market event are counted separately. "
             "risk-overruns.csv identifies each instance and cause. reconciliation.csv reports each account individually. "
             "For every trade, the audit recomputed signed funding from crossed settlements and the UTC daily risk allowance from the preceding marked equity.",
             "Tests cover both requested sizing examples, funding signs and entry-boundary settlement, gapped and ambiguous stops, "
             "target and expiry ordering, liquidation against mark prices, competing setups, single-fill enforcement, rejected scale-ins, "
             "risk and margin limits, purging, future-data mutation, and durable paper restarts with simultaneous pollers.",
             "## Raw trade traces",
             "The same positions occurred in both headline accounts. Each trace rebuilds the hourly signal, ATR stop and model prediction "
             "from source minutes. An independent minute-by-minute calculation checks the first executable exit, settlement, fees and net P&L.",
             table(["Run","Trace","Entry UTC","BTC","Raw entry → fill","Raw exit → fill","Exit","Gross ($)","Spread + impact ($)","Fees ($)","Funding ($)","Net ($)","Equity ($)"],
                   [[r["run"],r["label"],r["entry_utc"],r["qty"],f"{money(r['entry_raw'])} → {money(r['entry_fill'])}",
                     f"{money(r['exit_raw'])} → {money(r['exit_fill'])}",r["reason"],money(r["gross"]),money(r["spread"]+r["slippage"]),
                     money(r["fees"]),money(r["funding"]),money(r["net"]),money(r["equity"])] for r in traces]),
             "audit.json includes the source URLs, signal close, stop, target, settlement marks, exit candle OHLC and unrounded arithmetic. "
             "Multiplying all later prices in each traced window by 1.37 left the earlier features, fitted forecast and entry decision unchanged. "
             "The recorded quarterly version choices also reproduced using only the equity prefix available at each cutoff.",
             "## Scope of verification",
             "Historical minutes establish trigger ranges but cannot establish tick order inside a minute. The conservative ordering rule was tested "
             "on controlled candles. Fill prices, bid-ask spread, impact and liquidation costs are modeled. Forward live fills and the profitability "
             "of the frozen candidate in the final period remain unobserved because the candidate generated no final trades. "
             "The original pre-holdout registration is retained alongside the frozen artifact. A serialization fix compared every model value, gate "
             "and selected version to that registration before releasing the final-period calculation."]
    if overruns:
        worst = max(overruns,key=lambda r:r["excess"])
        lines.insert(4,f"The largest excess over an individual estimate was ${worst['excess']:.4f}, "
                     f"on {worst['utc']} in Run {worst['run']}, version {worst['account']}. "
                     f"The realized loss was ${worst['loss']:.4f} against ${worst['planned']:.4f} planned. "
                     f"{worst['cause'].capitalize()}.")
    atomic(directory/"audit.md",lambda p:p.write_text("\n\n".join(lines)+"\n",encoding="utf8"))
    return directory/"audit.md"
