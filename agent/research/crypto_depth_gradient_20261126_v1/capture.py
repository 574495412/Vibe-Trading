"""Project checksummed Binance depth archives to frozen decision clocks."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from subprocess import check_output
import sys
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from zipfile import ZipFile

import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from crypto_panic_rebound_20261126_v1.study import AGENT, BTC, FT, checked, read, receipt, write


ROOT = "https://data.binance.vision/data/futures/um/daily/bookDepth"
BASE = FT / "user_data/crypto_quant/nfi80_extended_windows_20261126_v1"
PROTOCOL = HERE / "protocol.json"
BANDS = (-5, -1, 1, 5)
FIVE_MIN = pd.Timedelta(minutes=5)
LOOKBACK = 6 * FIVE_MIN
END_LAG = pd.Timedelta(seconds=5)
MAX_ARCHIVE = 4 * 1024**2


def freeze():
    rule = read(PROTOCOL)
    sources = [PROTOCOL, Path(__file__), HERE / "study.py",
               HERE.parent / "crypto_panic_rebound_20261126_v1/study.py",
               HERE.parent / "perp_discount_reversal_20261126_v1/study.py",
               AGENT / "src/factors/registry.py", AGENT / "src/factors/factor_analysis_core.py",
               AGENT / "src/tools/factor_analysis_tool.py", *sorted((HERE / "zoo/core").glob("*.py"))]
    plans = {str(year): receipt(BASE / f"annual_{year}/registrations/original-plan.json")
             for year in rule["years"]}
    return {"source_files": [receipt(path) for path in sources], "plans": plans,
            "vibe_git_head": check_output(["git", "rev-parse", "HEAD"], cwd=AGENT.parent, text=True).strip(),
            "economic_labels_observed": False}


def download(url, limit):
    request = Request(url, headers={"User-Agent": "Vibe-Trading historical archive research"})
    for attempt in range(3):
        try:
            with urlopen(request, timeout=12) as response:
                binary = response.read(limit + 1)
            if len(binary) > limit:
                raise ValueError("Source exceeds the declared archive limit")
            return binary
        except HTTPError as error:
            if error.code not in {429, 500, 502, 503, 504} or attempt == 2:
                raise
        except (URLError, TimeoutError):
            if attempt == 2:
                raise


def observations(raw, day):
    if list(raw.columns) != ["timestamp", "percentage", "depth", "notional"]:
        raise ValueError("Unexpected Binance depth columns")
    raw["timestamp"] = pd.to_datetime(raw.timestamp, utc=True)
    assert raw.timestamp.dt.normalize().eq(day).all()
    assert raw.timestamp.is_monotonic_increasing
    wanted = raw.loc[raw.percentage.isin(BANDS)]
    duplicated = wanted.loc[wanted[["timestamp", "percentage"]].duplicated(keep=False), "timestamp"]
    wanted = wanted.loc[~wanted.timestamp.isin(duplicated)]
    if set(wanted.percentage) != set(BANDS):
        empty = pd.DataFrame(columns=["near", "deep"], index=pd.DatetimeIndex([], tz="UTC"))
        return empty, {"duplicate_times": int(duplicated.nunique()), "invalid_paired_depth_times": 0}
    shaped = wanted.pivot(index="timestamp", columns="percentage", values=["depth", "notional"]).dropna()
    depth = shaped["depth"]
    implied = shaped["notional"].div(depth.where(depth.gt(0)))
    valid = np.isfinite(shaped).all(axis=1) & shaped.ge(0).all(axis=1)
    valid &= depth.gt(0).eq(shaped["notional"].gt(0)).all(axis=1)
    valid &= depth[-5].add(1e-8 + depth[-5] * 1e-10).ge(depth[-1])
    valid &= depth[5].add(1e-8 + depth[5] * 1e-10).ge(depth[1])
    for width in (1, 5):
        in_both = implied[-width].notna() & implied[width].notna()
        valid &= ~in_both | implied[-width].le(implied[width] * (1 + 1e-10))
    depth = depth.loc[valid]
    result = {}
    for name, width in (("near", 1), ("deep", 5)):
        total = depth[-width] + depth[width]
        result[name] = (depth[-width] - depth[width]).div(total.where(total > 0))
    return pd.DataFrame(result).dropna(), {
        "duplicate_times": int(duplicated.nunique()), "invalid_paired_depth_times": int((~valid).sum()),
    }


def summarize(snapshot, clock):
    seen = snapshot.loc[(snapshot.index >= clock - LOOKBACK) & (snapshot.index <= clock - END_LAG)]
    slots = seen.groupby(seen.index.floor("5min"))
    n = slots.size()
    if len(n) != 6 or n.min() < 6:
        return None
    relative = slots.median().mean()
    manual = []
    for start in pd.date_range(clock - LOOKBACK, clock, freq=FIVE_MIN, inclusive="left"):
        sample = seen.loc[(seen.index >= start) & (seen.index < start + FIVE_MIN)]
        manual.append(np.median(sample.to_numpy(), axis=0))
    np.testing.assert_allclose(relative, np.mean(manual, axis=0), atol=1e-12, rtol=0)
    assert seen.index.max() <= clock - END_LAG
    return {"time": clock.isoformat(), "near": float(relative.near), "deep": float(relative.deep),
            "snapshots": len(seen), "latest_source": seen.index.max().isoformat()}


def capture(task):
    day, pair, hours = task
    symbol = pair.split("/", 1)[0] + "USDT"
    stem = f"{symbol}-bookDepth-{day:%Y-%m-%d}"
    url = f"{ROOT}/{symbol}/{stem}.zip"
    row = {"pair": pair, "date": day.date().isoformat(), "url": url}
    try:
        blob = download(url, MAX_ARCHIVE)
        checksum = download(url + ".CHECKSUM", 2048)
    except HTTPError as error:
        return dict(row, status=f"http_{error.code}")
    except (URLError, TimeoutError, ValueError) as error:
        return dict(row, status=type(error).__name__)
    digest = sha256(blob).hexdigest()
    values = checksum.decode("ascii").split()
    assert len(values) == 2 and values[0] == digest and values[1].lstrip("*") == stem + ".zip"
    with ZipFile(BytesIO(blob)) as archive:
        assert archive.namelist() == [stem + ".csv"]
        with archive.open(stem + ".csv") as handle:
            data = pd.read_csv(handle)
    snapshots, rejected = observations(data, day)
    points = [summarize(snapshots, day + pd.Timedelta(hours=hour)) for hour in hours]
    return dict(row, status="ok", sha256=digest, bytes=len(blob), parsed_rows=len(data),
                paired_snapshots=len(snapshots), rejected=rejected,
                points=[point for point in points if point is not None])


def cohorts(frozen, rule):
    for year, source in frozen["plans"].items():
        plan = read(checked(source))
        schedule = read(checked(plan["historical_schedule"]))["days"]
        for month in range(1, 13):
            for dom in rule["days_of_month"]:
                day = pd.Timestamp(year=int(year), month=month, day=dom, tz="UTC")
                record = schedule[day.date().isoformat()]
                assert pd.Timestamp(record["latest_input_close"]) < day
                ranked = record["pairs"]
                assert len(set(ranked)) == 80
                pairs = [pair for pair in ranked if pair != BTC][:rule["sampled_alts"]]
                yield day, [(day, pair, tuple(rule["decision_hours_utc"])) for pair in pairs]


def main():
    rule = read(PROTOCOL)
    frozen = freeze()
    anchor = HERE / "freeze.json"
    if anchor.exists():
        assert frozen == read(anchor)
    else:
        write(anchor, frozen)
    target = HERE / "days"
    target.mkdir(exist_ok=True)
    batches = {}
    with ThreadPoolExecutor(max_workers=8) as pool:
        for day, inputs in cohorts(frozen, rule):
            report = target / f"{day:%Y-%m-%d}.json"
            if not report.exists():
                results = list(pool.map(capture, inputs))
                write(report, {"day": day.isoformat(), "rows": results})
            else:
                results = read(report)["rows"]
                assert [(x["date"], x["pair"]) for x in results] == [(day.date().isoformat(), p) for _, p, _ in inputs]
            batches[day.date().isoformat()] = receipt(report)
            print(day.date(), sum(x["status"] == "ok" for x in results), "of", len(results), flush=True)
    write(HERE / "inputs.json", {"freeze": receipt(anchor), "days": batches,
                                 "completed_at": datetime.now(timezone.utc).isoformat()})


if __name__ == "__main__":
    main()
