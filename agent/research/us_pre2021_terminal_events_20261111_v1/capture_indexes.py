"""Read contemporaneous filing references via the owning SEC client transport."""
from datetime import datetime, timezone, timedelta
from pathlib import Path

from backtest.loaders._http import throttled_get
from backtest.loaders import sec_edgar_client as sec
from common import HERE, read, save, sha


def main():
    protocol = read(HERE / "protocol.json")
    out = HERE / "runtime/indexes_v1"
    out.mkdir(exist_ok=False)
    cached = HERE.parent / "broad_universe_source_audit_20261105_v1/sec_raw"
    rows = []
    for cik in sorted({r["issuer_cik"] for r in protocol["targets"]}):
        row = dict(issuer_cik=cik, captured_at=datetime.now(timezone.utc).isoformat())
        try:
            path = cached / cik / "submissions.json"
            if path.exists():
                receipt = read(path.with_name("submissions.json.receipt.json"))
                expected = receipt.get("sha256")
                assert expected and sha(path) == expected
                row.update(path=str(path), sha256=sha(path), reused_exact_source=True)
            else:
                response = throttled_get(sec._SUBMISSIONS_URL.format(cik=cik), host_key=sec._HOST_KEY,
                    min_interval=max(1.,sec._min_interval()), headers={"User-Agent":sec._user_agent(),"Accept":"application/json"}, timeout=25)
                path = out / (cik + ".json")
                path.write_bytes(response.content)
                row.update(path=str(path), sha256=sha(path), http_status=response.status_code, reused_exact_source=False)
                response.raise_for_status()
            data = read(path)
            assert str(data["cik"]).zfill(10) == cik
            recent = data["filings"]["recent"]
            matches = []
            for target in (r for r in protocol["targets"] if r["issuer_cik"] == cik):
                day = datetime.fromisoformat(target["last_observed_quote"]).date()
                begin, end = str(day - timedelta(days=5)), str(day + timedelta(days=15))
                picked = []
                for i, date in enumerate(recent["filingDate"]):
                    if begin <= date <= end and recent["form"][i] in {"8-K", "25-NSE", "15-12B", "8-K/A"}:
                        filing = {k:v[i] for k,v in recent.items() if isinstance(v,list) and len(v) > i}
                        accession = filing["accessionNumber"].replace("-", "")
                        filing["url"] = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession}/{filing['primaryDocument']}"
                        picked.append(filing)
                matches.append(dict(symbol=target["symbol"], last_observed_quote=target["last_observed_quote"],
                    selected_filings=picked, missing_recent_matches=not bool(picked)))
            row.update(status="captured", issuer_name=data.get("name"), current_tickers=data.get("tickers"),
                matches=matches, available_historical_shards=data["filings"].get("files", []))
        except Exception as error:
            row.update(status="failure_retained", error_type=type(error).__name__)
        rows.append(row)
        save(out / "receipts.json", rows)
        print("TERMINAL_SEC_INDEX", len(rows), cik, row["status"], flush=True)
        if row.get("http_status") in (403,429): break
    save(HERE / "index_capture.json", dict(receipts=str(out / "receipts.json"),
        expected_unique_issuers=protocol["unique_ciks"], attempted=len(rows),
        captured=sum(r["status"] == "captured" for r in rows), full_strategy_admission=False))


if __name__ == "__main__": main()
