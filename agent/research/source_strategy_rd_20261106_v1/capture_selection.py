"""Download pinned method descriptions/code for source screening only."""

from concurrent.futures import ThreadPoolExecutor
import json
from capture_sources import HERE, capture_repo, fetch, save

manifest = json.loads((HERE / "source_manifest.json").read_text())
jobs = []
for repo in manifest:
    name = repo.get("repo")
    if name == "QuantConnect/Tutorials":
        selected = [
            p
            for p in repo["paths"]
            if p.startswith("04 Strategy Library/")
            and any("/" + number + " " in p for number in ["13", "14", "23", "33", "35", "136"])
            and p.endswith(".html")
        ]
    elif name == "ChadThackray/algotrading-for-beginners-2022":
        selected = ["2-backtesting/tutorial.py", "3-bot/bot.py"]
    elif name == "mementum/backtrader":
        selected = ["backtrader/strategies/sma_crossover.py", "backtrader/sizers/fixedsize.py"]
    else:
        continue
    for path in selected:
        jobs.append(
            (f"https://raw.githubusercontent.com/{name}/{repo['commit']}/{path}", name.replace("/", "__") + "/" + path)
        )

larry = capture_repo("hackingthemarkets/fullstack-trading-app")
manifest.append(larry)
for path in ["backtest.py"]:
    jobs.append(
        (
            f"https://raw.githubusercontent.com/{larry['repo']}/{larry['commit']}/{path}",
            "hackingthemarkets__fullstack-trading-app/" + path,
        )
    )
jobs.append(("https://www.optimalmomentum.com/global-equities-momentum/", "antonacci_gem.html"))


def get(pair):
    try:
        return fetch(*pair)
    except Exception as exc:
        return {"url": pair[0], "error": str(exc)}


with ThreadPoolExecutor(max_workers=4) as pool:
    results = list(pool.map(get, jobs))
save(HERE / "selection_sources.json", {"additional_repo": larry, "files": results})
print(
    json.dumps({"files": len(results), "errors": [r for r in results if "error" in r], "larry_commit": larry["commit"]})
)
