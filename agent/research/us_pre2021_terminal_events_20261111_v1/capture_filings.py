"""Archive one original completion filing per issuer plus linked news exhibits."""
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse
import re

from bs4 import BeautifulSoup
from backtest.loaders._http import throttled_get
from backtest.loaders import sec_edgar_client as sec
from common import HERE, read, save, sha


def capture(folder, name, url):
    row = dict(url=url, captured_at=datetime.now(timezone.utc).isoformat())
    try:
        response = throttled_get(url, host_key=sec._HOST_KEY, min_interval=max(1.,sec._min_interval()),
            headers={"User-Agent":sec._user_agent()}, timeout=25)
        path = folder / (name + ".html")
        path.write_bytes(response.content)
        row.update(path=str(path), sha256=sha(path), http_status=response.status_code)
        response.raise_for_status()
        soup = BeautifulSoup(response.content, "html.parser")
        text = " ".join(soup.get_text(" ",strip=True).split())
        text_path = folder / (name + ".txt")
        text_path.write_text(text)
        row.update(status="captured", text_path=str(text_path), text_sha256=sha(text_path))
    except Exception as error:
        row.update(status="failure_retained", error_type=type(error).__name__)
    return row


def main():
    out = HERE / "runtime/filings_v1"
    out.mkdir(exist_ok=False)
    indexes = read(HERE / "runtime/indexes_v1/receipts.json")
    plan = []
    for row in indexes:
        found = {}
        for matched in row.get("matches", []):
            for filing in matched["selected_filings"]:
                if filing["form"] == "8-K" and "2.01" in filing.get("items", "").split(","):
                    found[filing["accessionNumber"]] = filing
        # Do not treat later financing-only Item2.03 as legal completion.
        if found:
            picked = sorted(found.values(), key=lambda r:(r["filingDate"],r["accessionNumber"]))[0]
            plan.append(dict(issuer_cik=row["issuer_cik"], symbols=[m["symbol"] for m in row["matches"]],
                             index_path=row["path"], index_sha256=row["sha256"], filing=picked))
    save(out / "plan.json", dict(selection="earliest Item2.01 original 8-K in frozen quote-end window per issuer",
        filings=plan, press_exhibits_per_filing_maximum=2, no_legal_terms_inferred_from_titles=True))
    receipts = []
    for number, item in enumerate(plan, 1):
        filing = item["filing"]
        name = item["issuer_cik"] + "_" + filing["accessionNumber"]
        row = capture(out, name, filing["url"])
        row.update(role="completion_filing_candidate", issuer_cik=item["issuer_cik"], symbols=item["symbols"],
                   original_SEC_index_filing=filing)
        receipts.append(row)
        save(out / "receipts.json", receipts)
        print("TERMINAL_FILING", number, len(plan), item["symbols"], row["status"], flush=True)
        if row.get("http_status") in (403,429): break
        if row["status"] != "captured": continue
        soup = BeautifulSoup(Path(row["path"]).read_text(), "html.parser")
        links = []
        for anchor in soup.find_all("a", href=True):
            url = urljoin(filing["url"], anchor["href"])
            label = anchor.get_text(" ",strip=True)
            href = urlparse(url).path.lower()
            if (urlparse(url).hostname == "www.sec.gov" and "/Archives/edgar/data/" in url
                    and (re.search(r"(?:ex|exhibit)[^/]*99|ex99|ex_99|ex-99|dex99", href)
                         or re.search(r"exhibit\s+99\.[12]", label, re.I)) and url not in links):
                links.append(url)
        for i, url in enumerate(links[:2]):
            news = capture(out, name + "_news" + str(i+1), url)
            news.update(role="original_linked_news_exhibit", issuer_cik=item["issuer_cik"],
                        symbols=item["symbols"], parent_url=filing["url"])
            receipts.append(news)
            save(out / "receipts.json", receipts)
            if news.get("http_status") in (403,429): break
        if receipts[-1].get("http_status") in (403,429): break
    save(HERE / "filing_capture.json", dict(planned_issuer_filings=len(plan),
        completed_issuer_filings=sum(r["role"] == "completion_filing_candidate" and r["status"] == "captured" for r in receipts),
        captured_news_exhibits=sum(r["role"] == "original_linked_news_exhibit" and r["status"] == "captured" for r in receipts),
        receipts=str(out / "receipts.json"), source_review_complete=False, full_strategy_admission=False))


if __name__ == "__main__": main()
