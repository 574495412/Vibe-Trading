"""Capture the two absent securities through the native Sina owner."""
import os
os.environ["VIBE_TRADING_DATA_CACHE"]="false"
from copy import deepcopy
from unittest.mock import patch

from backtest.loaders import sina_loader as sina
from common import HERE,read,save,sha


def main():
    out=HERE/"runtime/quotes_v1";out.mkdir(exist_ok=False)
    transport=sina.throttled_get
    rows=[]
    for symbol in read(HERE/"protocol.json")["planned_security_quote_requests"]:
        row=dict(symbol=symbol,request_only_not_identity_certification=True)
        def wrapped(*args,**kwargs):
            response=transport(*args,**kwargs)
            file=out/(symbol+".jsonp");file.write_bytes(response.content)
            row.update(raw_path=str(file),raw_sha256=sha(file),http_status=response.status_code)
            return response
        try:
            with patch.object(sina,"throttled_get",side_effect=wrapped):
                frames=sina.DataLoader().fetch([symbol+".US"],"2019-01-01","2022-12-31",interval="1D")
            frame=frames.get(symbol+".US")
            if frame is None or frame.empty:row["status"]="no_native_history"
            else:
                file=out/(symbol+".csv");frame.to_csv(file,index_label="date")
                row.update(status="captured",path=str(file),sha256=sha(file),rows=len(frame),
                    first=str(frame.index[0].date()),last=str(frame.index[-1].date()))
        except Exception as e:row.update(status="failure_retained",error_type=type(e).__name__)
        rows.append(row);save(out/"receipts.json",rows)
        print("COMPLEX_QUOTE",symbol,row["status"],flush=True)
        if row.get("http_status") in (403,429):break


if __name__=="__main__":main()
