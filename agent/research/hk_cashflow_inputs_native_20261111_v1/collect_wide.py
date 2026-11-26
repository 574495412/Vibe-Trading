"""Use the existing native HKEX client and retain bounded receipts."""
from argparse import ArgumentParser
from datetime import date
from pathlib import Path

from backtest.loaders.hkex_filings import HKEXFilingsClient

from common import HERE, read, save, sha


def main():
    parser=ArgumentParser()
    parser.add_argument("--batch",default="metadata_v1")
    parser.add_argument("--symbols",nargs="+")
    args=parser.parse_args()
    protocol=read(HERE/"protocol.json")
    stage=HERE/"runtime"/args.batch
    stage.mkdir(parents=True)
    symbols=args.symbols or protocol["intake_symbols"]
    assert set(symbols)<=set(protocol["intake_symbols"])
    cached=HERE.parent/"hkex_filing_data_20261111_v1/runtime/collection_v1"
    start,end=map(date.fromisoformat,protocol["search_window"])
    receipts=[]
    client=HKEXFilingsClient(interval_seconds=1.0,timeout=18)
    try:
        for symbol in symbols:
            try:
                if (cached/symbol).exists():
                    paths=[cached/symbol/str(y)/"records.json" for y in range(start.year,end.year+1)]
                    assert all(p.exists() for p in paths)
                    rows=[item for path in paths for item in read(path)]
                    sources={str(p):sha(p) for p in paths}
                else:
                    issuer=client.identity(symbol,stage/symbol/"identity")
                    paths=[]
                    rows=[]
                    try:
                        folder=stage/symbol/"full"
                        rows=client.window(issuer,start,end,folder,limits=(100,500,1000))
                        paths=[folder/"records.json"]
                    except ValueError as exc:
                        if "Bounded pagination incomplete" not in str(exc):
                            raise
                        for name,lo,hi in (("early",start,date(2022,12,31)),("late",date(2023,1,1),end)):
                            folder=stage/symbol/name
                            rows.extend(client.window(issuer,lo,hi,folder,limits=(100,500,1000)))
                            paths.append(folder/"records.json")
                    sources={str(p):sha(p) for p in paths}
                disclosures=[item for item in rows if "annual report" in item["title"].casefold()]
                receipt=dict(symbol=symbol,status="metadata_captured",sources=sources,annual_title_candidates=disclosures)
            except (OSError,ValueError) as exc:
                receipt=dict(symbol=symbol,status="metadata_incomplete",error=str(exc))
            receipts.append(receipt)
            save(stage/"metadata.json",receipts)
            print("HKEX_ISSUER",symbol,receipt["status"],len(receipt.get("annual_title_candidates",[])),
                  receipt.get("error",""),flush=True)
    finally:
        client.close()


if __name__=="__main__":
    main()
