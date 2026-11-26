"""Capture frozen alias candidates through the existing quote-only native API."""
import os
from pathlib import Path
from dotenv import dotenv_values

from capture_sources import HERE, read, save, sha

ROOT = HERE.parents[2]
for key,value in dotenv_values(ROOT/".env.longbridge-paper",interpolate=False).items():
    if key in {"LONGBRIDGE_APP_KEY","LONGBRIDGE_APP_SECRET","LONGBRIDGE_ACCESS_TOKEN"} and value:
        os.environ[key]=value
os.environ["VIBE_TRADING_DATA_CACHE"]="false"

from backtest.loaders.longbridge import LongbridgeLoader


def main():
    protocol=read(HERE/"protocol.json")
    stage=HERE/"runtime/alias_quotes_v1"
    stage.mkdir(exist_ok=False)
    names=["AAPL",*[r["provider"] for r in protocol["aliases"]]]
    save(stage/"plan.json",dict(protocol_sha256=sha(HERE/"protocol.json"),provider="Native LongbridgeLoader NoAdjust",
        symbols=names,start="2019-01-01",end="2022-12-31",quote_only=True,trade_context_created=False,
        credentials_copied_or_modified=False,admitted_strategy_input=False,
        native_loader_sha256=sha(ROOT/"agent/backtest/loaders/longbridge.py")))
    loader,rows=LongbridgeLoader(),[]
    for symbol in names:
        row=dict(provider_symbol=symbol,control=symbol=="AAPL")
        try:
            frames=loader.fetch([symbol+".US"],"2019-01-01","2022-12-31",interval="1D")
            frame=frames.get(symbol+".US")
            if frame is None or frame.empty: raise ValueError("No provider rows")
            path=stage/(symbol+".csv")
            frame.to_csv(path,index_label="date")
            row.update(status="captured",path=str(path),sha256=sha(path),rows=len(frame),
                first=str(frame.index[0].date()),last=str(frame.index[-1].date()))
        except Exception as error: row.update(status="failure_retained",error_type=type(error).__name__)
        rows.append(row)
        save(stage/"receipts.json",rows)
        print("ALIAS_QUOTES",symbol,row["status"],flush=True)
        if row["control"] and row["status"]!="captured":break


if __name__=="__main__":main()
