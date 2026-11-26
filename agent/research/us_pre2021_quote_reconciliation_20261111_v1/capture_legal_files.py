"""One bounded attempt to retain the original issuer/SEC legal documents."""
from datetime import datetime, timezone
import requests
from common import HERE, save, sha

URLS = {
    "CBS_2019_completion": "https://ir.paramount.com/static-files/7d26e7e6-7ab9-40ec-8e7e-3b8a83cf6964",
    "PARA_2022_rename": "https://ir.paramount.com/node/67226/pdf",
    "CBS_2019_annual": "https://www.sec.gov/Archives/edgar/data/813828/000081382820000013/a2019k.htm",
}


def main():
    out = HERE / "runtime/legal_files_v1"
    out.mkdir(exist_ok=False)
    receipts = []
    for name, url in URLS.items():
        row = dict(name=name, url=url, captured_at=datetime.now(timezone.utc).isoformat())
        try:
            response = requests.get(url, timeout=25, headers={"User-Agent":"Vibe-Trading Research research@vibetrading.example"})
            path = out / (name + (".pdf" if response.content.startswith(b"%PDF") else ".html"))
            path.write_bytes(response.content)
            row.update(path=str(path), sha256=sha(path), http_status=response.status_code)
            response.raise_for_status()
            row["status"] = "captured"
        except Exception as error:
            row.update(status="failure_retained", error_type=type(error).__name__)
        receipts.append(row)
        save(out / "receipts.json", receipts)
        print("LEGAL_SOURCE", name, row["status"], flush=True)


if __name__ == "__main__":
    main()
