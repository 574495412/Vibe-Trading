"""Collect one-provider candidate history for every frozen 2020 anchor member."""
from datetime import datetime,timezone
from pathlib import Path
import os
import shutil

from backtest.loaders import sina_loader
from backtest.loaders._http import throttled_get
from capture_sources import HERE,read,save,sha


def main():
    source=HERE.parent/"us_pre2021_universe_inputs_20261111_v1/members.json"
    symbols=sorted(r["symbol"] for r in read(source)["rows"])
    assert len(symbols)==len(set(symbols))==505
    out=HERE/"runtime/sina_cohort_v1"
    out.mkdir(exist_ok=False)
    save(out/"plan.json",dict(frozen_at=datetime.now(timezone.utc).isoformat(),symbols=symbols,
        anchor="2020-12-31",start="2019-01-01",end="2022-12-31",source_members_sha256=sha(source),
        provider="Native Sina JSONP client and parser; no code from external repositories executed",
        native_loader_sha256=sha(sina_loader.__file__),reuse_exact_captured_objects=True,
        leave_at_least_bytes=2*1024**3,stop_on_http_refusal=True,
        source_vintage_is_current=True,price_identity_actions_or_capacity_admitted=False))
    cached={}
    for stage in ("sina_v2","sina_missing_v1"):
        for row in read(HERE/"runtime"/stage/"receipts.json"):
            if row["status"]!="captured":continue
            raw=row.get("raw_path",row.get("path"))
            raw_hash=row.get("raw_sha256",row.get("sha256"))
            frame=row.get("frame_path",row.get("path"))
            frame_hash=row.get("frame_sha256",row.get("sha256"))
            assert sha(raw)==raw_hash and sha(frame)==frame_hash
            cached[row["symbol"]]=dict(raw_path=raw,raw_sha256=raw_hash,path=frame,sha256=frame_hash,
                rows=row["rows"],first=row["first"],last=row["last"])
    receipts=[]
    for symbol in symbols:
        if shutil.disk_usage(HERE).free<2*1024**3:
            print("STOP_LOW_DISK",symbol,flush=True)
            break
        row=dict(symbol=symbol)
        try:
            if symbol in cached:
                row.update(cached[symbol],status="captured",reused_exact_source=True)
            else:
                response=throttled_get(sina_loader._BASE_URL,host_key=sina_loader._HOST_KEY,
                    min_interval=sina_loader.resolve_min_interval(sina_loader._MIN_INTERVAL_ENV,sina_loader._DEFAULT_MIN_INTERVAL),
                    params={"symbol":symbol},headers={"Referer":"https://stock.finance.sina.com.cn/"})
                path=out/(symbol+".jsonp")
                path.write_bytes(response.content)
                row.update(raw_path=str(path),raw_sha256=sha(path),http_status=response.status_code,reused_exact_source=False)
                response.raise_for_status()
                bars=sina_loader._strip_jsonp(response.text)
                frame=sina_loader._bars_to_frame(bars,"2019-01-01","2022-12-31")
                if frame is None or frame.empty:row.update(status="no_requested_window_history",raw_bars=len(bars))
                else:
                    file=out/(symbol+".csv")
                    frame.to_csv(file,index_label="date")
                    row.update(status="captured",path=str(file),sha256=sha(file),rows=len(frame),
                        first=str(frame.index[0].date()),last=str(frame.index[-1].date()))
        except Exception as error:
            response=getattr(error,"response",None)
            row.update(status="failure_retained",error_type=type(error).__name__,
                       http_status=getattr(response,"status_code",row.get("http_status")))
        receipts.append(row)
        save(out/"receipts.json",receipts)
        print("SINA_COHORT",len(receipts),len(symbols),symbol,row["status"],flush=True)
        if row.get("http_status")in(403,429):break
    save(HERE/"cohort_acquisition.json",dict(plan=str(out/"plan.json"),receipts=str(out/"receipts.json"),
        expected=505,attempted=len(receipts),captured=sum(r["status"]=="captured"for r in receipts),
        unattempted=symbols[len(receipts):],new_strategy_accounts=0,admitted_strategy_input=False))


if __name__=="__main__":main()
