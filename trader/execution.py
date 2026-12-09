"""Shared bracket, sizing, settlement and liquidation rules. Unit cash flows are per BTC."""
from dataclasses import dataclass
import math

import numpy as np

from .data import MARK, TRADE


def maximum_notional(budget, stop_fraction, adverse_fraction):
    return budget / (stop_fraction + adverse_fraction)


def costs(c, market, stress=False):
    mult = c["stress_multiplier"] if stress else 1
    return c["fee_" + market] * mult, c["half_spread"] + c["slippage"] * mult


def size(c, market, side, ref, stop, equity, room, confidence, version, rate, stress=False):
    fee, friction = costs(c, market, stress)
    if not np.isfinite([ref, stop, equity, room, confidence, rate]).all() or ref <= 0 or stop <= 0 or side*(ref-stop) <= 0:
        return None
    budget = min(15.0, c["risk_cap"], room)
    if version == "D":
        budget = min(budget, c["risk_cap"] * min(1, max(.25, (confidence-.35)/.30)))
    if budget <= 0 or equity <= 0:
        return None
    entry = ref*(1+side*friction)
    stop_fill = stop*(1-side*friction)
    carry = (max(c["funding_floor"], abs(rate))*math.ceil(c["hold_minutes"]/480)*max(ref, stop)
             if market == "perp" else ref*c["proxy_apr"]*c["hold_minutes"]/(365*1440))
    distance = abs(ref-stop)
    adverse = friction*(ref+stop) + fee*(entry+stop_fill) + carry
    unit_risk = distance + adverse
    raw = min(maximum_notional(budget, distance/ref, adverse/ref)/ref, c["max_notional"]/entry,
              equity/(entry*(1/c["max_leverage"] + fee)))
    qty = math.floor(raw/c["qty_step"])*c["qty_step"]
    if qty < c["min_qty"] or qty*entry < c["min_notional"]:
        return None
    return {"qty": qty, "chosen_risk": budget, "planned_risk": qty*unit_risk,
            "notional": qty*entry, "leverage": qty*entry/equity}


class Slot:
    """The single entry reservation and its one indivisible fill."""
    def __init__(self, state=None):
        self.state = state or {"pending": None, "active": None}
        if self.state["pending"] and self.state["active"]:
            raise ValueError("Two simultaneous trades")

    def reserve(self, order):
        if self.state["active"] or self.state["pending"]:
            return False
        self.state["pending"] = order
        return True

    def fill(self, position, *, complete=True):
        if (not complete or self.state["active"] or not self.state["pending"] or
                self.state["pending"]["id"] != position["id"] or not 0 < position["planned_risk"] <= 15.000000001):
            raise ValueError("Invalid single-fill transition")
        self.state.update(pending=None, active=position)

    def cancel(self):
        self.state["pending"] = None

    def close(self):
        self.state.update(pending=None, active=None)


class Tape:
    def __init__(self, frame, events):
        self.t = frame.index.to_numpy(dtype="int64")
        for key in TRADE + MARK:
            setattr(self, key, frame[key].to_numpy(dtype="float64"))
        self.events = events
        self.cash_rate = np.zeros(len(frame))
        self.unknown = np.zeros(len(frame), dtype=bool)
        if not len(frame):
            return
        for t, (rate, mark) in events.items():
            if self.t[0] <= t <= self.t[-1]:
                j = self.t.searchsorted(t)
                settled = mark or (self.mo[j] if self.t[j] == t else np.nan)
                self.unknown[j] |= not np.isfinite(settled)
                if np.isfinite(settled):
                    self.cash_rate[j] += rate*settled


@dataclass
class Outcome:
    start: int
    end: int
    ref: float
    exit_ref: float
    entry: float
    exit: float
    fees: float
    funding: float
    financing: float
    friction: float
    net: float
    reason: str
    ambiguous: bool
    gap: bool
    marks: object = None


def bracket_ok(tape, j, side, stop, target):
    return (j < len(tape.t) and side*(tape.open[j]-stop) > 0 and
            side*(target-tape.open[j]) > 0 and j > 0 and np.isfinite(tape.mc[j-1]) and
            tape.t[j-1] == tape.t[j]-1)


def resolve(tape, j, side, stop, target, c, market, boundary, equity_per_btc=None,
            stress=False, early=None, marks=False):
    """Resolve an accepted entry. Boundary is the known final minute (close auction)."""
    ts = tape.t
    t0, ref = int(ts[j]), tape.open[j]
    due = t0 + c["hold_minutes"]
    if early is not None:
        due = min(due, early)
    last = min(len(ts)-1, int(ts.searchsorted(due)), int(ts.searchsorted(boundary, side="right"))-1)
    if last < j:
        raise ValueError("Position outside the permitted study window")
    k = slice(j, last+1)
    fee, slip = costs(c, market, stress)
    entry = ref*(1+side*slip)
    # Carried positions settle before all boundary orders. A new entry misses that settlement.
    transfers = tape.cash_rate[k].copy()
    transfers[0] = 0
    funding = -side*np.cumsum(transfers)
    finance = (-ref*c["proxy_apr"]*(ts[k]-t0)/(365*1440) if market == "spot"
               else np.zeros(len(transfers)))
    stop_hit = tape.low[k] <= stop if side == 1 else tape.high[k] >= stop
    target_hit = tape.high[k] >= target if side == 1 else tape.low[k] <= target
    adverse = tape.ml[k] if side == 1 else tape.mh[k]
    liq = np.zeros(len(transfers), dtype=bool)
    if equity_per_btc is not None:
        liq = equity_per_btc-entry*fee+side*(adverse-entry)+funding+finance <= c["maintenance"]*adverse
    timed = ts[k] >= due
    # Scheduled market exit trades at the open. Later extremes in its minute cannot trigger orders.
    triggered = stop_hit | target_hit | liq | timed
    at = int(np.argmax(triggered)) if triggered.any() else last-j
    end = j+at
    op = tape.open[end]
    ambiguous = False
    if timed[at]:
        price, reason = op, "early" if early is not None and due == early else "expiry"
    elif liq[at]:
        price, reason = min(op, adverse[at]) if side == 1 else max(op, adverse[at]), "liquidation"
    elif stop_hit[at]:
        price, reason = min(op, stop) if side == 1 else max(op, stop), "stop"
        ambiguous = bool(target_hit[at] and side*(op-stop) > 0 and side*(target-op) > 0)
        if side*(op-target) >= 0:
            price, reason = target, "target"
    elif target_hit[at]:
        price, reason = target, "target"
    else:
        price, reason = tape.close[end], "boundary"
    if tape.unknown[j+1:end+1].any():
        raise ValueError("Open position crossed a funding event without a verified settlement mark")
    exit_fill = price*(1-side*slip)
    fees = fee*(entry+exit_fill) + (c["liquidation_fee"]*exit_fill if reason == "liquidation" else 0)
    net = side*(exit_fill-entry)-fees+funding[at]+finance[at]
    series = None
    if marks:
        valuation = tape.mc[j:end+1].copy()
        if not np.isfinite(valuation).all():
            for i in range(len(valuation)):
                if not np.isfinite(valuation[i]):
                    valuation[i] = valuation[i-1] if i else tape.mc[j-1]
        series = side*(valuation-entry)-fee*entry+funding[:at+1]+finance[:at+1]
        series[-1] = net
    return Outcome(j, end, ref, price, entry, exit_fill, fees, funding[at], finance[at],
                   slip*(ref+price), net, reason, ambiguous, bool(np.any(np.diff(ts[j:end+1]) > 1)), series)
