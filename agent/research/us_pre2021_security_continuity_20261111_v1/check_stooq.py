"""Try an independent public source; keep source refusal separate from no history."""
import os
import time
from pathlib import Path

os.environ["VIBE_TRADING_DATA_CACHE"]="false"
from backtest.loaders import stooq_loader
from capture_sources import HERE,save,sha


def main():
    folder=HERE/"runtime/stooq_v1"
    folder.mkdir(exist_ok=False)
    symbols=["AAPL","UA","HBI","LEG","LB"]
    loader,rows=stooq_loader.DataLoader(),[]
    save(folder/"plan.json",dict(symbols=symbols,start="2019-01-01",end="2022-12-31",
        native_owner_sha256=sha(Path(stooq_loader.__file__)),control_first=True,
        no_probe_during_refusal_cooldown=True,admitted_strategy_input=False))
    for symbol in symbols:
        row=dict(symbol=symbol,control=symbol=="AAPL")
        try:
            frames=loader.fetch([symbol+".US"],"2019-01-01","2022-12-31",interval="1D")
            frame=frames.get(symbol+".US")
            if frame is None or frame.empty:
                row.update(status="source_refusal_cooldown" if stooq_loader._challenge_until>time.monotonic() else "no_returned_history")
            else:
                path=folder/(symbol+".csv")
                frame.to_csv(path,index_label="date")
                row.update(status="captured",path=str(path),sha256=sha(path),rows=len(frame))
        except Exception as error:row.update(status="failure_retained",error_type=type(error).__name__)
        rows.append(row)
        save(folder/"receipts.json",rows)
        print("STOOQ",symbol,row["status"],flush=True)
        if row["control"] and row["status"]!="captured":break


if __name__=="__main__":main()
