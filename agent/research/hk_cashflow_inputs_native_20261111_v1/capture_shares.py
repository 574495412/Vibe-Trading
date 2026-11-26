"""Archive small official December share-movement returns with exact identity."""
from argparse import ArgumentParser
from datetime import datetime,timezone
from time import monotonic,sleep
from urllib.parse import urlparse
import re

from pypdfium2 import PdfDocument
import requests

from common import HERE,read,save,sha


def main():
    parser=ArgumentParser()
    parser.add_argument("--batch",required=True)
    parser.add_argument("--symbols",nargs="+",required=True)
    args=parser.parse_args()
    protocol=read(HERE/"protocol.json")
    runtime=HERE/"runtime"
    out=runtime/args.batch
    out.mkdir()
    sources={}
    for batch in ("metadata_v1","metadata_wide_v1"):
        for issuer in read(runtime/batch/"metadata.json"):
            if issuer["status"]=="metadata_captured":
                sources[issuer["symbol"]]=issuer["sources"]
    result=[]
    last=0
    with requests.Session() as session:
        session.headers.update({"User-Agent":"Vibe-Trading-Public-Research/0.1","Accept":"application/pdf"})
        for symbol in args.symbols:
            assert symbol in protocol["intake_symbols"]
            metadata=sources[symbol]
            rows=[]
            for path,digest in metadata.items():
                assert sha(path)==digest
                rows.extend(read(path))
            for fiscal in protocol["fiscal_years"]:
                jan=str(fiscal+1)+"-01"
                options=[r for r in rows if r["release_utc"].startswith(jan)
                         and re.search(r"monthly return",r["title"],re.I)
                         and r["document_url"].endswith(".pdf")]
                rec=dict(symbol=symbol,year=fiscal,metadata_sources=metadata)
                try:
                    if len(options)>1:
                        explicit=[r for r in options if str(fiscal) in r["title"] and "decem" in r["title"].lower()]
                        options=explicit
                    if len(options)!=1:
                        raise ValueError(f"December monthly return title missing or ambiguous: {len(options)}")
                    (row,)=options
                    assert row["stock_code"]==symbol[:-3].zfill(5)
                    url=row["document_url"]
                    assert urlparse(url).hostname=="www1.hkexnews.hk"
                    sleep(max(0,1-(monotonic()-last)))
                    last=monotonic()
                    response=session.get(url,timeout=(12,22),allow_redirects=False)
                    response.raise_for_status()
                    if not response.content.startswith(b"%PDF-") or len(response.content)>3*1024*1024:
                        raise ValueError("Monthly return was not a small original PDF")
                    pdf=out/f"{symbol}_{fiscal}.pdf"
                    pdf.write_bytes(response.content)
                    doc=PdfDocument(str(pdf))
                    text=[]
                    for i in range(min(5,len(doc))):
                        page=doc[i]
                        view=page.get_textpage()
                        text.append(dict(page=i+1,text=view.get_text_range()))
                        view.close();page.close()
                    doc.close()
                    file=out/f"{symbol}_{fiscal}_pages.json"
                    save(file,text)
                    rec.update(status="captured",publication=row,pdf=str(pdf),sha256=sha(pdf),
                               pages=str(file),pages_sha256=sha(file),
                               captured_utc=datetime.now(timezone.utc).isoformat())
                except (OSError,ValueError,RuntimeError) as exc:
                    rec.update(status="unknown",reason=str(exc),candidates=options)
                result.append(rec)
                save(out/"captures.json",result)
                print("HK_SHARES",symbol,fiscal,rec["status"],rec.get("reason",""),flush=True)


if __name__=="__main__":
    main()
