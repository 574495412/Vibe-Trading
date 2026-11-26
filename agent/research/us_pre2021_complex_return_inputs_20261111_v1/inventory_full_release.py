"""Availability audit of the full frozen publisher package, not just 503 members."""
from pathlib import Path
from datetime import datetime
import pyarrow.dataset as ds
import numpy as np
import pandas as pd
import exchange_calendars as xcals

from common import HERE,read,save,sha


def main():
    plan=read(HERE/"full_release_inventory_plan.json")
    assert sha(plan["file"])==plan["sha256"]
    members=read(plan["member_file"])["rows"]
    names=[m["symbol"] for m in members]
    predicate=(ds.field("ticker").isin(names)&(ds.field("date")>=datetime(2019,1,1))&(ds.field("date")<datetime(2023,1,1)))
    frame=ds.dataset(plan["file"],format="parquet").to_table(columns=plan["columns"],filter=predicate).to_pandas()
    frame["date"]=pd.DatetimeIndex(frame.date).as_unit("ns")
    calendar=xcals.get_calendar("XNYS")
    needed=calendar.sessions_in_range("2020-01-02","2020-12-31")
    groups={s:g.set_index("date").sort_index() for s,g in frame.groupby("ticker")}
    rows=[]
    for s in names:
        g=groups.get(s)
        if g is None:
            rows.append(dict(symbol=s,status="no_exact_label_in_full_release_window"));continue
        assert g.index.is_unique
        initial=g.reindex(needed).adj_close
        rows.append(dict(symbol=s,status="exact_label_available",observations=len(g),
            first=str(g.index[0].date()),last=str(g.index[-1].date()),
            positive_adjusted_closes=int((np.isfinite(g.adj_close)&g.adj_close.gt(0)).sum()),
            complete_initial_adjusted_price_window=bool((np.isfinite(initial)&initial.gt(0)).all()),
            provider_sources=g.source.unique().tolist(),permanent_issuer_and_class_linked=False,
            total_return_semantics_and_vintage_admitted=False))
    save(HERE/"full_release_availability.json",dict(original_members=505,
        source_path=plan["file"],source_sha256=plan["sha256"],rows=rows,
        exact_labels_found=sum(r["status"]=="exact_label_available" for r in rows),
        exact_labels_missing=[r["symbol"] for r in rows if r["status"]!="exact_label_available"],
        complete_initial_published_adjusted_windows=sum(r.get("complete_initial_adjusted_price_window",False) for r in rows),
        identity_or_factor_admission=False,strategy_returns_computed=False,production_eligible=False))
    print("FULL_RELEASE_AVAILABILITY",sum(r["status"]=="exact_label_available" for r in rows),"of505 exact original labels")


if __name__=="__main__":main()
