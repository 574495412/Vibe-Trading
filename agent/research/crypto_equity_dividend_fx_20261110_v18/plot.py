"""Show actual native dividend valuation and availability, not performance."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
from matplotlib.ticker import StrMethodFormatter
import pandas as pd

from common import HERE, read, save, sha


def main():
    key = "real_0939.HK_2025-12-03_tax0"
    row = next(r for r in read(HERE/"results.json")["accounts"] if r["key"] == key)
    run = Path(row["run_dir"])
    audit = read(run/"source_cash_reconciliation.json")
    cash = pd.DataFrame(read(run/"artifacts/cash_account_journal.json"))
    cash["date"] = pd.to_datetime(cash.date)
    base = cash.iloc[0].capital_including_claims
    cash["dividend_in_capital"] = cash.capital_including_claims-base
    cash["dividend_available"] = cash.available_cash-base
    assert cash.iloc[0].dividend_in_capital == cash.iloc[0].dividend_available == 0
    released = pd.Timestamp(audit["summary"]["release_session"])
    fixed = pd.Timestamp(audit["summary"]["first_final_usable_session"])
    assert cash.loc[cash.date < released,"dividend_available"].abs().max() < 1e-8
    assert abs(cash.iloc[-1].dividend_available-audit["summary"]["net_paid_dividend_hkd"]) < 1e-8
    csv = HERE/"dividend_cash_clock_rows.csv"
    cash.to_csv(csv,index=False)
    files = []
    for variant,size in [("normal",(11,5.6)),("narrow",(6.2,7)),("grayscale",(11,5.6))]:
        fig,ax = plt.subplots(figsize=size)
        blue,green = ("#404040","#777777") if variant == "grayscale" else ("#2468A0","#218260")
        ax.step(cash.date,cash.dividend_in_capital,where="post",color=blue,lw=2,label="Dividend included in capital")
        ax.step(cash.date,cash.dividend_available,where="post",color=green,lw=2,ls="--",label="Dividend available to trade")
        ax.axvline(fixed,color=blue,alpha=.45,lw=1)
        ax.axvline(released,color=green,alpha=.45,lw=1)
        ax.set_ylim(-120,3300)
        ax.set_ylabel("HKD from this dividend only")
        ax.yaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
        ax.set_xticks(pd.to_datetime(["2025-12-02","2025-12-15","2026-01-05","2026-01-27"]))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
        ax.yaxis.grid(True,alpha=.16)
        ax.set_axisbelow(True)
        for edge in ["top","right"]:
            ax.spines[edge].set_visible(False)
        ax.legend(loc="lower left",bbox_to_anchor=(.42,.10),frameon=False,fontsize=9)
        ax.annotate("Final amount usable\nDec 15",xy=(fixed,2456),xytext=(pd.Timestamp("2025-12-17"),2930),
                    fontsize=9,color=blue,arrowprops={"arrowstyle":"-","color":blue})
        ax.annotate("Issuer pay date Jan 26\nAvailable Jan 27",xy=(released,1600),xytext=(pd.Timestamp("2026-01-02"),1900),
                    fontsize=9,color=green,arrowprops={"arrowstyle":"-","color":green})
        if variant == "narrow":
            title="Real-source dividend: valued\nbefore it can fund orders"
            subtitle="CCB 0939.HK; ex Dec 3, 2025\n12,000 actual native shares; explicit tax 0% scenario"
            fig.subplots_adjust(left=.17,right=.97,top=.73,bottom=.20)
            footer="Native cash journal, actual fills and issuer notices;\ndated Fed H.10 FX; 50 bps fees and 10 bps slippage.\nEvent-selected engineering account, no alpha claim."
        else:
            title="Real-source dividend: valued before it can fund orders"
            subtitle="CCB 0939.HK; ex Dec 3, 2025; 12,000 actual native shares; explicit tax 0% scenario"
            fig.subplots_adjust(left=.11,right=.97,top=.74,bottom=.20)
            footer="Sources: native cash journal/fills, issuer/HKEX notices, dated Fed H.10 FX. 50 bps fees and 10 bps slippage.\nEvent-selected engineering account; not user tax, broker credit evidence or a strategy performance claim."
        fig.text(.04,.96,title,fontsize=14,weight="bold",va="top")
        fig.text(.04,.84 if variant=="narrow" else .87,subtitle,fontsize=9,va="top")
        fig.text(.04,.055,footer,fontsize=8,va="bottom")
        suffix="" if variant=="normal" else "_"+variant
        file=HERE/("real_dividend_cash_clock"+suffix+".png")
        fig.savefig(file,dpi=160)
        files.append({"variant":variant,"path":str(file),"sha256":sha(file)})
        if variant=="normal":
            fig.savefig(HERE/"real_dividend_cash_clock.svg")
        plt.close(fig)
    save(HERE/"chart_sources.json",{"case":key,"run_dir":str(run),"cash_journal_sha256":sha(run/"artifacts/cash_account_journal.json"),
        "CSV_sha256":sha(csv),"outputs":files,"not_a_return_chart":True})


if __name__ == "__main__":
    main()
