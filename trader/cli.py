import argparse
import json
import os

from .common import ART, OUT, REPORT, config, read_json, write_json


def main():
    parser = argparse.ArgumentParser(prog="trader", description="BTCUSDT historical research and forward paper trading")
    parser.add_argument("--config", default="config/phase1.json")
    sub = parser.add_subparsers(dest="command", required=True)
    d = sub.add_parser("download", help="Download or resume official market history")
    dates = d.add_mutually_exclusive_group()
    dates.add_argument("--end", help="Inclusive UTC day, YYYY-MM-DD (default latest verified completed day)")
    dates.add_argument("--pinned", nargs="?", const=str(REPORT/"data-manifest.json"), metavar="MANIFEST",
                       help="Restore the current manifest or a specified archived JSON manifest")
    d.add_argument("--workers", type=int, default=5)
    r = sub.add_parser("research", help="Resume registered trials, freeze the selection and evaluate")
    r.add_argument("--workers", type=int, default=min(4, os.cpu_count() or 1))
    r.add_argument("--development-only", action="store_true", help="Stop after writing the pre-holdout freeze")
    sub.add_parser("report", help="Regenerate compact reports and detailed ledgers")
    sub.add_parser("audit", help="Reconcile accounts and independently trace raw prices")
    p = sub.add_parser("paper", help="Run the frozen policy on public Binance prices")
    p.add_argument("--once", action="store_true", help="Poll once and return")
    sub.add_parser("status", help="Show local study and forward paper status")
    a = parser.parse_args()
    c = config(a.config)
    if a.command == "download":
        from .data import download
        from .replay import restore
        path = REPORT/"data-manifest.json"
        previous = read_json(path) if path.exists() else None
        manifest = restore(a.workers,a.pinned) if a.pinned else download(c, a.end, a.workers)
        if previous and previous["id"] != manifest["id"]:
            write_json(REPORT/"manifests"/(previous["id"]+".json"),previous)
        if a.pinned and (not previous or previous["id"]!=manifest["id"]):
            write_json(path,manifest)
        print("Verified through", manifest["end_day"])
        return
    if a.command == "research":
        from .research import research
        print(research(c, a.workers, a.development_only))
        return
    from .research import study_id
    path = REPORT/"data-manifest.json"
    if not path.exists():
        if a.command == "status":
            print("Market history pending. Run trader download.")
            return
        parser.error("Run trader download first")
    m = read_json(path)
    sid = study_id(c, m)
    if a.command in ("report","audit") and not (OUT/sid/"completed.json").exists():
        parser.error("This checkout needs a completed local replay. Run trader download --pinned and trader research.")
    if a.command == "report":
        from .reporting import report
        print(report(c, m, sid))
    elif a.command == "audit":
        from .audit import audit
        if not (OUT/sid/"run-B-headline-trades.csv").exists():
            from .reporting import report
            report(c,m,sid)
        print(audit(c, m, sid))
    elif a.command == "paper":
        from .paper import paper
        if not (ART/sid/"deployment.json").exists():
            parser.error("Run trader research for this configuration and manifest to produce a frozen paper policy.")
        paper(c, sid, a.once)
    else:
        from .paper import status
        from .data import month_path
        print(json.dumps({"study": sid, "data_through": m["end_day"],
                          "cached_months": sum(month_path(r["market"],r["month"]).exists() for r in m["months"]),
                          "manifest_months": len(m["months"]),
                          "frozen": (ART/sid/"freeze.json").exists(),
                          "evaluation_complete": (OUT/sid/"completed.json").exists(),
                          "paper": status(sid)}, indent=2))


if __name__ == "__main__":
    main()
