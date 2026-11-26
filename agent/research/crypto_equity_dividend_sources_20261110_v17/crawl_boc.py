"""Preserve issuer archive pages and discover ordinary-dividend notice chains."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup
import requests

HERE = Path(__file__).resolve().parent
BASE = "https://www.boc.cn/en/investor/ir2/"


def page(i):
    url = BASE + ("index.html" if i == 0 else f"index_{i}.html")
    file = HERE / "sources/boc_archive" / f"index_{i}.html"
    try:
        if not file.exists():
            response = requests.get(url, timeout=30)
            response.raise_for_status()
            file.write_bytes(response.content)
        soup = BeautifulSoup(file.read_bytes(), "html.parser")
        rows = []
        for a in soup.find_all("a", href=True):
            if not a["href"].startswith("./20"):
                continue
            row = a.find_parent("tr")
            match = re.search(r"\[\s*(\d{4}-\d{2}-\d{2})\s*\]", row.get_text(" ", strip=True))
            assert match
            title = a.get_text(" ", strip=True)
            if not "2018-01-01" <= match[1] <= "2026-09-30":
                continue
            ordinary_dividend = "dividend" in title.lower() and "preference" not in title.lower()
            ordinary_agm = "poll results" in title.lower() and "annual general meeting" in title.lower()
            if ordinary_dividend or ordinary_agm:
                rows.append({"title": title, "date": match[1], "url": urljoin(url, a["href"]),
                             "archive_url": url, "archive_sha256": hashlib.sha256(file.read_bytes()).hexdigest()})
        return {"url": url, "status": "captured", "rows": rows, "sha256": hashlib.sha256(file.read_bytes()).hexdigest()}
    except Exception as exc:
        return {"url": url, "status": "failed", "error": str(exc), "rows": []}


def detail(row):
    file = HERE / "sources/boc_archive" / (Path(row["url"]).name)
    try:
        if not file.exists():
            response = requests.get(row["url"], timeout=30)
            response.raise_for_status()
            file.write_bytes(response.content)
        soup = BeautifulSoup(file.read_bytes(), "html.parser")
        attachments = [urljoin(row["url"], a["href"]) for a in soup.find_all("a", href=True)
                       if ".pdf" in a["href"].lower()]
        return {**row, "detail_path": str(file), "detail_sha256": hashlib.sha256(file.read_bytes()).hexdigest(),
                "status": "captured", "pdf_urls": list(dict.fromkeys(attachments))}
    except Exception as exc:
        return {**row, "status": "failed", "error": str(exc)}


def main():
    folder = HERE / "sources/boc_archive"
    folder.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        pages = list(pool.map(page, range(56)))
    rows = {r["url"]: r for p in pages for r in p["rows"]}
    with ThreadPoolExecutor(max_workers=3) as pool:
        notices = list(pool.map(detail, rows.values()))
    (HERE / "boc_archive_discovery.json").write_text(json.dumps({"captured_at_utc": datetime.now(timezone.utc).isoformat(),
        "pages": pages, "notices": notices}, indent=2, ensure_ascii=False) + "\n")
    specs = [{"name": "boc_archive_" + Path(url).stem, "url": url, "role": r["title"] + "; issuer page dated " + r["date"]}
             for r in notices for url in r.get("pdf_urls", [])]
    unique = {s["url"]: s for s in specs}
    (HERE / "source_spec_boc_archive.json").write_text(json.dumps(list(unique.values()), indent=2, ensure_ascii=False) + "\n")
    print({"pages_captured": sum(p["status"] == "captured" for p in pages), "pages_failed": sum(p["status"] != "captured" for p in pages),
           "notices": len(notices), "pdfs": len(unique), "notice_dates": sorted(set(r["date"][:4] for r in notices))})


if __name__ == "__main__":
    main()
