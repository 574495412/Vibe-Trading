"""Actual child prices through native SinaLoader; preserve every failed attempt."""
import os
os.environ["VIBE_TRADING_DATA_CACHE"] = "false"
from unittest.mock import patch
from backtest.loaders import sina_loader as sina
from common import HERE, save, freeze, sha


def main():
    children = ["EMBC","DTM","CEG","KD","SLVM","OGN","ONL","ZIMV"]
    freeze(HERE / "quote_capture_plan.json",dict(symbols=children, interval=["2019-01-01","2022-12-31"],
        native_owner="backtest.loaders.sina_loader", implicit_price_or_identity_admission=False, source_code_sha256=sha(__file__)))
    out = HERE / "runtime/child_quotes_v1"
    out.mkdir(parents=True,exist_ok=False)
    rows = []
    transport = sina.throttled_get
    for child in children:
        row = dict(symbol=child)
        def wrapped(*args,**kwargs):
            response = transport(*args,**kwargs)
            path = out / (child + ".jsonp")
            path.write_bytes(response.content)
            row.update(raw_path=str(path),raw_sha256=sha(path),http_status=response.status_code)
            return response
        try:
            with patch.object(sina,"throttled_get",side_effect=wrapped):
                frames = sina.DataLoader().fetch([child + ".US"],"2019-01-01","2022-12-31",interval="1D")
            frame = frames.get(child + ".US")
            if frame is None or frame.empty:
                row["status"] = "no_native_history"
            else:
                path = out / (child + ".csv")
                frame.to_csv(path,index_label="date")
                row.update(status="captured",path=str(path),sha256=sha(path),rows=len(frame),
                    first=str(frame.index[0].date()),last=str(frame.index[-1].date()))
        except Exception as error:
            row.update(status="failure_retained",error=repr(error))
        rows.append(row)
        save(out / "receipts.json",rows)
        print(child,row["status"],flush=True)
        if row.get("http_status") in {403,429}:
            break


if __name__ == "__main__":
    main()
