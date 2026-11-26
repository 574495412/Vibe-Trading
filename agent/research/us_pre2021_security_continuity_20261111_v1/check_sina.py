"""Inspect another supported public source for the frozen abnormal dates."""
from backtest.loaders import sina_loader
from backtest.loaders._http import throttled_get
from capture_sources import HERE,save,sha


def main():
    folder=HERE/"runtime/sina_v2"
    folder.mkdir(exist_ok=False)
    symbols=["AAPL","UA","HBI","LEG","LB"]
    save(folder/"plan.json",dict(symbols=symbols,start="2019-01-01",end="2022-12-31",
        native_owner_sha256=sha(sina_loader.__file__),control_first=True,admitted_strategy_input=False))
    receipts=[]
    for symbol in symbols:
        row=dict(symbol=symbol,control=symbol=="AAPL")
        try:
            response=throttled_get(sina_loader._BASE_URL,host_key=sina_loader._HOST_KEY,
                min_interval=sina_loader.resolve_min_interval(sina_loader._MIN_INTERVAL_ENV,sina_loader._DEFAULT_MIN_INTERVAL),
                params={"symbol":symbol},headers={"Referer":"https://stock.finance.sina.com.cn/"})
            path=folder/(symbol+".jsonp")
            path.write_bytes(response.content)
            row.update(http_status=response.status_code,path=str(path),sha256=sha(path))
            response.raise_for_status()
            bars=sina_loader._strip_jsonp(response.text)
            frame=sina_loader._bars_to_frame(bars,"2019-01-01","2022-12-31")
            if frame is None or frame.empty:row.update(status="no_requested_window_history",raw_bar_count=len(bars))
            else:
                output=folder/(symbol+".csv")
                frame.to_csv(output,index_label="date")
                row.update(status="captured",frame_path=str(output),frame_sha256=sha(output),rows=len(frame),
                    first=str(frame.index[0].date()),last=str(frame.index[-1].date()))
        except Exception as error:row.update(status="provider_or_parser_failure",error_type=type(error).__name__)
        receipts.append(row)
        save(folder/"receipts.json",receipts)
        print("SINA",symbol,row["status"],flush=True)
        if row["control"] and row["status"]!="captured":break


if __name__=="__main__":main()
