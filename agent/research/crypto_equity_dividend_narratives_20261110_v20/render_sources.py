"""Read-only native PDF rendering; original notices are never rewritten."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess

from common import HERE, read, save, sha


def render(row):
    output = HERE / "runtime/page_renders"
    output.mkdir(parents=True, exist_ok=True)
    stem = Path(row["path"]).parent.name + f"_p{row['page']}"
    png = output / (stem + ".png")
    log = output / (stem + ".log")
    binary = HERE.parent / "crypto_equity_dividend_completion_20261110_v19/runtime/render_pdfkit"
    with log.open("w") as stream:
        result = subprocess.run([str(binary), str(row["path"]), str(row["page"]), str(png)], stdout=stream, stderr=subprocess.STDOUT)
    return {**row, "render_exit_code": result.returncode, "render_path": str(png),
            "render_sha256": sha(png) if result.returncode == 0 else None,
            "renderer": "native PDFKit read-only thumbnail", "visually_observed": False,
            "relevant_fields_match_extraction": False, "log_path": str(log)}


def main():
    assert not (HERE / "page_render_receipts.json").exists(), "retain completed QA; do not overwrite"
    with ThreadPoolExecutor(max_workers=3) as pool:
        rows = list(pool.map(render, read(HERE / "required_pages.json")))
    save(HERE / "page_render_receipts.json", rows)
    print({"pages": len(rows), "render_failures": sum(r["render_exit_code"] != 0 for r in rows), "visually_observed": 0})


if __name__ == "__main__":
    main()
