"""Use the exact SEC-advertised historical index; never guess acceptance."""
from datetime import datetime, timezone
from backtest.loaders import sec_edgar_client as sec
from common import HERE, STUDIES, read, freeze, sha


def main():
    path = STUDIES / "broad_universe_source_audit_20261105_v1/sec_raw/0000732717/submissions.json"
    index = read(path)
    target, = [r for r in index["filings"]["files"] if r["filingFrom"] <= "2022-04-11" <= r["filingTo"]]
    url = "https://data.sec.gov/submissions/" + target["name"]
    freeze(HERE / "T_archive_plan.json",dict(index_path=str(path),index_sha256=sha(path),advertised=target,url=url,
        exact_accession="0001193125-22-101751"))
    data = sec._sec_get_json(url)
    out = HERE / "runtime/T_archived_index.json"
    freeze(out,data)
    number = data["accessionNumber"].index("0001193125-22-101751")
    filing = {key:values[number] for key,values in data.items() if isinstance(values,list)}
    assert filing["primaryDocument"] == "d315217d8k.htm" and filing["form"] == "8-K"
    freeze(HERE / "T_archive_receipt.json",dict(url=url,path=str(out),sha256=sha(out),filing=filing,
        captured_at_utc=datetime.now(timezone.utc).isoformat(),serialization="Decoded SEC JSON values retained; not wire-byte identity"))
    print("T_ARCHIVE",filing["acceptanceDateTime"])


if __name__ == "__main__":
    main()
