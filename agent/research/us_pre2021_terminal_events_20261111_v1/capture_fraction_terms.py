"""Capture the exact incorporated PBCT contract, not a generic CIL assumption."""
from pathlib import Path
from urllib.parse import urljoin
from bs4 import BeautifulSoup
from capture_filings import capture
from common import HERE, read, save


def main():
    out = HERE / "runtime/fraction_terms_v1"
    out.mkdir(exist_ok=False)
    filing = next(r for r in read(HERE / "runtime/filings_v1/receipts.json")
                  if r["role"] == "completion_filing_candidate" and "PBCT" in r["symbols"])
    soup = BeautifulSoup(Path(filing["path"]).read_text(), "html.parser")
    rows = []
    for anchor in soup.find_all("a", href=True):
        label = anchor.get_text(" ",strip=True)
        if "Agreement and Plan of Merger" not in label and "Amendment No." not in label:
            continue
        url = urljoin(filing["url"],anchor["href"]).replace("http://www.sec.gov/", "https://www.sec.gov/")
        row = capture(out, "PBCT_terms_" + str(len(rows)+1), url)
        row.update(incorporated_label=label, source_parent=filing["url"])
        rows.append(row)
        save(out / "receipts.json",rows)
        print("PBCT_ORIGINAL_TERMS",row["status"],flush=True)
        if row.get("http_status") in (403,429):break


if __name__ == "__main__": main()
