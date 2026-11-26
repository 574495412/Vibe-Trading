"""Capture original HKEX document digests and targeted statement-page receipts."""
from argparse import ArgumentParser
from datetime import datetime, timezone
import hashlib
import re
from tempfile import NamedTemporaryFile
from time import sleep, monotonic
from urllib.parse import urlparse

from pypdfium2 import PdfDocument
import requests

from common import HERE, read, save, sha

REPORT = re.compile(r"^(?:(?P<prefix>20\d{2})[ -]+)?annual report(?: and accounts)?(?:[ -]+(?P<suffix>20\d{2}))?$",re.I)
OPERATING = re.compile(r"net cash(?: flows?)?[^\n]{0,85}\boperating activities\b",re.I)
CAPEX = re.compile(r"(?:purchase|additions?|acquisition|payments?|capital expenditures?)[^\n]{0,50}(?:fixed assets|property|plant|capital expenditure)",re.I)
CASH_HEADER = re.compile(r"consolidated\s+(?:statement(?:s)? of\s+cash flows?|cash flow\s+statement(?:s)?)",re.I)
SHARE_HEADER = re.compile(r"(?:ordinary\s+shares|shares\s+(?:in\s+issue|issued)|number of shares|share capital)",re.I)
NUMBERS = re.compile(r"(?<!\d)\d{1,3}(?:,\d{3}){2,}(?!\d)")
UNIT = re.compile(r"(?:HK\$|RMB|USD|US\$|HKD)[’'\s]*(?:million|thousand|000)",re.I)


def select_reports(sources,protocol):
    selected={}
    missing=[]
    for company in sources:
        symbol=company["symbol"]
        if company["status"]!="metadata_captured":
            continue
        options={}
        for row in company["annual_title_candidates"]:
            title=" ".join(row["title"].split())
            match=REPORT.fullmatch(title)
            if not match:
                continue
            explicit=match["prefix"] or match["suffix"]
            year=int(explicit) if explicit else int(row["release_utc"][:4])-1
            if year not in protocol["fiscal_years"] or int(row["release_utc"][:4])!=year+1:
                continue
            options.setdefault(year,[]).append(dict(row,title_fiscal_year_explicit=bool(explicit)))
        for year in protocol["fiscal_years"]:
            rows=options.get(year,[])
            if len(rows)!=1:
                missing.append(dict(symbol=symbol,year=year,reason="annual_title_missing_or_ambiguous",candidates=rows))
                continue
            row=rows[0]
            assert row["stock_code"]==symbol[:-3].zfill(5)
            selected[symbol,year]=row
    return selected,missing


def candidate_pages(pdf_path,year):
    pdf=PdfDocument(pdf_path)
    pages=[]
    for index,page in enumerate(pdf,1):
        view=page.get_textpage()
        text=view.get_text_range()
        lines=[" ".join(line.split()) for line in text.splitlines() if line.strip()]
        full=" ".join(lines)
        cfo_lines=[i for i,l in enumerate(lines) if OPERATING.search(l)]
        cash_page=bool(cfo_lines and CASH_HEADER.search(full))
        # Some statements put the title and the cash line on different pages.
        cash_page = cash_page or bool(cfo_lines and CAPEX.search(text) and UNIT.search(full))
        has_share_basis=SHARE_HEADER.search(full) and NUMBERS.search(full)
        exact_year = any(str(year) in l and ("december" in l.casefold() or "year end" in l.casefold())
                         for l in lines)
        if cash_page or (has_share_basis and exact_year):
            pages.append(dict(page=index,consolidated_cashflow_header=bool(CASH_HEADER.search(full)),
                              operating_line_count=len(cfo_lines),text="\n".join(lines)))
        view.close();page.close()
    total=len(pdf)
    pdf.close()
    return total,pages


def capture(session,row,year,stage):
    url=row["document_url"]
    parsed=urlparse(url)
    assert parsed.hostname=="www1.hkexnews.hk" and parsed.path.endswith(".pdf")
    digest=hashlib.sha256()
    with NamedTemporaryFile(suffix=".pdf",dir=stage) as temp:
        with session.get(url,timeout=(12,30),allow_redirects=False,stream=True) as res:
            res.raise_for_status()
            seen=0
            for block in res.iter_content(131072):
                if not seen and not block.startswith(b"%PDF-"):
                    raise ValueError("Original public response was not a PDF")
                seen+=len(block)
                if seen>40*1024*1024:
                    raise ValueError("PDF exceeded the 40 MiB streaming buffer")
                digest.update(block)
                temp.write(block)
            if not seen:
                raise ValueError("Empty PDF")
        temp.flush()
        total,pages=candidate_pages(temp.name,year)
    return dict(downloaded_bytes=seen,source_sha256=digest.hexdigest(),total_pages=total,selected_pages=pages,
                native_page_engine="pypdfium2",full_pdf_archived=False,
                extracted_at=datetime.now(timezone.utc).isoformat())


def main():
    parser=ArgumentParser()
    parser.add_argument("--batch",required=True)
    parser.add_argument("--metadata",nargs="+",required=True)
    parser.add_argument("--symbols",nargs="+")
    args=parser.parse_args()
    protocol=read(HERE/"protocol.json")
    runtime=HERE/"runtime"
    sources={}
    for m in args.metadata:
        metadata=runtime/m/"metadata.json"
        for row in read(metadata):
            if args.symbols and row["symbol"] not in args.symbols:
                continue
            if row["status"]=="metadata_captured" or row["symbol"] not in sources:
                sources[row["symbol"]]=row
    selected,missing=select_reports(sources.values(),protocol)
    stage=runtime/args.batch
    stage.mkdir(parents=True)
    records=[]
    save(stage/"source_queue.json",dict(protocol_sha256=sha(HERE/"protocol.json"),
         documents=[dict(symbol=symbol,year=year,**r) for (symbol,year),r in selected.items()],missing=missing))
    last=0
    with requests.Session() as session:
        session.headers.update({"User-Agent":"Vibe-Trading-Public-Research/0.1","Accept":"application/pdf"})
        # Recent years first, preserving the complete frozen acquisition queue.
        for (symbol,year),row in sorted(selected.items(),key=lambda v:(-v[0][1],v[0][0])):
            receipt=dict(symbol=symbol,year=year,publication=row)
            try:
                sleep(max(0,1-(monotonic()-last)))
                last=monotonic()
                evidence=capture(session,row,year,stage)
                out=stage/f"{symbol}_{year}.json"
                save(out,dict(receipt,**evidence))
                receipt.update(status="pages_captured",evidence_file=str(out),evidence_sha256=sha(out),
                               selected_page_count=len(evidence["selected_pages"]),source_sha256=evidence["source_sha256"])
            except (OSError,ValueError,RuntimeError) as exc:
                receipt.update(status="capture_failed",reason=str(exc))
            records.append(receipt)
            save(stage/"captures.json",records)
            print("HK_PDF",symbol,year,receipt["status"],receipt.get("selected_page_count"),receipt.get("reason",""),flush=True)


if __name__=="__main__":
    main()
