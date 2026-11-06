"""Capture primary public sources without importing or running their code."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
import argparse
import hashlib
import json
import os
import subprocess
import requests

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def git(*args):
    return (
        subprocess.check_output(
            ["git", *args], stderr=subprocess.PIPE, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"}, timeout=90
        )
        .decode()
        .strip()
    )


def snapshot():
    destination = HERE / "source_audit.json"
    if destination.exists():
        raise FileExistsError("Keep initial snapshot immutable")
    protected = []
    for root in (
        Path.home() / ".vibe-trading/longbridge-paper-10000",
        Path.home() / ".vibe-trading/longbridge-paper-hk-100000",
    ):
        release = root / "execution_release.json"
        status = root / "status.json"
        protected.append(
            {
                "release_path": str(release),
                "release_sha256": sha(release),
                "status_path": str(status),
                "status_snapshot": json.loads(status.read_text()),
            }
        )
    files = [
        ROOT / "agent/src/trading" / name
        for name in (
            "longbridge_etf_paper.py",
            "longbridge_paper_runtime.py",
            "longbridge_paper_execution.py",
            "longbridge_hk_paper.py",
        )
    ]
    files += [
        Path.home() / "Library/LaunchAgents" / name
        for name in ("com.vibetrading.longbridge-paper-10000.plist", "com.vibetrading.longbridge-paper-hk-100000.plist")
    ]
    # Status is dynamic observation; source, release and launch configuration are protected.
    save(
        destination,
        {
            "at_utc": datetime.now(timezone.utc).isoformat(),
            "branch": git("branch", "--show-current"),
            "head": git("rev-parse", "HEAD"),
            "dirty_tree": git("status", "--short").splitlines(),
            "protected_services": protected,
            "protected_files": [{"path": str(p), "sha256": sha(p)} for p in files],
            "authorization": "isolated research only; no service changes or broker calls",
            "prior_batches": [
                "native_factor_migration_20261106_v1",
                "paper_factor_rd_20261106_v1",
                "multisource_factor_rd_20261106_v1",
                "factor_etf_combinations_20261105_v1",
            ],
        },
    )


def fetch(url, relative):
    path = HERE / "sources" / relative
    response = requests.get(url, timeout=45, headers={"User-Agent": "source-bound-quant-research/1.0"})
    response.raise_for_status()
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_bytes() != response.content:
        raise RuntimeError("Refusing to overwrite different source capture " + str(path))
    path.write_bytes(response.content)
    return {
        "url": url,
        "final_url": response.url,
        "path": str(path.relative_to(HERE)),
        "sha256": sha(path),
        "bytes": path.stat().st_size,
        "captured_at": datetime.now(timezone.utc).isoformat(),
    }


def capture_repo(name):
    folder = name.replace("/", "__")
    checkout = HERE / "sources" / (folder + "_git")
    checkout.parent.mkdir(exist_ok=True)
    if not checkout.exists():
        git(
            "-c",
            "core.hooksPath=/dev/null",
            "clone",
            "--depth",
            "1",
            "--filter=blob:none",
            "--no-checkout",
            "https://github.com/" + name + ".git",
            str(checkout),
        )
    commit = git("-C", str(checkout), "rev-parse", "HEAD")
    paths = git("-C", str(checkout), "ls-tree", "-r", "--name-only", commit).splitlines()
    files = []
    for path in paths:
        if path.lower() in ("readme.md", "license", "license.md", "license.txt"):
            files.append(fetch(f"https://raw.githubusercontent.com/{name}/{commit}/{path}", folder + "/" + path))
    return {"repo": name, "commit": commit, "paths": paths, "files": files, "executed_external_code": False}


def guarded(item):
    kind, source, relative = item
    try:
        return capture_repo(source) if kind == "repo" else fetch(source, relative)
    except Exception as exc:
        return {"source": source, "error": str(exc), "at_utc": datetime.now(timezone.utc).isoformat()}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", action="store_true")
    args = parser.parse_args()
    if args.snapshot:
        snapshot()
        return
    jobs = [
        ("repo", name, "")
        for name in (
            "QuantConnect/Tutorials",
            "ChadThackray/algotrading-for-beginners-2022",
            "hackingthemarkets/backtrader",
            "mementum/backtrader",
        )
    ]
    jobs += [
        ("web", url, name)
        for url, name in (
            ("https://mebfaber.com/wp-content/uploads/2016/05/SSRN-id962461.pdf", "faber.pdf"),
            ("https://mebfaber.com/timing-model/", "faber_faq.html"),
            ("https://www.optimalmomentum.com/dual-momentum-investing/", "antonacci.html"),
            (
                "https://teddykoker.com/2019/05/momentum-strategy-from-stocks-on-the-move-in-python/",
                "koker_clenow.html",
            ),
            ("https://www.quantconnect.com/docs/v2/writing-algorithms/strategy-library", "qc_library.html"),
        )
    ]
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(guarded, jobs))
    save(HERE / "source_manifest.json", rows)
    print(
        json.dumps(
            [{k: v for k, v in r.items() if k in ("repo", "commit", "url", "bytes", "error", "source")} for r in rows]
        )
    )


if __name__ == "__main__":
    main()
