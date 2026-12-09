"""Official Binance archives and public REST backfill. Times on disk are UTC minutes."""
import hashlib
import io
import json
import math
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from functools import lru_cache

import numpy as np
import pandas as pd

from .common import DATA, REPORT, atomic, digest, fingerprint, minute, read_json, stamp, write_json


ARCHIVE = "https://data.binance.vision/data"
FAPI = "https://fapi.binance.com/fapi/v1"
SPOT = "https://data-api.binance.vision/api/v3"
PRICE = ["open", "high", "low", "close"]
TRADE = PRICE + ["volume", "trades", "buy"]
MARK = ["mo", "mh", "ml", "mc"]
_rate_lock = threading.Lock()
_next_request = 0.0


def fetch(url, missing=False):
    global _next_request
    for attempt in range(6):
        if url.startswith(FAPI):
            with _rate_lock:
                delay = max(0, _next_request - time.monotonic())
                _next_request = time.monotonic() + delay + 0.22
            time.sleep(delay)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "BTC-Phase1-public-research/1"})
            with urllib.request.urlopen(req, timeout=35) as res:
                return res.read()
        except urllib.error.HTTPError as exc:
            if missing and exc.code == 404:
                return None
            if exc.code not in (418, 429, 500, 502, 503, 504) or attempt == 5:
                raise
            time.sleep(max(float(exc.headers.get("Retry-After", 0)), 2**attempt))
        except (OSError, TimeoutError):
            if attempt == 5:
                raise
            time.sleep(2**attempt)


def api(path, base=FAPI, **params):
    url = base + "/" + path + "?" + urllib.parse.urlencode(params)
    return json.loads(fetch(url))


def archive(market, kind, key, sources):
    period = "monthly" if len(key) == 7 else "daily"
    folder = "spot" if market == "spot" else "futures/um"
    suffix = f"{folder}/{period}/{kind}/BTCUSDT/1m/BTCUSDT-1m-{key}.zip"
    url = f"{ARCHIVE}/{suffix}"
    path = DATA / "raw" / suffix
    checksum = path.with_suffix(".zip.CHECKSUM")
    if not checksum.exists():
        value = fetch(url + ".CHECKSUM", missing=True)
        if value is None:
            return None
        atomic(checksum, lambda p: p.write_bytes(value))
    expected = checksum.read_text().split()[0].lower()
    if not path.exists() or digest(path) != expected:
        payload = fetch(url)
        if hashlib.sha256(payload).hexdigest() != expected:
            raise ValueError(f"SHA-256 mismatch: {url}")
        atomic(path, lambda p: p.write_bytes(payload))
    sources.append({"url": url, "sha256": expected})
    with zipfile.ZipFile(path) as z, z.open(z.namelist()[0]) as f:
        head = f.readline()
        f.seek(0)
        return pd.read_csv(f, header=None, skiprows=int(not head[:1].isdigit()))


def ranges(values, start, end):
    """Half-open gaps without allocating a full minute grid."""
    v = np.asarray(values, dtype="int64")
    v = v[(v >= start) & (v < end)]
    edges = np.r_[start - 1, v, end]
    i = np.flatnonzero(np.diff(edges) > 1)
    return [(int(edges[j] + 1), int(edges[j + 1])) for j in i]


def normalise(rows, mark=False, rejected=None):
    if rows is None or len(rows) == 0:
        return pd.DataFrame(columns=MARK if mark else TRADE, index=pd.Index([], dtype="int64"))
    raw = pd.DataFrame(rows)
    opened = raw.iloc[:, 0].to_numpy(dtype="int64")
    divisor = np.where(opened >= 10**15, 60000000, 60000)
    closed = raw.iloc[:, 6].to_numpy(dtype="int64")
    valid = (opened % divisor == 0) & (closed // divisor == opened // divisor)
    if not valid.all():
        if rejected is None:
            raise ValueError("Misaligned Binance candle timestamps")
        rejected.append({"count": int((~valid).sum()), "first_raw": int(opened[~valid][0]),
                         "last_raw": int(opened[~valid][-1])})
        raw = raw.loc[valid]
        opened, divisor = opened[valid], divisor[valid]
    ix = [1, 2, 3, 4] if mark else [1, 2, 3, 4, 5, 8, 9]
    frame = raw.iloc[:, ix].astype("float64")
    frame.columns = MARK if mark else TRADE
    frame.index = opened // divisor
    a = frame.to_numpy()
    if (not np.isfinite(a).all() or (a[:, :4] <= 0).any() or
            (a[:, 1] < np.maximum(a[:, 0], a[:, 3])).any() or
            (a[:, 2] > np.minimum(a[:, 0], a[:, 3])).any() or (a[:, 4:] < 0).any()):
        raise ValueError("Invalid OHLC or volume")
    return frame


def rest_candles(market, kind, begin, end, sources):
    base = SPOT if market == "spot" else FAPI
    cursor = begin
    frames = []
    h = hashlib.sha256()
    rejected = []
    while cursor < end:
        params = dict(symbol="BTCUSDT", interval="1m", startTime=cursor * 60000,
                      endTime=end * 60000 - 1, limit=1000 if market == "spot" else 1500)
        url = f"{base}/{kind}?" + urllib.parse.urlencode(params)
        cached = DATA / "rest" / (hashlib.sha256(url.encode()).hexdigest() + ".json")
        if not cached.exists():
            blob = fetch(url)
            atomic(cached, lambda p: p.write_bytes(blob))
        blob = cached.read_bytes()
        rows = json.loads(blob)
        h.update(blob)
        if not rows:
            break
        f = normalise(rows, kind == "markPriceKlines", rejected)
        if len(f):
            frames.append(f)
        nxt = int(rows[-1][0]) // 60000 + 1
        if nxt <= cursor:
            raise ValueError("REST cursor did not advance")
        cursor = nxt
    sources.append({"url": base + "/" + kind, "begin": stamp(begin), "end_exclusive": stamp(end),
                    "raw_pages_sha256": h.hexdigest(), "off_grid_rejected": rejected})
    return pd.concat(frames) if frames else normalise([], kind == "markPriceKlines")


def month_path(market, key):
    return DATA / "minutes" / f"{market}-{key}.pkl"


def load_month(job):
    market, key, begin, end, mark_start = job
    path = month_path(market, key)
    meta = path.with_suffix(".json")
    if path.exists() and meta.exists():
        info = read_json(meta)
        if info["requested"] == [begin, end] and digest(path) == info["local_sha256"]:
            return info
    sources, gaps, duplicate_counts = [], {}, {}
    frames = []
    for kind in (["klines"] if market == "spot" else ["klines", "markPriceKlines"]):
        is_mark = kind == "markPriceKlines"
        start = max(begin, mark_start) if is_mark else begin
        parts = []
        if start < end:
            raw = archive(market, kind, key, sources)
            if raw is not None:
                rejected = []
                parts.append(normalise(raw, is_mark, rejected))
                if rejected:
                    sources[-1]["off_grid_rejected"] = rejected
            elif key >= "2020-01":
                for day in range(start // 1440 * 1440, end, 1440):
                    daily = archive(market, kind, stamp(day)[:10], sources)
                    if daily is not None:
                        parts.append(normalise(daily, is_mark))
            observed = np.unique(np.concatenate([f.index for f in parts])) if parts else []
            for a, b in ranges(observed, start, end):
                parts.append(rest_candles(market, kind, a, b, sources))
        frame = pd.concat([f for f in parts if len(f)]) if any(len(f) for f in parts) else normalise([], is_mark)
        duplicates = frame.index.duplicated(keep=False)
        duplicate_counts[kind] = int(frame.index.duplicated().sum())
        if duplicates.any() and frame[duplicates].groupby(level=0).nunique().max().max() > 1:
            raise ValueError(f"Conflicting duplicate in {key} {kind}")
        frame = frame[~frame.index.duplicated()].sort_index().loc[begin:end - 1]
        gaps[kind] = [[stamp(a), stamp(b)] for a, b in ranges(frame.index, begin, end)]
        frames.append(frame)
    frame = frames[0] if market == "spot" else frames[0].join(frames[1])
    if market == "spot":
        frame[MARK] = frame[PRICE].to_numpy()
    atomic(path, lambda p: frame.to_pickle(p))
    info = {"market": market, "month": key, "requested": [begin, end], "rows": len(frame),
            "first": stamp(frame.index[0]) if len(frame) else None,
            "last": stamp(frame.index[-1]) if len(frame) else None,
            "duplicates": duplicate_counts, "gaps_end_exclusive": gaps, "sources": sources,
            "local_sha256": digest(path)}
    write_json(meta, info)
    return info


def funding(begin, end):
    path = DATA / "funding" / f"{begin}-{end}.json"
    if not path.exists():
        cursor = begin * 60000
        rows = []
        while cursor < end * 60000:
            batch = api("fundingRate", symbol="BTCUSDT", startTime=cursor, endTime=end*60000-1, limit=1000)
            if not batch:
                break
            rows.extend(batch)
            nxt = int(batch[-1]["fundingTime"]) + 1
            if nxt <= cursor:
                raise ValueError("Funding cursor did not advance")
            cursor = nxt
        write_json(path, rows)
    rows = read_json(path)
    ts = np.array([int(r["fundingTime"]) for r in rows], dtype="int64")
    if len(ts) == 0 or np.any(np.diff(ts // 60000) <= 0) or ts[0] < begin*60000 or ts[-1] >= end*60000:
        raise ValueError("Funding event coverage, order or duplicates invalid")
    if any(not math.isfinite(float(r["fundingRate"])) for r in rows):
        raise ValueError("Invalid funding rate")
    return {"source": FAPI + "/fundingRate", "path": str(path.relative_to(DATA)), "sha256": digest(path),
            "rows": len(ts), "first_ms": int(ts[0]), "last_ms": int(ts[-1]),
            "intervals_over_8h_1m": [[int(ts[i]), int(ts[i+1])] for i in np.flatnonzero(np.diff(ts) > 28860000)]}


def download(c, end_day=None, workers=5):
    discovery = DATA / "discovery.json"
    if not discovery.exists():
        start = minute(c["run_a_start"]) * 60000
        first = {k: int(api(k, symbol="BTCUSDT", interval="1m", startTime=start, limit=1)[0][0]) // 60000
                 for k in ("klines", "markPriceKlines")}
        write_json(discovery, first)
    first = read_json(discovery)
    today = minute(datetime.now(UTC).date().isoformat())
    end = minute(end_day) + 1440 if end_day else today
    if end > today:
        raise ValueError("End day must be fully completed in UTC")
    while True:
        last = end * 60000 - 1
        good = all((rows := api(k, symbol="BTCUSDT", interval="1m", startTime=last-59999,
                                endTime=last, limit=1)) and rows[0][0] == last-59999
                   for k in ("klines", "markPriceKlines"))
        events = api("fundingRate", symbol="BTCUSDT", startTime=(end-480)*60000, endTime=last, limit=10)
        if good and events:
            break
        if end_day or end <= first["markPriceKlines"]:
            raise ValueError("Incomplete end-day trade, mark or settlement coverage")
        end -= 1440
    switch = first["klines"]
    jobs = []
    for market, a, b in [("spot", minute(c["warmup_start"]), switch), ("perp", switch, end)]:
        while a < b:
            key = stamp(a)[:7]
            next_month = int((pd.Timestamp(key+"-01", tz="UTC") + pd.offsets.MonthBegin()).timestamp() // 60)
            jobs.append((market, key, a, min(next_month, b), first["markPriceKlines"]))
            a = next_month
    fund = funding(switch, end)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        items = []
        for info in pool.map(load_month, jobs):
            items.append(info)
            print(info["market"], info["month"], info["rows"], flush=True)
    manifest = {"schema": 1, "symbol": "BTCUSDT", "timezone": "UTC", "unit": "UTC minute since epoch",
                "end_day": stamp(end-1)[:10], "end_exclusive": end, "contract_start": switch,
                "mark_start": first["markPriceKlines"], "funding": fund, "months": items}
    manifest["id"] = fingerprint(manifest)
    write_json(REPORT / "data-manifest.json", manifest)
    return manifest


@lru_cache(maxsize=4)
def candles(market, key):
    return pd.read_pickle(month_path(market, key))


def settlements(m):
    info = m["funding"]
    path = DATA / info["path"]
    if digest(path) != info["sha256"]:
        raise ValueError("Funding cache differs from manifest")
    return {int(r["fundingTime"]) // 60000: (float(r["fundingRate"]), float(r.get("markPrice") or 0))
            for r in read_json(path)}
