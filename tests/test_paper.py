import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

from trader.common import config
from trader.execution import Tape, resolve
from trader.paper import connect, tick


class Feed:
    def __init__(self):
        self.start = self.t = 28800000
        self.hit = None

    def now(self):
        return self.t*60+2

    def snapshot(self):
        return {"mark":100.,"next_funding":self.start+480}

    def signal_bar(self,t,c):
        return SimpleNamespace(regime=1,state=0,mark_ready=True,close=100.,atr=1.,
                               pullback=1,breakout=-1,reversion=0,pressure=0)

    def history(self,a,b):
        f = pd.DataFrame(100., index=range(a,b), columns="open high low close volume trades buy mo mh ml mc".split())
        if self.hit in f.index:
            f.loc[self.hit,"low"] = 97.
        return f

    def settlements(self,start,end):
        return {t:(.0001,100.) for t in [self.start-480,self.start+480] if start<=t<end}


class PaperRestart(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name)/"acct.sqlite"
        self.feed = Feed()
        c = config()
        look = {"prior":[.6,.02,.01,.008],"A":{},"B":{},"C":{}}
        model = {"forecast":np.full((6,4,6),1/6).tolist(),"setups":{"0":look,"2":look}}
        self.frozen = {"config":c,"version":"A","model":model}
        self.deploy = {"policy":"A","freeze_sha256":"test"}

    def tearDown(self):
        self.tmp.cleanup()

    def poll(self):
        db = connect(self.path)
        try:
            return tick(db,self.frozen,self.deploy,self.feed)
        finally:
            db.close()

    def journal(self):
        db = connect(self.path)
        try:
            return [(k,json.loads(d)) for k,d in db.execute("SELECT kind,details FROM journal ORDER BY rowid")]
        finally:
            db.close()

    def test_restart_pending_active_exit_and_competing_setups(self):
        self.assertEqual(self.poll()["slot"]["pending"]["trial"],0)
        self.assertEqual(self.poll()["slot"]["pending"]["trial"],0)
        self.feed.t += 1
        pos = self.poll()["slot"]["active"]
        self.assertLessEqual(pos["planned_risk"],15)
        self.assertEqual(self.poll()["slot"]["active"]["id"],pos["id"])
        self.feed.t = self.feed.start+60
        self.assertIsNotNone(self.poll()["slot"]["active"])
        self.feed.hit = self.feed.t+1
        self.feed.t += 2
        closed = self.poll()
        self.assertIsNone(closed["slot"]["active"])
        self.assertEqual(closed["cash"],self.poll()["cash"])
        tape = Tape(self.feed.history(pos["entry_t"]-1,self.feed.t+1),{})
        expected = resolve(tape,1,1,pos["stop"],pos["target"],self.frozen["config"],"perp",self.feed.t,
                           pos["equity_before"]/pos["qty"])
        self.assertAlmostEqual(closed["cash"],1000+pos["qty"]*expected.net)
        kinds = [k for k,d in self.journal()]
        for kind in ("reserve","fill","exit"):
            self.assertEqual(kinds.count(kind),1)

    def test_missed_pending_entry_cancels_and_cash_policy_observes(self):
        self.poll()
        self.feed.t += 3
        self.assertEqual(self.poll()["slot"],{"pending":None,"active":None})
        self.deploy["policy"] = "cash"
        self.feed.t = self.feed.start+60
        self.poll()
        self.assertEqual(self.journal()[-1][1]["status"],"frozen candidate did not qualify")
        self.assertFalse(any(k=="fill" for k,d in self.journal()))

    def test_simultaneous_pollers_share_one_reservation(self):
        self.poll()
        self.feed.t += 1
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _:self.poll(),range(2)))
        self.assertEqual(results[0]["slot"]["active"]["id"],results[1]["slot"]["active"]["id"])
        self.assertEqual(sum(k=="fill" for k,d in self.journal()),1)
