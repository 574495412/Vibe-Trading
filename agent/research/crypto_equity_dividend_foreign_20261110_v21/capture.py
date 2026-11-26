"""Capture primary notices without changing source data or any native account."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
from io import BytesIO
import json
from pathlib import Path

from pypdf import PdfReader
import requests

HERE = Path(__file__).resolve().parent


def capture(spec):
    name, url = spec["name"], spec["url"]
    suffix = ".pdf" if url.split("?")[0].lower().endswith(".pdf") else ".html"
    folder = HERE / "sources" / name
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / ("original" + suffix)
    receipt = {"name": name, "requested_url": url, "captured_at_utc": datetime.now(timezone.utc).isoformat(),
               "path": str(path), "role": spec.get("role", "primary event evidence, pending admission")}
    try:
        if path.exists():
            content = path.read_bytes()
            old = json.loads((folder / "receipt.json").read_text())
            assert old["requested_url"] == url
            receipt.update(old)
        else:
            response = requests.get(url, timeout=40)
            response.raise_for_status()
            content = response.content
            if suffix == ".pdf":
                assert content.startswith(b"%PDF"), "response is not a PDF"
            path.write_bytes(content)
            receipt.update(response_url=response.url, http_status=response.status_code)
        receipt.update(status="captured", sha256=hashlib.sha256(content).hexdigest())
        if suffix == ".pdf":
            pdf = PdfReader(BytesIO(content))
            pages = [{"page": i+1, "text": page.extract_text()} for i, page in enumerate(pdf.pages)]
            (folder / "pages.json").write_text(json.dumps(pages, indent=2, ensure_ascii=False) + "\n")
            (folder / "text.txt").write_text("\n\n".join(f"PAGE {p['page']}\n{p['text']}" for p in pages))
            receipt["pages"] = len(pages)
    except Exception as exc:
        receipt.update(status="failed", error=str(exc))
    (folder / "receipt.json").write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n")
    return receipt


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("spec")
    args = parser.parse_args()
    specs = json.loads(Path(args.spec).read_text())
    with ThreadPoolExecutor(max_workers=3) as pool:
        receipts = list(pool.map(capture, specs))
    print(json.dumps([{k: r.get(k) for k in ["name", "status", "pages", "error"]} for r in receipts], indent=2))


if __name__ == "__main__":
    main()
