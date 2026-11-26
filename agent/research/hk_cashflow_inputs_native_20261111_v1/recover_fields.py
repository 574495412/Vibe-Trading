"""Verify the three previously omitted issuer-years without altering frozen scores."""
from datetime import datetime,timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
import re

from pypdfium2 import PdfDocument
import pandas as pd
import requests

from admit import cashflow
from backtest.loaders.hk_annual_cashflow_inputs import parse_december_ordinary_shares
from common import HERE,read,save,sha


def main():
    runtime=HERE/"runtime"
    already=read(HERE/"admitted_statements.json")
    missing={(row["symbol"],row["fiscal_year"]) for row in already["rows"] if row["status"]=="unknown"}
    assert missing=={("0002.HK",2019),("0003.HK",2019),("0003.HK",2020)}
    repair=runtime/"source_recovery_2019_v1"
    receipt=read(repair/"receipt.json")
    assert receipt["status"]=="recovered_annual_pages" and sha(receipt["evidence_file"])==receipt["evidence_sha256"]
    restored=[read(receipt["evidence_file"])]
    rows=read(runtime/"statements_utility_v1/captures.json")
    with requests.Session() as session:
        session.headers.update({"User-Agent":"Vibe-Trading-Public-Research/0.1","Accept":"application/pdf"})
        for year in (2019,2020):
            (source,)= [row for row in rows if row["symbol"]=="0003.HK" and row["year"]==year]
            original=read(source["evidence_file"])
            with NamedTemporaryFile(suffix=".pdf",dir=repair) as buffer:
                response=session.get(source["publication"]["document_url"],timeout=25)
                response.raise_for_status()
                assert response.content.startswith(b"%PDF-") and len(response.content)<40*1024*1024
                buffer.write(response.content)
                buffer.flush()
                assert sha(buffer.name)==source["source_sha256"]
                doc=PdfDocument(buffer.name)
                texts={}
                for n in (97,98):
                    page=doc[n-1]
                    view=page.get_textpage()
                    texts[n]="\n".join(" ".join(line.split()) for line in view.get_text_range().splitlines() if line.strip())
                    view.close();page.close()
                doc.close()
            paired="\n".join(texts.values())
            paired=re.sub(r"Consolidated\nCash Flow Statement", "Consolidated Cash Flow Statement",paired,flags=re.I)
            # The beginning of the consolidated cash-flow statement and the
            # continuation page must both come from the exact same original.
            extended=dict(original,selected_pages=[dict(page=98,consolidated_cashflow_header=True,
                      operating_line_count=1,text=paired)],support_pages=texts)
            file=repair/f"0003.HK_{year}_cash_statement.json"
            save(file,extended)
            restored.append(extended)
    output=[]
    shares=read(runtime/"shares_primary_v1/captures.json")
    for candidate in restored:
        symbol,year=candidate["symbol"],candidate["year"]
        (share,)= [r for r in shares if (r["symbol"],r["year"])==(symbol,year)]
        assert sha(share["pdf"])==share["sha256"] and sha(share["pages"])==share["pages_sha256"]
        sh=parse_december_ordinary_shares(" ".join(p["text"] for p in read(share["pages"])),symbol=symbol,fiscal_year=year)
        flow=cashflow(candidate)
        latest=max(pd.Timestamp(candidate["publication"]["release_utc"]),pd.Timestamp(share["publication"]["release_utc"]))
        output.append(dict(symbol=symbol,fiscal_year=year,cashflow=flow,ordinary_shares=sh,
                           annual_sha256=candidate["source_sha256"],annual_publication=candidate["publication"],
                           share_sha256=share["sha256"],share_publication=share["publication"],
                           available_at=(latest+pd.Timedelta(hours=1)).isoformat()))
    assert {(r["symbol"],r["fiscal_year"]) for r in output}==missing
    save(HERE/"supplemental_admissions.json",dict(captured_utc=datetime.now(timezone.utc).isoformat(),
         original_frozen_statement_sha256=sha(HERE/"admitted_statements.json"),current_frozen_accounts_used_these_rows=False,rows=output))
    print("SUPPLEMENTAL_ADMISSIONS",[(r["symbol"],r["fiscal_year"],r["cashflow"]["cfo"]) for r in output],flush=True)


if __name__=="__main__":
    main()
