"""Restore the exact source set recorded by a pinned manifest, even after newer archives appear."""
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from .common import DATA, REPORT, atomic, digest, fingerprint, read_json, write_json
from .data import MARK, PRICE, archive, funding, month_path, normalise, rest_candles


def utc_minute(s):
    return int(pd.Timestamp(s).timestamp()//60)


def source_frame(info):
    market, key = info["market"], info["month"]
    begin, end = info["requested"]
    parts = {"klines":[], "markPriceKlines":[]}
    for s in info["sources"]:
        url = s["url"]
        kind = "markPriceKlines" if "markPriceKlines" in url else "klines"
        seen = []
        if url.endswith(".zip"):
            date_key = url.rsplit("BTCUSDT-1m-",1)[1][:-4]
            raw = archive(market,kind,date_key,seen)
            if raw is None or seen[0]["sha256"] != s["sha256"]:
                raise ValueError(f"Pinned archive unavailable or revised: {url}")
            part = normalise(raw,kind=="markPriceKlines",[])
        else:
            part = rest_candles(market,kind,utc_minute(s["begin"]),utc_minute(s["end_exclusive"]),seen)
            if seen[0]["raw_pages_sha256"] != s["raw_pages_sha256"]:
                raise ValueError(f"Pinned REST bytes changed: {url} {s['begin']}")
        if len(part):
            parts[kind].append(part)
    frames = {}
    for kind, group in parts.items():
        f = pd.concat(group) if group else normalise([],kind=="markPriceKlines")
        frames[kind] = f[~f.index.duplicated()].sort_index().loc[begin:end-1]
    frame = frames["klines"]
    if market=="perp":
        frame = frame.join(frames["markPriceKlines"])
    else:
        frame[MARK] = frame[PRICE].to_numpy()
    if len(frame) != info["rows"]:
        raise ValueError(f"Unexpected coverage: {market} {key}")
    return frame


def pinned_month(info):
    path = month_path(info["market"],info["month"])
    if path.exists() and digest(path)==info["local_sha256"]:
        return
    frame = source_frame(info)
    def verified(dest):
        frame.to_pickle(dest)
        if digest(dest) != info["local_sha256"]:
            raise ValueError(f"Local binary differs for {path.name}. Use the documented Python and dependency versions.")
    atomic(path,verified)
    write_json(path.with_suffix(".json"),info)


def restore(workers=5, path=None):
    m = read_json(path or REPORT/"data-manifest.json")
    if m["id"] != fingerprint({k:v for k,v in m.items() if k!="id"}):
        raise ValueError("Pinned manifest fingerprint mismatch")
    f = funding(m["contract_start"],m["end_exclusive"])
    if f["sha256"] != m["funding"]["sha256"]:
        raise ValueError("Pinned public funding history was revised")
    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(pinned_month,m["months"]))
    write_json(DATA/"discovery.json",{"klines":m["contract_start"],"markPriceKlines":m["mark_start"]})
    return m
