import hashlib
import json
import os
import subprocess
import tempfile
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd


ROOT = Path.cwd()
DATA = ROOT / "data"
WORK = ROOT / "work"
OUT = ROOT / "outputs"
REPORT = ROOT / "reports"
ART = ROOT / "artifacts"
REGIMES = ["orderly uptrend", "choppy uptrend", "orderly downtrend",
           "choppy downtrend", "quiet consolidation", "volatile sideways"]
FAMILIES = ["pullback", "breakout", "reversion", "pressure"]
VERSIONS = "ABCD"


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf8"))


def atomic(path, writer):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, suffix=".tmp", delete=False) as handle:
        tmp = Path(handle.name)
    try:
        writer(tmp)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def write_json(path, obj):
    def scalar(x):
        if isinstance(x, np.generic):
            return x.item()
        raise TypeError(str(type(x)))
    atomic(path, lambda p: p.write_text(json.dumps(obj, indent=2, allow_nan=False,
                                                  default=scalar) + "\n", encoding="utf8"))


def digest(path):
    with open(path, "rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def fingerprint(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def revision():
    return subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()


def minute(value):
    return int(pd.Timestamp(value, tz="UTC").timestamp() // 60)


def stamp(t):
    return datetime.fromtimestamp(int(t) * 60, UTC).strftime("%Y-%m-%dT%H:%MZ")


def config(path="config/phase1.json"):
    c = read_json(path)
    if (c["symbol"] != "BTCUSDT" or c["max_open_trades"] != 1 or
            not 0 < c["risk_cap"] <= 15 or c["decision_minutes"] <= 0 or
            1440 % c["decision_minutes"] or c["forecast_hours"] <= 0 or
            (c["forecast_hours"] * 60) % c["decision_minutes"] or
            c["entry_delay_minutes"] != 1 or c["hold_minutes"] < 1 or
            c["trial_count"] != len(FAMILIES) * len(c["stop_atr"])):
        raise ValueError("Invalid symbol, risk, time grid or registered trial budget")
    return c
