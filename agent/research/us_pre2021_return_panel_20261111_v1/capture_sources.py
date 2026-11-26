"""Freeze dated original-source rename leads; no price or strategy mutation."""
from datetime import datetime, timezone
import requests
from bs4 import BeautifulSoup
from prepare import HERE, freeze, read, sha

DOCUMENTS = {
    "BK_BNY": "https://www.bny.com/corporate/global/en/about-us/newsroom/press-release/bny-announces-planned-change-of-stock-ticker-symbol-to-bny-130465.html",
    "MMC_MRSH": "https://www.marsh.com/en/corp/about/news/marsh-mclennan-to-change-nyse-symbol-to-mrsh.html",
    "GPS_GAP": "https://www.gapinc.com/en-us/articles/2024/08/gap-inc-to-change-ticker-symbol-to-gap%E2%80%9D-on-august-",
    "RE_EG": "https://investors.everestglobal.com/news/news-details/2023/Everest-to-Rebrand-Company-Name-and-NYSE-Ticker-to-Reflect-its-Evolution-Global-Growth-and-Diversification-Strategy/default.aspx",
    "PEAK_DOC_completion": "https://www.sec.gov/Archives/edgar/data/765880/000110465924029661/tm247564d1_8k.htm",
    "EQR_VMRK_completion": "https://investors.avalonbay.com/sec-filings/all-sec-filings/content/0001104659-26-097833/tm2623381d1_ex99-1.htm",
    "EQR_VMRK_legal_structure": "https://www.sec.gov/Archives/edgar/data/931182/000119312526453735/vmrk-20260930.htm",
}


def main():
    freeze(HERE / "source_capture_plan.json", dict(documents=DOCUMENTS, code_sha256=sha(__file__),
        role="Retrospective primary identity corroboration; later corporate actions not historical signals"))
    folder = HERE / "runtime/primary_sources"
    folder.mkdir(parents=True, exist_ok=True)
    outcomes = []
    for name, url in DOCUMENTS.items():
        path = folder / (name + ".html")
        receipt_path = folder / (name + ".receipt.json")
        if receipt_path.exists():
            row = read(receipt_path)
            assert row["url"] == url and sha(path) == row["sha256"]
        else:
            try:
                response = requests.get(url, headers={"User-Agent": "Vibe-Trading public academic research research@example.com"}, timeout=(15, 45))
                with path.open("xb") as handle:
                    handle.write(response.content)
                text = BeautifulSoup(response.content, "html.parser").get_text(" ", strip=True)
                text_path = folder / (name + ".txt")
                text_path.write_text(" ".join(text.split()))
                row = dict(name=name, url=url, status=response.status_code, path=str(path), sha256=sha(path),
                    text_path=str(text_path), text_sha256=sha(text_path), captured_at_utc=datetime.now(timezone.utc).isoformat(),
                    publisher_clock_not_certified=True)
            except requests.RequestException as error:
                row = dict(name=name, url=url, status="request_failed", error=repr(error),
                    captured_at_utc=datetime.now(timezone.utc).isoformat())
            freeze(receipt_path, row)
        outcomes.append(row)
        print(name, row["status"], flush=True)
    freeze(HERE / "source_receipts.json", outcomes)


if __name__ == "__main__":
    main()
