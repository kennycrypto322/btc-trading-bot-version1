"""One persistent simulated BTCUSDT account. All network endpoints are public market data."""
import json
import sqlite3
import time
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from .common import ART, ROOT, REGIMES, atomic, digest, fingerprint, read_json, stamp
from .data import api, normalise
from .execution import Slot, Tape, bracket_ok, costs, resolve, size
from .features import aggregate, features
from .models import predict


class PublicFeed:
    def __init__(self, directory):
        self.path = directory/"indicator-minutes.pkl"

    def now(self):
        return int(api("time")["serverTime"]) / 1000

    def snapshot(self):
        r = api("premiumIndex", symbol="BTCUSDT")
        return {"mark":float(r["markPrice"]), "exchange_time_ms":int(r["time"]),
                "next_funding":int(r["nextFundingTime"])//60000}

    def history(self, start, end):
        frames = []
        for k, mark in [("klines",False), ("markPriceKlines",True)]:
            parts = []
            for t in range(start, end, 1500):
                rows = api(k, symbol="BTCUSDT", interval="1m", startTime=t*60000,
                           endTime=min(end,t+1500)*60000-1, limit=1500)
                if rows:
                    parts.append(normalise(rows, mark))
            frame = pd.concat(parts) if parts else normalise([], mark)
            if frame.index.has_duplicates or not frame.index.is_monotonic_increasing:
                raise ValueError("Duplicate or unordered public minute")
            frames.append(frame)
        return frames[0].join(frames[1]).loc[start:end-1]

    def signal_bar(self, t, c):
        width = c["decision_minutes"]
        start = t-172*width
        old = pd.read_pickle(self.path).loc[start:t-1] if self.path.exists() else pd.DataFrame()
        cursor = max(start, int(old.index[-1])+1) if len(old) else start
        if cursor < t:
            add = self.history(cursor,t)
            old = pd.concat([old,add]) if len(old) else add
            atomic(self.path, lambda p:old.to_pickle(p))
        if old.empty or old.index[-1] != t-1:
            return None
        b = features(aggregate(old,width),c)
        return next(b.loc[t:t].itertuples(),None)

    def settlements(self, start, end):
        rows = api("fundingRate", symbol="BTCUSDT", startTime=start*60000, endTime=end*60000-1, limit=1000)
        return {int(r["fundingTime"])//60000:(float(r["fundingRate"]),float(r.get("markPrice") or 0)) for r in rows}


def connect(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path,timeout=60, isolation_level=None)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("CREATE TABLE IF NOT EXISTS account (id INTEGER PRIMARY KEY CHECK(id=1), state TEXT NOT NULL)")
    db.execute("""CREATE TABLE IF NOT EXISTS journal (
        event_key TEXT PRIMARY KEY, recorded_utc TEXT NOT NULL, market_minute INTEGER NOT NULL,
        kind TEXT NOT NULL, trade_id TEXT, details TEXT NOT NULL)""")
    return db


def emit(db, key, t, kind, payload, trade_id=None):
    db.execute("INSERT INTO journal VALUES(?,?,?,?,?,?)",
               (key, datetime.now(UTC).isoformat(), int(t), kind, trade_id, json.dumps(payload,allow_nan=False)))


def paper_position(db, state, slot, feed, now, c):
    pos = slot.state["active"]
    t0 = pos["entry_t"]
    due = t0+c["hold_minutes"]
    last = min(now,max(due, pos.get("last_checked",t0))+1) if now > due else now
    f = feed.history(t0-1, last+1)
    if t0 not in f.index or f.empty:
        raise ValueError("Cannot reconstruct the paper entry from public candles")
    if now in f.index:
        # Use only the open of the current minute until its extrema are final.
        f.loc[now,["high","low","close"]] = f.at[now,"open"]
        f.loc[now,["mh","ml","mc"]] = f.at[now,"mo"]
    events = feed.settlements(t0, last+1)
    expected = pos.get("next_funding")
    tape = Tape(f,events)
    j = int(tape.t.searchsorted(t0))
    out = resolve(tape,j,pos["side"],pos["stop"],pos["target"],c,"perp",last,
                  pos["equity_before"]/pos["qty"],marks=True)
    exit_t = int(tape.t[out.end])
    if expected is not None and t0 < expected <= exit_t and expected not in events:
        raise OSError("Waiting for Binance to publish the crossed funding settlement")
    if abs(out.entry-pos["entry_price"]) > 1e-8:
        raise ValueError("Public entry candle changed after the committed simulated fill")
    # Midnight balance is the preceding minute's marked equity, including settled financing.
    held_ts = tape.t[j:out.end+1]
    for k in np.flatnonzero(np.diff(held_ts//1440)):
        day = int(held_ts[k+1]//1440)
        if day > state["day"]:
            state.update(day=day, day_open=pos["equity_before"]+pos["qty"]*out.marks[k])
    if out.reason == "boundary":
        mark = float(f.mc.ffill().iloc[-1])
        entry_fee = costs(c,"perp")[0]*out.entry
        state["marked_equity"] = pos["equity_before"]+pos["qty"]*(
            pos["side"]*(mark-out.entry)-entry_fee+out.funding)
        pos["last_checked"] = last
        return
    qty = pos["qty"]
    state["cash"] = pos["equity_before"] + qty*out.net
    state["marked_equity"] = state["cash"]
    state["last_exit"] = exit_t
    emit(db,"exit-"+pos["id"],exit_t,"exit",
         dict(reason=out.reason,reference=out.exit_ref,price=out.exit,fees=qty*out.fees,
              funding=qty*out.funding,spread=qty*c["half_spread"]*(out.ref+out.exit_ref),
              slippage=qty*c["slippage"]*(out.ref+out.exit_ref),pnl=qty*out.net,equity=state["cash"],
              ambiguous=out.ambiguous,overrun=bool(qty*out.net < -15-1e-8)),pos["id"])
    slot.close()


def paper_fill(db, state, slot, feed, now, c, version):
    order = slot.state["pending"]
    due = order["decision_t"]+c["entry_delay_minutes"]
    if due > now:
        return
    reason = "entry minute elapsed"
    if due == now:
        frame = feed.history(due-1,due+1)
        if due not in frame.index:
            return
        tape = Tape(frame,{})
        j = int(tape.t.searchsorted(due))
        reason = "invalid opening bracket or missing mark"
        if bracket_ok(tape,j,order["side"],order["stop"],order["target"]):
            rates = feed.settlements(due-1440,due)
            if not rates:
                raise ValueError("Public funding history unavailable at entry")
            room = state["cash"]-state["day_open"]+c["daily_loss"]
            sized = size(c,"perp",order["side"],tape.open[j],order["stop"],state["cash"],room,
                         order["p_win"],version,rates[max(rates)][0])
            reason = "risk, margin or order minimum"
            if sized:
                # Ignore the current candle's later prices when recording a fill.
                fee, friction = costs(c,"perp")
                entry = float(tape.open[j])*(1+order["side"]*friction)
                pos = dict(order,**sized,entry_t=due,entry_price=entry,equity_before=state["cash"],
                           next_funding=feed.snapshot().get("next_funding"))
                slot.fill(pos)
                mark = tape.mo[j] if np.isfinite(tape.mo[j]) else tape.mc[j-1]
                state["marked_equity"] = state["cash"] + sized["qty"]*(order["side"]*(mark-entry)-fee*entry)
                emit(db,"fill-"+order["id"],due,"fill",pos,order["id"])
                return
    slot.cancel()
    emit(db,"cancel-"+order["id"],now,"cancel",{"reason":reason},order["id"])


def tick(db, frozen, deploy, feed):
    c, version = frozen["config"], frozen["version"]
    db.execute("BEGIN IMMEDIATE")
    try:
        now = int(feed.now()//60)
        decision = now//c["decision_minutes"]*c["decision_minutes"]
        saved = db.execute("SELECT state FROM account WHERE id=1").fetchone()
        if saved:
            state = json.loads(saved[0])
            if state["artifact"] != deploy["freeze_sha256"]:
                raise ValueError("Paper account belongs to a different frozen model")
        else:
            state = {"artifact":deploy["freeze_sha256"],"cash":c["initial_equity"],"marked_equity":c["initial_equity"],
                     "day":now//1440,"day_open":c["initial_equity"],"last_decision":-1,"last_exit":-1,
                     "slot":{"pending":None,"active":None}}
            emit(db,"start",now,"start",dict(policy=deploy["policy"],**feed.snapshot()))
        slot = Slot(state["slot"])
        if slot.state["active"]:
            paper_position(db,state,slot,feed,now,c)
        if not slot.state["active"] and state["day"] < now//1440:
            state.update(day=now//1440,day_open=state["cash"])
        if slot.state["pending"]:
            paper_fill(db,state,slot,feed,now,c,version)
        if decision > state["last_decision"]:
            previous = state["last_decision"]
            width = c["decision_minutes"]
            if previous >= 0 and previous+width < decision:
                emit(db,"offline-"+str(decision),now,"unobserved_decisions",
                     {"first_missed":stamp(previous+width),"last_missed":stamp(decision-width),
                      "count":(decision-previous)//width-1})
            row = feed.signal_bar(decision,c)
            reason = "missing completed bar"
            order = probs = None
            if row is not None:
                order, probs, reason = predict(row,frozen["model"],version,c)
            current = int(feed.now()//60)
            if current >= decision+c["entry_delay_minutes"]:
                reason = "signal observed after entry deadline"
            elif deploy["policy"] == "cash":
                reason = "frozen candidate did not qualify"
            elif slot.state["pending"] or slot.state["active"] or decision <= state["last_exit"]:
                reason = "occupied"
            elif order:
                order.update(id=f"perp-{decision}",decision_t=decision)
                if not slot.reserve(order):
                    raise AssertionError("Failed to acquire single paper slot")
                emit(db,"reserve-"+order["id"],decision,"reserve",
                     dict(order,market_entry_minute=decision+c["entry_delay_minutes"],
                          expiry_minute=decision+c["entry_delay_minutes"]+c["hold_minutes"]),order["id"])
            info = {"bar_end_utc":stamp(decision),"observed_utc":stamp(current),"status":reason,
                    "regime":REGIMES[int(row.regime)] if row is not None and row.regime >= 0 else None,
                    "forecast":probs,"horizon_utc":stamp(decision+c["forecast_hours"]*60),
                    "candidate":order}
            # A late starter only records the missed opportunity at the actual observation time.
            emit(db,"decision-"+str(decision),current,"decision" if current==decision else "late_observation",info)
            state["last_decision"] = decision
        state["last_poll_utc"] = stamp(now)
        db.execute("INSERT OR REPLACE INTO account VALUES(1,?)",(json.dumps(state,allow_nan=False),))
        db.commit()
        return state
    except BaseException:
        db.rollback()
        raise


def status(sid):
    path = ROOT/"paper"/sid/"account.sqlite3"
    if not path.exists():
        return {"state":"not started"}
    with sqlite3.connect(path) as db:
        row = db.execute("SELECT state FROM account WHERE id=1").fetchone()
        n = db.execute("SELECT COUNT(*) FROM journal").fetchone()[0]
        return dict(json.loads(row[0]),journal_events=n) if row else {"state":"waiting for first public update"}


def paper(c,sid,once=False):
    from . import research, simulation
    from .history import code_key
    directory = ART/sid
    frozen, deploy = read_json(directory/"freeze.json"), read_json(directory/"deployment.json")
    engine = fingerprint([code_key(),digest(Path(research.__file__)),digest(Path(simulation.__file__))])
    if (deploy["freeze_sha256"] != digest(directory/"freeze.json") or frozen["config"] != c or frozen["engine"] != engine or
            deploy["policy"] != (frozen["version"] if deploy["walk"]["passed"] and deploy["final"]["passed"] else "cash")):
        raise ValueError("Frozen policy or qualification record mismatch")
    location = ROOT/"paper"/sid
    db = connect(location/"account.sqlite3")
    feed = PublicFeed(location)
    try:
        while True:
            try:
                state = tick(db,frozen,deploy,feed)
                print(f"{state['last_poll_utc']} policy={deploy['policy']} equity={state['marked_equity']:.2f}",flush=True)
            except (OSError,TimeoutError) as exc:
                if once:
                    raise
                print("Public feed retry:",str(exc),flush=True)
            if once:
                break
            time.sleep(10)
    except KeyboardInterrupt:
        print("Paper trading stopped.")
    finally:
        db.close()
