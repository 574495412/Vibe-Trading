"""Verify source bytes and native source-only state, not strategy profitability."""
import ast
from datetime import datetime, timezone
import hashlib
import json
import re
import sqlite3
import subprocess

from capture import HERE, save


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


initial = json.loads((HERE / "capture_manifest.json").read_text())
extra = json.loads((HERE / "additional_capture_manifest.json").read_text())
repos = json.loads((HERE / "repo_manifest.json").read_text())
receipts = initial["pages"] + extra + [f for r in repos for f in r["files"]]
verified = []
for row in receipts:
    if "error" in row:
        continue
    p = HERE / row["path"]
    assert sha(p) == row["sha256"], p
    verified.append(row["path"])
pdfs = []
for p in sorted((HERE / "sources").glob("*.pdf")):
    pages = json.loads(p.with_suffix(".read_document.json").read_text())
    assert len(pages) == pages[0]["total_pages"]
    assert all(r.get("status") == "ok" and r.get("text", "").strip() and not r.get("truncated") for r in pages), p
    pdfs.append({"file": str(p.relative_to(HERE)), "sha256": sha(p), "pages": len(pages), "text_sha256": sha(p.with_suffix(".txt"))})
catalog = json.loads((HERE / "source_catalog.json").read_text())
db = sqlite3.connect((HERE / "runtime/strategy_store.db").as_uri() + "?mode=ro", uri=True)
db.row_factory = sqlite3.Row
artifacts = [dict(r) for r in db.execute("SELECT id,name,status,validation_status,artifact_version,signal_engine_path,run_dir FROM artifacts")]
benches = db.execute("SELECT COUNT(*) FROM bench_history").fetchone()[0]
db.close()
assert len(artifacts) == sum(p["register"] for p in catalog["profiles"]) == 5
assert benches == 0
assert all(a["status"] == "created" and a["validation_status"] == "unvalidated" and a["artifact_version"] == sha(HERE / "source_catalog.json") and a["run_dir"] is None for a in artifacts)
for p in HERE.glob("*.py"):
    ast.parse(p.read_text(), filename=str(p))
for target in re.findall(r"\]\(([^)]+)\)", (HERE / "README.md").read_text()):
    if not target.startswith("https://") and target != "verification.json":
        assert (HERE / target).exists(), target
save(HERE / "verification.json", {
    "at_utc": datetime.now(timezone.utc).isoformat(),
    "repository_head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=HERE).decode().strip(),
    "repository_branch": subprocess.check_output(["git", "branch", "--show-current"], cwd=HERE).decode().strip(),
    "source_capture_hashes_verified": len(verified), "source_paths": verified,
    "failed_page_captures_retained": [r for r in receipts if "error" in r],
    "pdf_extraction": pdfs, "pdf_pages_extracted": sum(p["pages"] for p in pdfs),
    "actual_native_artifacts": artifacts, "actual_bench_rows": benches,
    "python_syntax": "PASS", "local_readme_links": "PASS",
    "economic_result": "NOT_RUN", "superior_strategy_found": False,
    "completed_scope": "Internet source learning, code comparisons, local data inventory and native source registration",
    "remaining_objective": "Develop and demonstrate substantially stronger strategies through comparable complete native historical accounts",
    "files": {p.name: sha(p) for p in HERE.iterdir() if p.is_file() and p.name != "verification.json"},
})
print(json.dumps({"source_hashes": len(verified), "pdf_pages": sum(p["pages"] for p in pdfs), "native_definitions": len(artifacts), "bench_rows": benches, "syntax_and_links": "PASS"}))
