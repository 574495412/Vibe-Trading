"""Capture public research sources for inspection; never execute upstream code."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess

import requests
from bs4 import BeautifulSoup

HERE = Path(__file__).resolve().parent
SOURCES = {
    "robeco_conservative.pdf": "https://www.robeco.com/files/docm/docu-20230222-guide-to-conservative-investing-us.pdf",
    "aqr_integrated.pdf": "https://www.aqr.com/-/media/AQR/Documents/Insights/White-Papers/Long-Only-Style-Investing-Dont-Just-Mix-Integrate.pdf",
    "hsi_quality_growth_lowvol.pdf": "https://www.hsi.com.hk/static/uploads/contents/en/dl_centre/methodologies/IM_hsqglve.pdf",
    "alpha_momentum.pdf": "https://alphaarchitect.com/wp-content/uploads/2021/08/The_Quantitative_Momentum_Investing_Philosophy.pdf",
    "qc_sue.html": "https://www.quantconnect.com/research/15369/standardized-unexpected-earnings/",
    "qc_piotroski.html": "https://www.quantconnect.com/research/15728/piotroski-f-score-investing/",
    "qc_accrual.html": "https://www.quantconnect.com/research/15337/accrual-anomaly/",
    "alpha_vogel_video.html": "https://alphaarchitect.com/factor-investing-deep-dive-with-jack-vogel/",
    "aqr_qmj.html": "https://www.aqr.com/Insights/Research/Working-paper/Quality-minus-Junk",
    "aqr_value_momentum.html": "https://www.aqr.com/insights/research/journal-article/value-and-momentum-everywhere",
    "global_q_methodology.pdf": "https://global-q.org/uploads/1/2/2/6/122679606/factorstd_2025feb.pdf",
    "robeco_factor_zoo.html": "https://www.robeco.com/it-it/approfondimenti/2020/03/how-to-navigate-the-equity-factor-zoo",
}


def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n")


def fetch(item):
    name, url = item
    out = {"name": name, "url": url, "at_utc": datetime.now(timezone.utc).isoformat()}
    try:
        r = requests.get(url, timeout=40)
        out.update(status_code=r.status_code, final_url=r.url)
        r.raise_for_status()
        if name.endswith(".pdf") and not r.content.startswith(b"%PDF"):
            raise ValueError("Expected PDF bytes")
        p = HERE / "sources" / name
        p.parent.mkdir(parents=True, exist_ok=True)
        if p.exists() and p.read_bytes() != r.content:
            raise ValueError("Refusing changed source overwrite")
        p.write_bytes(r.content)
        out.update(path=str(p.relative_to(HERE)), sha256=hashlib.sha256(r.content).hexdigest(), bytes=len(r.content))
        if name.endswith(".html"):
            soup = BeautifulSoup(r.content, "html.parser")
            links = [{"text": a.get_text(" ", strip=True), "href": a.get("href")} for a in soup.find_all("a", href=True)]
            for node in soup(["script", "style", "noscript"]):
                node.decompose()
            p.with_suffix(".txt").write_text(soup.get_text("\n", strip=True))
            save(p.with_suffix(".links.json"), links)
    except Exception as exc:
        out["error"] = str(exc)
    return out


def repo(name):
    commit = subprocess.check_output(["git", "ls-remote", "https://github.com/" + name + ".git", "HEAD"], timeout=45).decode().split()[0]
    response = requests.get(f"https://api.github.com/repos/{name}/git/trees/{commit}?recursive=1", timeout=40)
    response.raise_for_status()
    tree = response.json()
    folder = name.replace("/", "__")
    save(HERE / "sources" / folder / "tree.json", tree)
    paths = [x["path"] for x in tree["tree"] if x["type"] == "blob"]
    selected = [p for p in paths if p.lower() in {"license", "license.txt", "license.md", "readme.md", "signaldoc.csv"}]
    if name.endswith("qmom"):
        selected += [p for p in paths if p.endswith((".py", ".ipynb"))]
    else:
        names = {"EarningsSurprise.py", "Mom12m.py", "NetPayoutYield.py", "PayoutYield.py", "GP.py", "AM.py", "BM.py", "Accruals.py", "High52.py", "ShareIss1Y.py", "fgr5yrLag.py", "Profitability.py"}
        selected += [p for p in paths if Path(p).name in names]
    with ThreadPoolExecutor(max_workers=5) as pool:
        files = list(pool.map(fetch, [(folder + "/" + p, f"https://raw.githubusercontent.com/{name}/{commit}/{p}") for p in sorted(set(selected))]))
    return {"repo": name, "commit": commit, "paths": paths, "files": files, "external_code_executed": False}


if __name__ == "__main__":
    if (HERE / "capture_manifest.json").exists():
        raise SystemExit("Existing capture retained")
    with ThreadPoolExecutor(max_workers=6) as pool:
        pages = list(pool.map(fetch, SOURCES.items()))
    repositories = []
    for name in ("quantrocket-codeload/qmom", "OpenSourceAP/CrossSection"):
        try:
            repositories.append(repo(name))
        except Exception as exc:
            repositories.append({"repo": name, "error": str(exc)})
    save(HERE / "capture_manifest.json", {"pages": pages, "repositories": repositories})
    print(json.dumps({"pages": len(pages), "errors": [x for x in pages if "error" in x], "repos": [{"repo": x["repo"], "commit": x.get("commit"), "error": x.get("error"), "files": len(x.get("files", []))} for x in repositories]}, indent=2))
