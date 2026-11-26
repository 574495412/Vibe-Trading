"""Supplement the two source-window gaps, preserving the primary failures."""
from datetime import datetime,timezone

from capture_quotes import HERE,read,save,sha,LongbridgeLoader


def main():
    source=read(HERE/"cohort_acquisition.json")
    gaps=[r["symbol"] for r in read(source["receipts"]) if r["status"]!="captured"]
    assert gaps==["COO","ROP"]
    out=HERE/"runtime/cohort_fallback_v1"
    out.mkdir(exist_ok=False)
    names=["AAPL",*gaps]
    save(out/"plan.json",dict(frozen_at=datetime.now(timezone.utc).isoformat(),symbols=names,
        start="2019-01-01",end="2022-12-31",source="Native LongbridgeLoader NoAdjust",
        source_cohort_manifest_sha256=sha(HERE/"cohort_acquisition.json"),quote_only=True,
        original_Sina_failures_retained=True,admitted_strategy_input=False))
    loader,receipts=LongbridgeLoader(),[]
    for symbol in names:
        row=dict(symbol=symbol,control=symbol=="AAPL")
        try:
            frame=loader.fetch([symbol+".US"],"2019-01-01","2022-12-31",interval="1D").get(symbol+".US")
            if frame is None or frame.empty:raise ValueError("No provider history")
            path=out/(symbol+".csv")
            frame.to_csv(path,index_label="date")
            row.update(status="captured",path=str(path),sha256=sha(path),rows=len(frame),
                first=str(frame.index[0].date()),last=str(frame.index[-1].date()))
        except Exception as error:row.update(status="failure_retained",error_type=type(error).__name__)
        receipts.append(row)
        save(out/"receipts.json",receipts)
        print("COHORT_FALLBACK",symbol,row["status"],flush=True)
        if row["control"] and row["status"]!="captured":break


if __name__=="__main__":main()
