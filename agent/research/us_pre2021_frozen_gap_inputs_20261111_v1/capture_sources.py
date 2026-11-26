"""Archive first-party market notices and contemporaneous SEC identity covers."""
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse
import re

from bs4 import BeautifulSoup
from backtest.loaders._http import throttled_get
from backtest.loaders import sec_edgar_client as sec
from common import HERE, STUDIES, read, save, sha


NOTICES = [
    ("AEP_transfer", "https://www.sec.gov/Archives/edgar/data/4904/000000490420000073/aep-20200915.htm"),
    ("BKR_transfer", "https://www.sec.gov/Archives/edgar/data/1701605/000170160522000050/bkr-20211231.htm"),
    ("EVRG_transfer", "https://www.nasdaqtrader.com/TraderNews.aspx?id=dtn2022-27"),
    ("HON_transfer", "https://www.honeywell.com/us/en/news/press-releases/2021/04/honeywell-announces-transfer-of-stock-exchange-listing-to-nasdaq"),
    ("CARR_market_segments", "https://www.sec.gov/Archives/edgar/data/1783180/000114036120005868/nt10003663x15_8k.htm"),
    ("OTIS_regular_way", "https://www.sec.gov/Archives/edgar/data/1781335/000114036120007885/nc10010458x4_ex99-1.htm"),
    ("APA_completed_reorganization", "https://www.sec.gov/Archives/edgar/data/1841666/000119312521063695/d127090dex991.htm"),
    ("VTRS_market_segments", "https://www.nasdaqtrader.com/TraderNews.aspx?id=ECA2020-208"),
    ("MYL_completed_conversion", "https://www.sec.gov/Archives/edgar/data/1623613/000119312520298224/d91045d8k.htm"),
    ("HWM_separation", "https://www.sec.gov/Archives/edgar/data/4281/000110465920044246/tm2015195d1_ex99-1.htm"),
    ("HWM_approved_separation", "https://www.sec.gov/Archives/edgar/data/4281/000110465920011945/tm206942d1_8k.htm"),
    ("LUMN_rename", "https://ir.lumen.com/news/news-details/2020/CenturyLink-Transforms-Rebrands-as-Lumen/default.aspx"),
    ("RTX_separation_approval", "https://investors.rtx.com/node/24981"),
    ("RTX_completion", "https://www.sec.gov/Archives/edgar/data/101829/000114036120007906/nc10010681x1_ex99-1.htm"),
    ("TT_completed_separation", "https://www.sec.gov/Archives/edgar/data/1466258/000146625820000089/tt8k20200305.htm"),
]


def text_copy(row):
    text = " ".join(BeautifulSoup(Path(row["path"]).read_bytes(), "html.parser").get_text(" ", strip=True).split())
    target = HERE / "runtime/sources_v1" / (row["name"] + ".txt")
    target.write_text(text)
    row.update(text_path=str(target), text_sha256=sha(target))


def capture(name, url, reuse):
    row = dict(name=name, url=url, captured_at=datetime.now(timezone.utc).isoformat())
    try:
        old = reuse.get(url)
        if old:
            assert sha(old["file"]) == old["source_sha256"]
            row.update(path=old["file"], sha256=old["source_sha256"], reused_exact_source=True,
                       SEC_filing=old.get("filing"))
        else:
            response = throttled_get(url, host_key=urlparse(url).hostname,
                min_interval=max(1., sec._min_interval()), headers={"User-Agent":sec._user_agent()}, timeout=25)
            file = HERE / "runtime/sources_v1" / (name + ".html")
            file.write_bytes(response.content)
            row.update(path=str(file), sha256=sha(file), http_status=response.status_code, reused_exact_source=False)
            response.raise_for_status()
        text_copy(row)
        row["status"] = "captured"
    except Exception as e:
        row.update(status="failure_retained", error_type=type(e).__name__)
    return row


def main():
    out = HERE / "runtime/sources_v1"
    out.mkdir(exist_ok=False)
    units = STUDIES / "broad_price_units_20261105_v1"
    known = read(units / "filings_parsed.json")["filings"] + read(units / "exhibits_parsed.json")["exhibits"]
    reuse = {r["url"]:r for r in known if r.get("url") and r.get("source_sha256")}
    # Resolve this filing's actual primaryDocument from its archived index, never guess a basename.
    tt = next(r for r in known if r.get("filing", {}).get("accessionNumber") == "0001466258-20-000089" and r["filing"]["primaryDocument"] in r["url"])
    notices = [(n, tt["url"] if n == "TT_completed_separation" else u) for n,u in NOTICES]
    save(out / "plan.json", dict(notices=[dict(name=n,url=u) for n,u in notices],
        cover_policy="Original 2019 annual report from the exact 2020 snapshot CIK; prior cached historical shard where necessary; preserve absent forms",
        current_web_copy_is_not_historical_publication_certification=True))
    rows = []
    for name, url in notices:
        row = capture(name, url, reuse)
        rows.append(row)
        save(out / "receipts.json", rows)
        print("PRIMARY_NOTICE",name,row["status"],flush=True)
        if row.get("http_status") in (403,429):
            # Do not bypass a refusal on this host. Other independent hosts can still be used later.
            break
    cache = STUDIES / "broad_universe_source_audit_20261105_v1/sec_raw"
    cover_rows = []
    for target in read(HERE / "protocol.json")["targets"]:
        if not target["candidate_available"]:
            continue
        symbol, cik = target["symbol"], target["raw_2020_cik"]
        root = cache / cik / "submissions.json"
        record = dict(symbol=symbol, cik=cik, role="original_2019_annual_cover")
        try:
            if not root.exists():
                record.update(status="original_issuer_index_not_cached")
            else:
                receipt = read(root.with_name("submissions.json.receipt.json"))
                assert sha(root) == receipt["sha256"]
                data = read(root)
                indexes = [(root, data["filings"]["recent"])]
                for shard in data["filings"].get("files", []):
                    file = cache / cik / shard["name"]
                    if shard["filingFrom"] <= "2020-12-31" and shard["filingTo"] >= "2020-01-01" and file.exists():
                        r = read(file.with_name(file.name + ".receipt.json"))
                        assert sha(file) == r["sha256"]
                        indexes.append((file, read(file)))
                found = []
                for path, index in indexes:
                    for i, form in enumerate(index["form"]):
                        if form == "10-K" and index["reportDate"][i] == "2019-12-31":
                            filing = {k:v[i] for k,v in index.items() if isinstance(v,list) and len(v)>i}
                            accession = filing["accessionNumber"].replace("-", "")
                            url = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession}/{filing['primaryDocument']}"
                            found.append((path, filing, url))
                if not found:
                    record.update(status="no_original_2019_annual_in_cached_index", index_path=str(root), index_sha256=sha(root))
                else:
                    assert len(found) == 1
                    path, filing, url = found[0]
                    record.update(capture(symbol+"_2019_annual",url,reuse), SEC_filing=filing,
                        index_path=str(path), index_sha256=sha(path), symbol=symbol, cik=cik)
        except Exception as e:
            record.update(status="failure_retained",error_type=type(e).__name__)
        cover_rows.append(record)
        save(out / "cover_receipts.json", cover_rows)
        print("ORIGINAL_COVER",symbol,record["status"],flush=True)
        if record.get("http_status") in (403,429): break
    save(HERE / "source_capture.json",dict(notices_attempted=len(rows),notices_captured=sum(r["status"]=="captured" for r in rows),
        covers_attempted=len(cover_rows),covers_captured=sum(r["status"]=="captured" for r in cover_rows),
        source_review_complete=False, full_strategy_admission=False))


if __name__ == "__main__": main()
