"""Use native document reader; every page, without text truncation."""

from pathlib import Path
import os
import sys
import json
import hashlib

H = Path(__file__).resolve().parent
sys.path.insert(0, str(H.parents[2] / "agent"))
os.environ["VIBE_TRADING_ALLOWED_FILE_ROOTS"] = str(H)
from src.tools.doc_reader_tool import DocReaderTool  # noqa: E402 - isolated project import path

manifest = []
for p in sorted((H / "sources").glob("*.pdf")):
    first = json.loads(DocReaderTool().execute(file_path=str(p), pages="1"))
    assert first["status"] == "ok", first
    pages = []
    for i in range(1, first["total_pages"] + 1):
        r = first if i == 1 else json.loads(DocReaderTool().execute(file_path=str(p), pages=str(i)))
        assert not r.get("truncated", False), (p, i)
        pages.append(r)
    out = p.with_suffix(".txt")
    out.write_text(
        "\n".join(
            f"PAGE {i}\n" + r.get("text", "[native reader could not extract this page]") for i, r in enumerate(pages, 1)
        )
    )
    p.with_suffix(".read_document.json").write_text(json.dumps(pages, indent=2))
    manifest.append(
        {
            "file": str(p),
            "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
            "pages": len(pages),
            "all_pages_native_read": all(r["status"] == "ok" for r in pages),
            "unread_pages": [i for i, r in enumerate(pages, 1) if r["status"] != "ok"],
            "text_sha256": hashlib.sha256(out.read_bytes()).hexdigest(),
        }
    )
    print(p.name, len(pages), flush=True)
(H / "document_receipts.json").write_text(json.dumps(manifest, indent=2) + "\n")
