"""Capture EDGAR originals for potentially material changes in the frozen cohort."""

import argparse
from pathlib import Path
import sys

from capture_forward_sources import capture
from preflight_forward_sources import verify_capture
from run_native import ROOT, read, save, sha

MATERIAL_ITEMS = {"2.01", "3.01", "3.03", "5.01"}


def material_leads(inventory):
    for symbol, record in inventory["evidence"].items():
        if record["sec"] is None:
            continue
        for row in record["sec"]["filings"]:
            if row["form"].startswith(("25", "15-")) or MATERIAL_ITEMS.intersection((row["items"] or "").split(",")):
                yield symbol, record, row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--resume-from", type=Path)
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT / "agent"))
    from backtest.loaders import sec_edgar_client

    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    digest = sha(args.inventory)
    prior = {}
    if args.resume_from:
        previous = read(args.resume_from)
        if previous["inventory_sha256"] != digest:
            raise ValueError("prior queue uses another filing window")
        prior = {(row["symbol"], row["accessionNumber"]): row["capture"] for row in previous["records"]}
    rows = []
    for symbol, item, metadata in material_leads(read(args.inventory)):
        accession = metadata["accessionNumber"]
        path = Path(item["sec"]["path"])
        if verify_capture(path) != item["sec"]["receipt"]:
            raise ValueError(f"filing source receipt changed: {symbol}")
        filings = read(path)["filings"]["recent"]
        index = filings["accessionNumber"].index(accession)
        file = filings["primaryDocument"][index]
        if not file or Path(file).name != file:
            file = f"{accession}-index.html"
        url = f"https://www.sec.gov/Archives/edgar/data/{int(item['cik'])}/{accession.replace('-', '')}/{file}"
        old = prior.get((symbol, accession))
        if old and old["endpoint"] == url and old["http_status"] == 200 and verify_capture(Path(old["path"])) == old:
            receipt = old
        else:
            receipt = capture(
                output / f"{symbol}__{accession}.html", url, host_key=sec_edgar_client._HOST_KEY,
                min_interval=sec_edgar_client._min_interval(), headers={"User-Agent": sec_edgar_client._user_agent()},
            )
        rows.append({"symbol": symbol, **metadata, "capture": receipt})
    save(output / "queue.json", {"inventory_sha256": digest, "records": rows, "execution_admitted": False})
    print(len(rows), sum(row["capture"]["http_status"] == 200 for row in rows))


if __name__ == "__main__":
    main()
