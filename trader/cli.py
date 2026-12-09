import argparse
import json
import os

from .common import ART, OUT, REPORT, config, read_json


def main():
    parser = argparse.ArgumentParser(prog="trader", description="BTCUSDT historical research and forward paper trading")
    parser.add_argument("--config", default="config/phase1.json")
    sub = parser.add_subparsers(dest="command", required=True)
    d = sub.add_parser("download", help="Download or resume official market history")
    d.add_argument("--end", help="Inclusive UTC day, YYYY-MM-DD (default latest verified completed day)")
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
        print("Verified through", download(c, a.end, a.workers)["end_day"])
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
    if a.command == "report":
        from .reporting import report
        print(report(c, m, sid))
    elif a.command == "audit":
        from .audit import audit
        print(audit(c, m, sid))
    elif a.command == "paper":
        from .paper import paper
        paper(c, sid, a.once)
    else:
        from .paper import status
        print(json.dumps({"study": sid, "data_through": m["end_day"],
                          "frozen": (ART/sid/"freeze.json").exists(),
                          "evaluation_complete": (OUT/sid/"completed.json").exists(),
                          "paper": status(sid)}, indent=2))


if __name__ == "__main__":
    main()
