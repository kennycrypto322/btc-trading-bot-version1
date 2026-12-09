"""Exports of the observed equity path and the registered family-level training evidence."""
import os

import numpy as np
import pandas as pd

from .common import VERSIONS, WORK, atomic, stamp
from .data import settlements
from .history import History
from .research import write_csv


def equity_export(c,out,directory,meta):
    os.environ.setdefault("MPLCONFIGDIR",str(WORK/"matplotlib"))
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.dates as dates
    import matplotlib.pyplot as plt
    from matplotlib.ticker import StrMethodFormatter

    fig,(headline,comparison) = plt.subplots(2,1,figsize=(10,6.3),sharex=True,layout="constrained")
    colors = {"A":"#166153","B":"#52677b","C":"#a84c26","D":"#665198"}
    daily = []
    for run in "AB":
        start,end = meta["begin"][run],meta["end"]
        days = np.arange(start//1440,(end-1)//1440+1)
        for name in ["headline",*VERSIONS]:
            a = pd.read_pickle(out/f"run-{run}-{name}.pkl")
            t,eq = np.asarray(a.ts),np.asarray(a.eq)
            marks = eq[np.maximum(0,t.searchsorted((days+1)*1440)-1)]
            x = pd.to_datetime(days*1440,unit="m",utc=True)
            daily.append(pd.DataFrame({"run":run,"account":name,"utc_day":x.strftime("%Y-%m-%d"),"marked_close":marks}))
            if name=="headline":
                write_csv(out/f"run-{run}-headline-minute-equity.csv.gz",
                          pd.DataFrame({"utc_minute":t,"equity":eq}))
                headline.plot(x,marks,color="#166153" if run=="A" else "#202e3c",lw=2.8 if run=="A" else 1.2,
                              ls="-" if run=="A" else "--",label=f"Run {run}")
            elif run=="B":
                comparison.plot(x,marks,color=colors[name],lw=2 if name=="B" else 1.45,
                                ls="--" if name=="C" else "-",label=f"Version {name}")
    write_csv(out/"daily-equity.csv.gz",pd.concat(daily,ignore_index=True))
    for ax,title in [(headline,"Headline accounts"),(comparison,"Perpetual-only comparison accounts")]:
        ax.grid(axis="y",color="#dce0e3",lw=.65)
        ax.spines[["top","right"]].set_visible(False)
        ax.set_title(title,loc="left",fontsize=11)
        ax.yaxis.set_major_formatter(StrMethodFormatter("${x:,.0f}"))
        ax.axvline(pd.Timestamp(stamp(meta["final"])),color="#777777",ls=":",lw=1.2)
        ax.legend(loc="lower left",ncol=4,frameon=False,fontsize=9)
    headline.set_ylim(top=1.025*c["initial_equity"])
    comparison.set_xlim(pd.to_datetime(min(meta["begin"].values()),unit="m",utc=True),
                        pd.to_datetime(meta["end"]-1,unit="m",utc=True))
    comparison.xaxis.set_major_locator(dates.YearLocator())
    comparison.xaxis.set_major_formatter(dates.DateFormatter("%Y"))
    fig.suptitle("BTCUSDT equity at the UTC daily close",x=.02,ha="left",fontsize=15,fontweight="bold")
    comparison.set_xlabel(f"The dotted line marks the start of frozen evaluation on {stamp(meta['final'])[:10]}.",fontsize=9)
    atomic(directory/"equity.png",lambda p:fig.savefig(p,format="png",dpi=145))
    plt.close(fig)


def setup_evidence(c,m,meta,directory):
    from .reporting import wilson
    attempts = pd.read_csv(directory/"trials.csv")
    rows = []
    purge = max(c["hold_minutes"],c["forecast_hours"]*60)+c["entry_delay_minutes"]
    ev = settlements(m)
    for market in ["spot","perp"]:
        h = History(market,m,c,ev,meta["final"])
        h.examples(1)
        for a in attempts[attempts.market.eq(market)].itertuples():
            cutoff = int(pd.Timestamp(a.asof).timestamp()//60)
            split = cutoff-c["validation_days"]*1440
            g = h.samples[(h.samples.trial==a.trial)&(h.samples.t>=cutoff-c["fit_days"]*1440)&
                          (h.samples.t+purge<split)&(h.samples.exit_t<split)]
            if len(g)!=a.train:
                raise AssertionError("Setup evidence and pre-registered fit counts differ")
            win,loss = g.net[g.net>0],g.net[g.net<=0]
            lo,hi = wilson(len(win),len(g))
            rows.append({"market":market,"asof":a.asof,"trial":a.trial,"family":a.family,
                         "selected":a.selected,"n":len(g),"p_win":len(win)/len(g) if len(g) else None,
                         "win_wilson_low":lo,"win_wilson_high":hi,"average_winner":win.mean(),
                         "average_nonwinner":loss.mean(),"net_expectancy":g.net.mean(),
                         "validation_n":a.validation,"validation_net_expectancy":a.validation_mean_net})
    write_csv(directory/"setup-estimates.csv",pd.DataFrame(rows))
