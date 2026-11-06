"""Capture public research references without executing external code."""

from pathlib import Path
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import requests
import subprocess
import os

H = Path(__file__).resolve().parent
D = H / "sources"
D.mkdir(exist_ok=True)


def fetch(url, path):
    r = requests.get(url, timeout=60, headers={"User-Agent": "source-bound-quant-research/1.0"})
    r.raise_for_status()
    p = D / path
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(r.content)
    return {
        "url": url,
        "final_url": r.url,
        "path": str(p),
        "sha256": hashlib.sha256(r.content).hexdigest(),
        "bytes": len(r.content),
        "at_utc": datetime.now(timezone.utc).isoformat(),
    }


def repo(name):
    folder = name.replace("/", "__")
    checkout = D / (folder + "_git")

    def git(*args):
        return (
            subprocess.check_output(
                ["git", *args], stderr=subprocess.PIPE, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"}
            )
            .decode()
            .strip()
        )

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
    selected = [p for p in paths if p.lower() in ("readme.md", "license", "license.md", "license.txt")]
    if name.startswith("nickmccullum/"):
        selected += [
            p
            for p in paths
            if p.startswith("finished_files/") and p.endswith("002_quantitative_momentum_strategy.ipynb")
        ]
    if name.startswith("ChadThackray/"):
        selected += [
            p
            for p in paths
            if p in ("backtest.py", "pairs_trading.py", "bounded_regulator.py")
            or (p.startswith("regime_switching/") and p.endswith(".py"))
        ]
    files = [fetch(f"https://raw.githubusercontent.com/{name}/{commit}/{p}", folder + "/" + p) for p in selected]
    return {
        "repo": name,
        "commit": commit,
        "license_check": "see pinned LICENSE if present; absent is not open-source permission",
        "files": files,
        "paths": paths,
        "api_fallback": "Unauthenticated API rate limited; git transport pinned HEAD instead",
    }


repos = [
    "nickmccullum/algorithmic-trading-python",
    "TheQuantPy/youtube-tutorials",
    "ChadThackray/regime-switching-2025",
]
with ThreadPoolExecutor(max_workers=3) as pool:
    results = list(pool.map(repo, repos))
(H / "github_sources.json").write_text(json.dumps(results, indent=2) + "\n")
urls = [
    ("https://www.nber.org/system/files/working_papers/w11824/w11824.pdf", "downside.pdf"),
    ("https://cmtassociation.org/wp-content/uploads/2025/01/Clenow-Using-Momentum.pdf", "clenow.pdf"),
    ("https://personal.lse.ac.uk/polk/research/TugOfWar.pdf", "tug.pdf"),
    ("https://w4.stern.nyu.edu/finance/docs/pdfs/Seminars/063f-sadka.pdf", "seasonality.pdf"),
    ("https://www.freecodecamp.org/news/algorithmic-trading-using-python-course/", "mccullum_course.html"),
    ("https://teddykoker.com/2019/05/momentum-strategy-from-stocks-on-the-move-in-python/", "koker_clenow.html"),
]


def get(pair):
    try:
        return fetch(*pair)
    except Exception as e:
        return {"url": pair[0], "error": str(e)}


with ThreadPoolExecutor(max_workers=4) as pool:
    papers = list(pool.map(get, urls))
(H / "web_sources.json").write_text(json.dumps(papers, indent=2) + "\n")
print(
    json.dumps(
        {
            "repositories": [{"repo": r["repo"], "commit": r["commit"], "files": len(r["files"])} for r in results],
            "web": [{"url": r["url"], "bytes": r.get("bytes"), "error": r.get("error")} for r in papers],
        }
    )
)
