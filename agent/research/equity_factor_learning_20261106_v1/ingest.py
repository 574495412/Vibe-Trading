"""Recover GitHub inventory without API and ingest PDF text with native reader."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

from capture import HERE, fetch, save


def git(*args):
    return subprocess.check_output(["git", *args], stderr=subprocess.PIPE, timeout=90).decode().strip()


repos = []
for name in ("quantrocket-codeload/qmom", "OpenSourceAP/CrossSection"):
    folder = name.replace("/", "__")
    clone = HERE / "sources" / (folder + "_git")
    if not clone.exists():
        git("-c", "core.hooksPath=/dev/null", "clone", "--depth", "1", "--filter=blob:none", "--no-checkout", "https://github.com/" + name + ".git", str(clone))
    commit = git("-C", str(clone), "rev-parse", "HEAD")
    paths = git("-C", str(clone), "ls-tree", "-r", "--name-only", commit).splitlines()
    selected = [p for p in paths if p.lower() in {"license", "license.txt", "license.md", "readme.md", "signaldoc.csv"}]
    if name.endswith("qmom"):
        selected += [p for p in paths if p.endswith((".py", ".ipynb"))]
    else:
        selected += [p for p in paths if Path(p).name in {"EarningsSurprise.py", "Mom12m.py", "NetPayoutYield.py", "PayoutYield.py", "GP.py", "BM.py", "Accruals.py", "High52.py", "ShareIss1Y.py", "Profitability.py"}]
    receipts = [fetch((folder + "/" + p, f"https://raw.githubusercontent.com/{name}/{commit}/{p}")) for p in sorted(set(selected))]
    repos.append({"repo": name, "commit": commit, "files": receipts, "paths": paths, "external_code_executed": False})
save(HERE / "repo_manifest.json", repos)
sys.path.insert(0, str(HERE.parents[2] / "agent"))
os.environ["VIBE_TRADING_ALLOWED_FILE_ROOTS"] = str(HERE)
from src.tools.doc_reader_tool import DocReaderTool  # noqa: E402

docs = []
for p in sorted((HERE / "sources").glob("*.pdf")):
    first = json.loads(DocReaderTool().execute(file_path=str(p), pages="1"))
    pages = [first]
    for i in range(2, first.get("total_pages", 0) + 1):
        pages.append(json.loads(DocReaderTool().execute(file_path=str(p), pages=str(i))))
    p.with_suffix(".txt").write_text("\n".join(f"PAGE {i}\n{r.get('text', '')}" for i, r in enumerate(pages, 1)))
    save(p.with_suffix(".read_document.json"), pages)
    docs.append({"file": str(p.relative_to(HERE)), "sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "total_pages": first.get("total_pages"), "pages_with_text": [i for i, r in enumerate(pages, 1) if r.get("text", "").strip()], "failed_or_truncated_pages": [i for i, r in enumerate(pages, 1) if r.get("status") != "ok" or r.get("truncated")], "ocr_quality": [r.get("ocr_quality") for r in pages], "scope": "Native text extraction; not a claim of visual inspection or reading every paragraph"})
    print(p.name, len(pages), flush=True)
save(HERE / "document_receipts.json", docs)
