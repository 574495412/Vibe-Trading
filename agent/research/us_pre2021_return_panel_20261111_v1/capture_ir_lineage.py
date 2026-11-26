"""Capture actual predecessor GDI through the native quote owner, not old IR."""
import os
os.environ["VIBE_TRADING_DATA_CACHE"] = "false"
from datetime import datetime, timezone
from unittest.mock import patch
from bs4 import BeautifulSoup
import requests
from backtest.loaders import sina_loader as sina
from prepare import HERE, freeze, read, sha


def main():
    folder = HERE / "runtime/ir_lineage"
    folder.mkdir(parents=True, exist_ok=False)
    jobs = {"GDI_IR_completed": "https://www.sec.gov/Archives/edgar/data/1699150/000114036120004816/form8k.htm",
        "GDI_IR_prior_OCC": "https://www.miaxglobal.com/sites/default/files/alert-files/GDI_Symbol_Name_Distribution__46562.pdf"}
    freeze(HERE / "ir_lineage_plan.json", dict(reason="IR native quote prefix follows old IR/Trane rather than anchor issuer1699150",
        documents=jobs, quote_symbol="GDI.US", interval=["2019-01-01", "2022-12-31"],
        code_sha256=sha(__file__), fitting_or_rescaling=False, source_alias_not_account_conversion=True))
    receipts = []
    for name, url in jobs.items():
        response = requests.get(url, headers={"User-Agent": "Vibe-Trading public academic research research@example.com"}, timeout=(15, 45))
        path = folder / (name + (".pdf" if name.endswith("OCC") else ".html"))
        path.write_bytes(response.content)
        row = dict(name=name, url=url, path=str(path), sha256=sha(path), status=response.status_code,
            captured_at_utc=datetime.now(timezone.utc).isoformat())
        if response.status_code == 200 and path.suffix == ".html":
            text = path.with_suffix(".txt")
            text.write_text(" ".join(BeautifulSoup(response.content, "html.parser").get_text(" ", strip=True).split()))
            row.update(text_path=str(text), text_sha256=sha(text))
        receipts.append(row)
        freeze(folder / (name + ".receipt.json"), row)
        print(name, response.status_code, flush=True)
    row = dict(symbol="GDI.US", identity_admitted=False)
    transport = sina.throttled_get
    def capture(*args, **kwargs):
        response = transport(*args, **kwargs)
        path = folder / "GDI.jsonp"
        path.write_bytes(response.content)
        row.update(raw_path=str(path), raw_sha256=sha(path), http_status=response.status_code)
        return response
    try:
        with patch.object(sina, "throttled_get", side_effect=capture):
            frames = sina.DataLoader().fetch(["GDI.US"], "2019-01-01", "2022-12-31", interval="1D")
        frame = frames.get("GDI.US")
        if frame is None or frame.empty:
            row["status"] = "no_native_history"
        else:
            path = folder / "GDI.csv"
            frame.to_csv(path, index_label="date")
            row.update(status="captured", path=str(path), sha256=sha(path), rows=len(frame),
                first=str(frame.index[0].date()), last=str(frame.index[-1].date()))
    except Exception as error:
        row.update(status="failure_retained", error=repr(error))
    freeze(folder / "quote_receipt.json", row)
    print("GDI_QUOTE", row["status"], flush=True)


if __name__ == "__main__":
    main()
