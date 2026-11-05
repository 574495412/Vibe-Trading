"""Download fixed public GitHub archives and primary event documents; never run them."""
from __future__ import annotations
import concurrent.futures
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import urllib.request

ROOT = Path(__file__).resolve().parent
SOURCES = [
    ("pitindex.zip", "https://codeload.github.com/arielNacamulli/pitindex/zip/2df030e5c9be7c83cf4b28c3d8597d74d274757e"),
    ("us-markets-timemachine.zip", "https://codeload.github.com/supermodo/us-markets-timemachine/zip/65aa0ba365eab7fd343ea2c2bcc941edc7d23433"),
    ("ctXS_nasdaq_notice.html", "https://www.nasdaqtrader.com/TraderNews.aspx?id=eca2022-262"),
    ("info_8k.html", "https://www.sec.gov/Archives/edgar/data/1598014/000119312522056012/d315930d8k.htm"),
    ("twtr_8k.html", "https://www.sec.gov/Archives/edgar/data/1418091/000119312522272772/d411753d8k.htm"),
    ("twtr_8k_index.html", "https://www.sec.gov/Archives/edgar/data/1418091/000119312522272772/0001193125-22-272772-index.htm"),
    ("dre_acquisition.html", "https://www.prologis.com/duke-realty-acquisition"),
    ("info_share_exchange.html", "https://investor.spglobal.com/shareholder-services/Exchange-of-Shares-IHS-Markit-shareholders/default.aspx"),
]

def download(source):
    name, url = source
    dest = ROOT / "raw" / name
    rec = {"file": "raw/" + name, "url": url,
           "checked_at": dt.datetime.now(dt.timezone.utc).isoformat()}
    try:
        if dest.exists():
            data = dest.read_bytes()
            rec["reused_local"] = True
        else:
            req = urllib.request.Request(url, headers={"User-Agent": "Vibe-Trading public research source inspection"})
            with urllib.request.urlopen(req, timeout=90) as response:
                data = response.read(250_000_001)
                if len(data) > 250_000_000:
                    raise ValueError("Download exceeds 250 MB bound")
                rec.update(retrieved_at=rec["checked_at"],status=response.status, final_url=response.url,
                           last_modified=response.headers.get("Last-Modified"),
                           content_type=response.headers.get("Content-Type"))
            if name.endswith(".zip") and not data.startswith(b"PK"):
                raise ValueError("Expected ZIP signature")
            if not data:
                raise ValueError("Empty response")
            tmp = dest.with_suffix(dest.suffix + ".part")
            tmp.write_bytes(data)
            tmp.replace(dest)
        rec.update(bytes=len(data), sha256=hashlib.sha256(data).hexdigest(), downloaded=True)
    except Exception as error:
        rec.update(downloaded=False, error=f"{type(error).__name__}: {error}")
    print(json.dumps(rec), flush=True)
    return rec

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--include-large-archive",action="store_true",
                        help="Also fetch the ~180 MB TimeMachine archive, whose listing snapshots start in 2026")
    args = parser.parse_args()
    (ROOT / "raw").mkdir(exist_ok=True)
    selected = [r for r in SOURCES if args.include_large_archive or r[0] != "us-markets-timemachine.zip"]
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        receipts = list(pool.map(download, selected))
    (ROOT / "download_manifest.json").write_text(json.dumps(receipts, indent=2) + "\n")
