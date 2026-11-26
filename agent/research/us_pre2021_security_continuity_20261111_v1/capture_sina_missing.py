"""Request every remaining old label through the supported native Sina adapter."""
from datetime import datetime,timezone

from backtest.loaders import sina_loader
from backtest.loaders._http import throttled_get
from capture_sources import HERE,read,save,sha


def main():
    prior=HERE.parent/"us_pre2021_universe_inputs_20261111_v1/source_validation.json"
    symbols=[*read(prior)["still_without_exact_label_history"],"ELV","BALL"]
    out=HERE/"runtime/sina_missing_v1"
    out.mkdir(exist_ok=False)
    save(out/"plan.json",dict(frozen_at=datetime.now(timezone.utc).isoformat(),symbols=symbols,
        start="2019-01-01",end="2022-12-31",native_owner_sha256=sha(sina_loader.__file__),
        original_gaps_sha256=sha(prior),all_original_gaps_preserved=True,
        price_or_identity_admitted=False,new_accounts_run=0))
    receipts=[]
    for symbol in symbols:
        row=dict(symbol=symbol)
        try:
            response=throttled_get(sina_loader._BASE_URL,host_key=sina_loader._HOST_KEY,
                min_interval=sina_loader.resolve_min_interval(sina_loader._MIN_INTERVAL_ENV,sina_loader._DEFAULT_MIN_INTERVAL),
                params={"symbol":symbol},headers={"Referer":"https://stock.finance.sina.com.cn/"})
            path=out/(symbol+".jsonp")
            path.write_bytes(response.content)
            row.update(raw_path=str(path),raw_sha256=sha(path),http_status=response.status_code)
            response.raise_for_status()
            bars=sina_loader._strip_jsonp(response.text)
            frame=sina_loader._bars_to_frame(bars,"2019-01-01","2022-12-31")
            if frame is None or frame.empty:row.update(status="no_requested_window_history",raw_bars=len(bars))
            else:
                file=out/(symbol+".csv")
                frame.to_csv(file,index_label="date")
                row.update(status="captured",path=str(file),sha256=sha(file),rows=len(frame),
                    first=str(frame.index[0].date()),last=str(frame.index[-1].date()))
        except Exception as error:row.update(status="failure_retained",error_type=type(error).__name__)
        receipts.append(row)
        save(out/"receipts.json",receipts)
        print("SINA_MISSING",len(receipts),len(symbols),symbol,row["status"],flush=True)


if __name__=="__main__":main()
