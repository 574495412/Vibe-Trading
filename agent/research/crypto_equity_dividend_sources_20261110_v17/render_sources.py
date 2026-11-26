"""Read-only Poppler rendering of every page selected for bank event evidence."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent


def render(row):
    source = Path(row["path"])
    out = HERE / "runtime/page_renders" / f"{source.parent.name}_p{row['page']}"
    result = subprocess.run(["pdftoppm", "-f", str(row["page"]), "-l", str(row["page"]), "-singlefile",
                             "-scale-to", "1400", "-png", str(source), str(out)], capture_output=True, text=True)
    log = out.with_suffix(".log")
    log.write_text(result.stdout + result.stderr)
    image = out.with_suffix(".png")
    return {**row, "render_path": str(image), "render_exit_code": result.returncode,
            "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
            "render_sha256": hashlib.sha256(image.read_bytes()).hexdigest() if image.exists() else None,
            "log_path": str(log), "visually_observed": False}


def main():
    (HERE / "runtime/page_renders").mkdir(parents=True, exist_ok=True)
    rows = json.loads((HERE / "required_page_qa.json").read_text())
    # Separate distribution/dispatch exception used in the data-risk discussion.
    rows.append({"path": str(HERE / "sources/hkex_1398_2020072101076/original.pdf"), "page": 1,
                 "event_ids": ["1398.HK:2020-06-22:dividend"], "role": "autopay versus postal-dispatch exception"})
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(render, rows))
    (HERE / "page_render_receipts.json").write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n")
    print({"pages_rendered": len(results), "failed": sum(r["render_exit_code"] != 0 for r in results)})


if __name__ == "__main__":
    main()
