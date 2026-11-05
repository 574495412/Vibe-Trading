"""Public HK daily captures; read-only network, immutable dated output folders."""
from __future__ import annotations
import argparse
import concurrent.futures
import datetime as dt
import hashlib
import json
from pathlib import Path
import requests
import pandas as pd

ROOT = Path(__file__).resolve().parent

def sha(body):
    return hashlib.sha256(body).hexdigest()

def capture(output: Path, end=None):
    protocol = json.loads((ROOT / "protocol.json").read_text())
    if output.exists():
        raise FileExistsError("Capture output must be new; never overwrite a snapshot")
    output.mkdir(parents=True)
    finish = end or protocol["download_end_exclusive"]
    start = protocol["history_start"]
    symbols = protocol["members"] + [protocol["benchmark"]]
    def one(symbol):
        record = {"symbol":symbol,"captured_at":dt.datetime.now(dt.timezone.utc).isoformat()}
        url = "https://query1.finance.yahoo.com/v8/finance/chart/"+symbol
        params = {"period1":int(pd.Timestamp(start,tz="UTC").timestamp()),
                  "period2":int(pd.Timestamp(finish,tz="UTC").timestamp()),
                  "interval":"1d","events":"div,splits","includeAdjustedClose":"true"}
        try:
            response = requests.get(url,params=params,headers={"User-Agent":"Mozilla/5.0"},timeout=30)
            record.update(url=response.url,status=response.status_code)
            response.raise_for_status()
            body=response.content
            (output/(symbol+".json")).write_bytes(body)
            result=response.json()["chart"]["result"][0]
            if result["meta"]["currency"] != "HKD":
                raise ValueError("Unexpected currency")
            quotes=result["indicators"]["quote"][0]
            times=pd.to_datetime(result["timestamp"],unit="s",utc=True).tz_convert("Asia/Hong_Kong")
            frame=pd.DataFrame(quotes,index=times.strftime("%Y-%m-%d"))
            frame.index.name="date"
            frame["adjusted_close"]=result["indicators"]["adjclose"][0]["adjclose"]
            frame["dividend"]=0.0
            frame["split"]=1.0
            for entry in result.get("events",{}).get("dividends",{}).values():
                day=pd.Timestamp(entry["date"],unit="s",tz="UTC").tz_convert("Asia/Hong_Kong").date().isoformat()
                if day in frame.index:frame.loc[day,"dividend"]+=entry["amount"]
            for entry in result.get("events",{}).get("splits",{}).values():
                day=pd.Timestamp(entry["date"],unit="s",tz="UTC").tz_convert("Asia/Hong_Kong").date().isoformat()
                if day in frame.index:frame.loc[day,"split"]*=float(entry["numerator"])/float(entry["denominator"])
            if not frame.index.is_unique or not frame.index.is_monotonic_increasing:
                raise ValueError("Duplicate or unordered bars")
            frame.to_csv(output/(symbol+".csv"))
            record.update(raw_sha256=sha(body),csv_sha256=sha((output/(symbol+".csv")).read_bytes()),
                          rows=len(frame),first_date=frame.index[0],last_date=frame.index[-1],
                          missing_price_rows=int(frame[["open","close","adjusted_close"]].isna().any(axis=1).sum()),
                          nonpositive_volume_rows=int((frame.volume.fillna(0)<=0).sum()),
                          split_rows=int((frame.split!=1).sum()),dividend_rows=int((frame.dividend!=0).sum()),
                          data_status="captured_unadmitted")
        except Exception as error:
            record.update(data_status="unavailable",error=f"{type(error).__name__}: {error}")
        return record
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        receipts=list(pool.map(one,symbols))
    manifest={"schema":"hk-public-capture.v1","generated_at":dt.datetime.now(dt.timezone.utc).isoformat(),
              "requested_end_exclusive":finish,"protocol_sha256":sha((ROOT/"protocol.json").read_bytes()),
              "symbols":receipts,"historical_source_vintage_certified":False,"orders_enabled":False}
    (output/"manifest.json").write_text(json.dumps(manifest,indent=2)+"\n")
    return manifest

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--end",help="Exclusive date, explicitly freeze each new capture")
    args=parser.parse_args()
    result=capture(args.output,args.end)
    print(json.dumps(result,indent=2))
