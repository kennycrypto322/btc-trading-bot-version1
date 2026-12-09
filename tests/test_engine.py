import unittest

import numpy as np
import pandas as pd

from trader.common import config
from trader.data import normalise, ranges
from trader.execution import Slot, Tape, maximum_notional, resolve, size
from trader.features import features, forecast_fit
from trader.models import fit_model, predict


def tape(t=(0, 1, 2, 3), price=100, events=None):
    f = pd.DataFrame({k: np.full(len(t), float(price)) for k in
                      "open high low close mo mh ml mc volume trades buy".split()}, index=t)
    result = Tape(f, events or {})
    for name in ("open", "high", "low", "ml"):
        setattr(result, name, getattr(result, name).copy())
    return result


class RiskAndExecution(unittest.TestCase):
    def setUp(self):
        self.c = config()
        self.zero = dict(self.c, fee_perp=0, half_spread=0, slippage=0, funding_floor=0,
                         min_notional=0, min_qty=0.000001, qty_step=0.000001)

    def test_both_sizing_examples(self):
        self.assertEqual(maximum_notional(15, .01, 0), 1500)
        self.assertAlmostEqual(maximum_notional(15, .01, .001), 1363.63636363636)
        for bps, expected in [(0, 1500), (.001, 1363.63636363636)]:
            sized = size(dict(self.zero, funding_floor=bps), "perp", 1, 100, 99,
                         1000, 45, .8, "A", 0)
            self.assertLessEqual(sized["notional"], expected+.000001)
            self.assertAlmostEqual(sized["notional"], expected, delta=.00011)
            self.assertLessEqual(sized["planned_risk"], 15)

    def test_funding_on_carried_position_only(self):
        x = tape(events={1: (.02, 100), 2: (.01, 105), 3: (-.005, 110)})
        for side in [-1, 1]:
            y = resolve(x, 1, side, 100-side*5, 100+side*5, self.zero, "perp", 3)
            self.assertAlmostEqual(y.net, side*(-1.05+.55))

    def test_ambiguity_and_open_gap(self):
        x = tape()
        x.high[2], x.low[2] = 103, 97
        y = resolve(x, 1, 1, 99, 102, self.zero, "perp", 3)
        self.assertEqual((y.ambiguous, y.exit_ref, y.reason), (True, 99, "stop"))
        x.open[2] = 98
        y = resolve(x, 1, 1, 99, 102, self.zero, "perp", 3)
        self.assertEqual((y.ambiguous, y.exit_ref), (False, 98))
        self.assertLess(y.net*15, -15)

    def test_open_target_precedes_later_low(self):
        x = tape()
        x.open[2], x.high[2], x.low[2] = 103, 104, 98
        y = resolve(x, 1, 1, 99, 102, self.zero, "perp", 3)
        self.assertEqual((y.reason, y.ambiguous), ("target", False))

    def test_stop_uses_trade_and_liquidation_uses_mark(self):
        x = tape()
        x.ml[2] = 45
        y = resolve(x, 1, 1, 99, 102, self.zero, "perp", 3, equity_per_btc=50)
        self.assertEqual(y.reason, "liquidation")

    def test_expiry_precedes_its_minute_extremes(self):
        x = tape()
        x.low[2], x.high[2] = 80, 120
        y = resolve(x, 1, 1, 99, 102, dict(self.zero, hold_minutes=1), "perp", 3)
        self.assertEqual(y.reason, "expiry")

    def test_missing_minutes_leave_position_exposed_to_reopening_gap(self):
        x = tape(t=(0,1,5,6))
        x.open[2], x.low[2] = 96, 95
        y = resolve(x,1,1,99,102,self.zero,"perp",6)
        self.assertTrue(y.gap)
        self.assertEqual((x.t[y.end],y.exit_ref,y.reason),(5,96,"stop"))
        self.assertLess(15*y.net,-15)

    def test_slot_competition_and_single_fill(self):
        slot = Slot()
        o = {"id": "one", "planned_risk": 15}
        self.assertTrue(slot.reserve(o))
        self.assertFalse(slot.reserve({"id": "other"}))
        with self.assertRaises(ValueError):
            slot.fill(o, complete=False)
        with self.assertRaises(ValueError):
            slot.fill(dict(o, planned_risk=20))
        slot.fill(o)
        fresh = Slot(dict(slot.state))
        self.assertFalse(fresh.reserve(o))
        with self.assertRaises(ValueError):
            fresh.fill(o)
        fresh.close()
        self.assertTrue(fresh.reserve({"id": "other"}))

    def test_equity_margin_minimum_and_daily_budget(self):
        self.assertIsNone(size(self.c, "perp", 1, 50000, 49900, 20, 45, .8, "A", 0))
        self.assertIsNone(size(self.c, "perp", 1, 50000, 49900, 1000, 0, .8, "A", 0))
        for side in [-1, 1]:
            v = size(self.c, "perp", side, 50000, 50000-side*125, 300, 3, .9, "D", .001)
            self.assertLessEqual(v["planned_risk"], 3)
            self.assertLessEqual(v["leverage"], 2)

    def test_timestamp_units_duplicates_and_gaps(self):
        a = [1700000040000, 100, 101, 99, 100, 1, 1700000099999, 100, 1, .5, 50, 0]
        b = a.copy()
        b[0], b[6] = a[0]*1000, a[6]*1000+999
        self.assertEqual(normalise([a]).index[0], normalise([b]).index[0])
        self.assertEqual(ranges([1, 2, 5], 0, 7), [(0, 1), (3, 5), (6, 7)])
        a[0] += 1
        with self.assertRaises(ValueError):
            normalise([a])

    def test_future_candle_mutation_preserves_features_forecast_and_decision(self):
        c = dict(self.c, decision_minutes=60)
        rng = np.random.default_rng(c["seed"])
        ix = np.arange(900)*60
        p = 100*np.exp(rng.normal(0, .006, len(ix)).cumsum())
        base = pd.DataFrame(dict(open=p, high=p*1.002, low=p*.998, close=p, volume=10,
                                 buy=6, trades=100, mc=p, complete=True, mark_ready=True), index=ix)
        changed = base.copy()
        changed.loc[ix[701]:, ["open","high","low","close","mc"]] *= 3
        b, z = features(base, c), features(changed, c)
        pd.testing.assert_frame_equal(b.loc[:ix[700]], z.loc[:ix[700]])
        model = {"forecast": forecast_fit(b, ix[700], c), "setups": {}}
        mutated = {"forecast": forecast_fit(z, ix[700], c), "setups": {}}
        self.assertEqual(model, mutated)
        for trial in range(8):
            entry = {"A": {}, "B": {}, "C": {}, "prior": [.65, .03, .01, .016]}
            model["setups"][str(trial)] = mutated["setups"][str(trial)] = entry
        decisions = [predict(r, model, "D", c) for r in b.loc[ix[650]:ix[700]].itertuples()]
        self.assertTrue(any(d[0] for d in decisions))
        self.assertEqual(decisions, [predict(r, mutated, "D", c) for r in z.loc[ix[650]:ix[700]].itertuples()])

    def test_purges_unresolved_training_and_validation(self):
        c = dict(self.c, min_training=1, min_validation=1, validation_days=1, fit_days=10)
        cutoff = 10000
        samples = pd.DataFrame([(1000, 0, 1300, 1, 2, .01, 0), (9000, 0, 9300, 1, 2, .01, 0),
                                (8500, 0, 8600, 1, 2, 1., 0), (9000, 0, 10001, 1, 2, 1., 0)],
                               columns="t trial exit_t side regime net vote".split())
        model, attempts = fit_model(samples, pd.DataFrame(), cutoff, [], c)
        self.assertEqual((attempts[0]["train"], attempts[0]["validation"]), (1, 1))
        self.assertAlmostEqual(model["setups"]["0"]["prior"][-1], .01)
