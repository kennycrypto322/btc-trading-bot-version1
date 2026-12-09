from array import array
from bisect import bisect_right

import numpy as np

from .common import REGIMES, stamp
from .execution import Slot, bracket_ok, resolve, size
from .history import month_of_day
from .models import hold_key, predict


class Account:
    def __init__(self, start, c):
        self.start = start
        self.initial = self.cash = float(c["initial_equity"])
        self.ts = array("q", [start-1])
        self.eq = array("d", [self.cash])
        self.days = {}
        self.ledger = []
        self.decisions = []
        self.hold_decisions = []
        self.peak_open = 0
        self.slot = Slot()
        self.busy_through = -1
        self.first_signal = None

    def room(self, t, c):
        base = self.days.setdefault(t//1440, self.cash)
        return self.cash - base + c["daily_loss"]

    def book(self, tape, out, sized):
        ts = tape.t[out.start:out.end+1]
        eq = self.cash + sized["qty"] * out.marks
        self.days.setdefault(int(ts[0]//1440), self.cash)
        for i in np.flatnonzero(np.diff(ts//1440)):
            self.days[int(ts[i+1]//1440)] = float(eq[i])
        self.ts.frombytes(np.asarray(ts, dtype="int64").tobytes())
        self.eq.frombytes(np.asarray(eq, dtype="float64").tobytes())
        self.cash = float(eq[-1])
        self.busy_through = int(ts[-1])


def pair_exit(h, tape, j, order, model, baseline, equity_per_btc, stress, rows, c, diagnostics):
    t = order["decision_t"]
    e = int(tape.t[baseline.end])
    s = order["side"]
    for d in range(t+c["decision_minutes"], e, c["decision_minutes"]):
        r = rows.get(d)
        due = d+c["entry_delay_minutes"]
        if r is None or not np.isfinite(r.r1) or due > e or due >= tape.t[j]+c["hold_minutes"]:
            continue
        k = tape.t.searchsorted(due)
        if k >= len(tape.t) or tape.t[k] != due:
            continue
        cell = hold_key(s*(r.close-baseline.entry) < 0, s*r.r1 < 0,
                        tape.t[j]+c["hold_minutes"]-due, c)
        count, ev = model["continuation"].get(cell, (0, None))
        diagnostics.append((order["id"], d, cell, count, ev))
        if ev is not None and ev < 0:
            return resolve(tape, j, s, order["stop"], order["target"], c, h.market, h.boundary,
                           equity_per_btc, stress, early=due)
    return baseline


def simulate(h, models, schedule, start, end, account, c, stress=False, paired=False):
    cutoffs = sorted(models)
    choices = sorted(schedule)
    bars = h.b[(h.b.index >= start) & (h.b.index < end)]
    rows = {int(r.Index): r for r in bars.itertuples()}
    for t, row in rows.items():
        if t <= account.busy_through:
            account.decisions.append((t, "occupied", None))
            continue
        account.slot.close()
        m = models[cutoffs[bisect_right(cutoffs, t)-1]]
        v = schedule[choices[bisect_right(choices, t)-1]]
        order, _, why = predict(row, m, v, c)
        t0 = t+c["entry_delay_minutes"]
        if order is None or t0 > h.boundary:
            account.decisions.append((t, why if order is None else "boundary", None))
            continue
        if account.first_signal is None:
            account.first_signal = t
        order.update(id=f"{h.market}-{t}", decision_t=t)
        if not account.slot.reserve(order):
            raise AssertionError("Duplicate reservation")
        tape = h.tape(month_of_day(t0//1440))
        j = int(tape.t.searchsorted(t0))
        if (j >= len(tape.t) or tape.t[j] != t0 or
                not bracket_ok(tape, j, order["side"], order["stop"], order["target"])):
            account.slot.cancel()
            account.decisions.append((t, "missed entry or invalid bracket", order["trial"]))
            continue
        sized = size(c, h.market, order["side"], tape.open[j], order["stop"], account.cash,
                     account.room(t0, c), order["p_win"], v, h.last_rate(t0), stress)
        if sized is None:
            account.slot.cancel()
            account.decisions.append((t, "risk, margin or order minimum", order["trial"]))
            continue
        account.slot.fill(dict(id=order["id"], planned_risk=sized["planned_risk"]))
        account.peak_open = max(account.peak_open, int(bool(account.slot.state["active"])))
        account.decisions.append((t, "filled", order["trial"]))
        qty = sized["qty"]
        equity_per_btc = account.cash/qty
        out = resolve(tape, j, order["side"], order["stop"], order["target"], c, h.market,
                      h.boundary, equity_per_btc, stress, marks=True)
        alt = pair_exit(h, tape, j, order, m, out, equity_per_btc, stress, rows, c,
                        account.hold_decisions) if paired else out
        prev = account.cash
        account.book(tape, out, sized)
        slippage = qty*(out.ref+out.exit_ref)*c["slippage"]*(c["stress_multiplier"] if stress else 1)
        record = dict(order)
        record.pop("probs")
        record.update({f"p_{label.replace(' ', '_')}": p for label, p in zip(REGIMES, order["probs"])})
        record.update(sized, trade_id=order["id"], market=h.market, version=v, decision_utc=stamp(t),
                      entry_t=t0, entry_utc=stamp(t0), exit_t=account.busy_through, exit_utc=stamp(account.busy_through),
                      signal_close=row.close, entry_reference=out.ref, entry_price=out.entry,
                      exit_reference=out.exit_ref, exit_price=out.exit, exit_reason=out.reason,
                      ambiguous=out.ambiguous, data_gap=out.gap, fees=qty*out.fees,
                      slippage=slippage, spread=qty*out.friction-slippage, funding=qty*out.funding,
                      financing=qty*out.financing, pnl=qty*out.net, equity_before=prev, equity=account.cash,
                      paired_exit_t=int(tape.t[alt.end]), paired_exit=alt.reason, paired_pnl=qty*alt.net)
        over = record["pnl"] < -15-1e-8
        record["overrun_cause"] = ("liquidation" if out.reason == "liquidation" else
                                   "gap through stop" if order["side"]*(out.exit_ref-order["stop"]) < 0 else
                                   "settlement or exit costs beyond allowance") if over else ""
        account.ledger.append(record)
    # A bracket is resolved through its last permissible minute even when no further signal follows.
    if account.busy_through <= h.boundary and end > account.busy_through:
        account.slot.close()


def metrics(account, start, end):
    ts = np.frombuffer(account.ts, dtype="int64")
    eq = np.frombuffer(account.eq, dtype="float64")
    a, z = ts.searchsorted([start, end])
    first = float(eq[max(0, a-1)])
    values = np.r_[first, eq[a:z]]
    peak = np.maximum.accumulate(values)
    dd = peak-values
    trades = [r for r in account.ledger if start <= r["exit_t"] < end]
    wins = [r["pnl"] for r in trades if r["pnl"] > 0]
    losses = [r["pnl"] for r in trades if r["pnl"] < 0]
    edges = np.arange(start//1440+1, (end-1)//1440+2)*1440
    daily = eq[np.maximum(0, ts.searchsorted(np.minimum(edges, end))-1)]
    daily_pnl = np.diff(np.r_[first, daily])
    n = len(trades)
    return {"begin": first, "end": float(values[-1]), "net": float(values[-1]-first),
            "net_pct": float(100*(values[-1]/first-1)), "dd": float(dd.max()),
            "dd_pct": float((100*dd/peak).max()), "worst_day": float(daily_pnl.min()) if len(daily_pnl) else 0.,
            "worst_day_utc": stamp(start//1440*1440+int(daily_pnl.argmin())*1440)[:10] if len(daily_pnl) else None,
            "worst_trade": min((r["pnl"] for r in trades), default=None), "trades": n,
            "win_rate": len(wins)/n if n else None, "average_win": float(np.mean(wins)) if wins else None,
            "average_loss": float(np.mean(losses)) if losses else None,
            **{k: sum(r[k] for r in trades) for k in ("fees", "slippage", "spread", "funding", "financing")},
            "overruns": sum(bool(r["overrun_cause"]) for r in trades), "ambiguities": sum(r["ambiguous"] for r in trades),
            "max_planned_risk": max((r["planned_risk"] for r in trades), default=0.),
            "peak_open": int(n > 0 or a < z and np.any(ts[a:z] >= start)),
            "first_fill": trades[0]["entry_utc"] if trades else None,
            "first_eligible_signal": stamp(account.first_signal) if account.first_signal is not None and start <= account.first_signal < end else None}
