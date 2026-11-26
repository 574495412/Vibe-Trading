"""Original Gap common-share cover, separate from unchanged first source plan."""
from datetime import datetime, timezone
import requests
from bs4 import BeautifulSoup
from prepare import HERE, freeze, sha


def main():
    docs = {"GPS_2022_10K": "https://www.sec.gov/Archives/edgar/data/39911/000003991122000012/gps-20220129.htm",
        "GPS_2022_10K_index": "https://www.sec.gov/Archives/edgar/data/39911/000003991122000012/0000039911-22-000012-index.htm"}
    freeze(HERE / "supplement_capture_plan.json", dict(documents=docs, code_sha256=sha(__file__),
        role="Historical common-share identity only; not 2020 point-in-time source availability"))
    folder = HERE / "runtime/primary_sources"
    for name, url in docs.items():
        path = folder / (name + ".html")
        receipt = folder / (name + ".receipt.json")
        if receipt.exists():
            continue
        response = requests.get(url, headers={"User-Agent": "Vibe-Trading public academic research research@example.com"}, timeout=(15, 45))
        with path.open("xb") as handle:
            handle.write(response.content)
        text = folder / (name + ".txt")
        text.write_text(" ".join(BeautifulSoup(response.content, "html.parser").get_text(" ", strip=True).split()))
        freeze(receipt, dict(url=url, status=response.status_code, path=str(path), sha256=sha(path),
            text_path=str(text), text_sha256=sha(text), captured_at_utc=datetime.now(timezone.utc).isoformat()))
        print(name, response.status_code, flush=True)


if __name__ == "__main__":
    main()
