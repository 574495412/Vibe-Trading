"""Test whether top-trader short size relative to account breadth predicts covering."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import urlopen
from zipfile import ZipFile
import sys

import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from crypto_panic_rebound_20261126_v1.study import (
    AGENT, BTC, DELAY, FT, PARENT, Registry, checked, native_review, price_input, read,
    receipt, symbol_file, write,
)
from perp_discount_reversal_20261126_v1.study import summarize_tail


BASE = FT / "user_data/crypto_quant/nfi80_extended_windows_20261126_v1"
ROOT = "https://data.binance.vision/data/futures/um/daily/metrics"
PLANS = {str(year): BASE / f"annual_{year}/registrations/original-plan.json" for year in (2024, 2025)}
PLANS["2026"] = PARENT
FIELDS = ("sum_open_interest", "count_toptrader_long_short_ratio", "sum_toptrader_long_short_ratio")
NAMES = tuple(f"core_size_gap_{name}" for name in ("growth", "gap", "position"))
HOLD = {"4h": pd.Timedelta(hours=4), "24h": pd.Timedelta(days=1)}
AGE = pd.Timedelta(minutes=10)
PAST = pd.Timedelta(hours=2)
HOURS = (4, 8, 12, 16, 20)


def schedule(plan):
    state = read(checked(plan["historical_schedule"]))["days"]
    start, stop = map(pd.Timestamp, (plan["start"], plan["comparison_end"]))
    for midnight in pd.date_range(start.normalize(), stop.normalize(), freq="D"):
        if midnight.day not in (3, 17) or midnight + min(HOLD.values()) + DELAY >= stop:
            continue
        key = midnight.date().isoformat()
        snapshot = state[key]
        assert len(set(snapshot["pairs"])) == 80
        assert pd.Timestamp(snapshot["latest_input_close"]) < midnight
        pairs = [pair for pair in snapshot["pairs"] if pair != BTC][:32]
        yield midnight, pairs


def download(url, maximum):
    for attempt in range(3):
        try:
            with urlopen(url, timeout=12) as reply:
                payload = reply.read(maximum + 1)
            if len(payload) > maximum:
                raise ValueError("Metrics archive exceeded byte limit")
            return payload
        except HTTPError as error:
            if error.code not in (429, 500, 502, 503, 504) or attempt == 2:
                raise
        except (URLError, TimeoutError):
            if attempt == 2:
                raise


def observations(task):
    day, pair = task
    symbol = pair.split("/")[0] + "USDT"
    name = f"{symbol}-metrics-{day:%Y-%m-%d}"
    url = f"{ROOT}/{symbol}/{name}.zip"
    report = {"pair": pair, "url": url}
    try:
        source = download(url, 128 * 1024)
        checksum = download(url + ".CHECKSUM", 2048)
    except HTTPError as error:
        return report | {"status": f"http_{error.code}"}
    except (URLError, TimeoutError, ValueError) as error:
        return report | {"status": type(error).__name__}
    digest = sha256(source).hexdigest()
    expected = checksum.decode("ascii").split()
    assert len(expected) == 2 and expected[0] == digest and expected[1].lstrip("*") == name + ".zip"
    with ZipFile(BytesIO(source)) as archive:
        assert archive.namelist() == [name + ".csv"]
        with archive.open(name + ".csv") as source_file:
            data = pd.read_csv(source_file, usecols=["create_time", "symbol", *FIELDS])
    dates = pd.DatetimeIndex(pd.to_datetime(data.pop("create_time"), utc=True))
    assert (dates.normalize() == day).all()
    assert dates.floor("5min").equals(dates)
    assert data.pop("symbol").eq(symbol).all()
    rejected = dates.duplicated(keep=False)
    data.index = dates
    records = []
    logical = data.loc[~rejected].sort_index()
    for hour in HOURS:
        clock = day + pd.Timedelta(hours=hour)
        recent = clock - AGE
        history = recent - PAST
        if recent not in logical.index or history not in logical.index:
            continue
        exact = [logical.at[recent, field] for field in FIELDS] + [logical.at[history, FIELDS[0]]]
        if not np.isfinite(exact).all() or any(value <= 0 for value in exact):
            continue
        oi_now, accounts, exposure, oi_old = map(float, exact)
        if oi_now <= oi_old:
            continue
        records.append({"clock": clock.isoformat(), "oi_now": oi_now, "oi_old": oi_old,
                        "accounts": accounts, "exposure": exposure})
    return report | {"status": "ok", "archive_sha256": digest, "n_measurements": len(dates),
                     "duplicate_timestamp_rows": int(rejected.sum()), "records": records}


def build_inputs(frozen, target):
    target.mkdir(exist_ok=True)
    index = {}
    with ThreadPoolExecutor(max_workers=10) as pool:
        for year, src in frozen["plans"].items():
            for day, pairs in schedule(read(checked(src))):
                file = target / f"{day:%Y-%m-%d}.json"
                if not file.exists():
                    records = list(pool.map(observations, [(day, pair) for pair in pairs]))
                    write(file, {"date": day.isoformat(), "rows": records})
                else:
                    records = read(file)["rows"]
                    assert pairs == [item["pair"] for item in records]
                index[day.date().isoformat()] = receipt(file)
                print(day.date(), Counter(row["status"] for row in records), flush=True)
    return index


def signed(value):
    return (value - 1) / (value + 1)


def panel(plan, index):
    status = Counter()
    rows = []
    stop = pd.Timestamp(plan["comparison_end"])
    for day, pairs in schedule(plan):
        sample = read(checked(index[day.date().isoformat()]))
        assert [record["pair"] for record in sample["rows"]] == pairs
        for item in sample["rows"]:
            status[item["status"]] += 1
            for raw in item.get("records", []):
                clock = pd.Timestamp(raw["clock"])
                assert clock.normalize() == day and clock.hour in HOURS
                gap = signed(raw["accounts"]) - signed(raw["exposure"])
                position = -signed(raw["exposure"])
                growth = np.log(raw["oi_now"] / raw["oi_old"])
                assert growth > 0 and -2 <= gap <= 2
                rows.append(dict(pair=item["pair"],clock=clock,gap=gap,short_position=position,growth=growth))
    tall = pd.DataFrame(rows).set_index(["clock", "pair"]).sort_index()
    assert tall.index.is_unique
    values = {name: tall[name].unstack() for name in ("gap", "short_position", "growth")}
    clocks = values["gap"].index
    fingerprints = read(checked(plan["data_receipts"]))
    prices = {}
    targets = {h: {} for h in HOLD}
    for pair in values["gap"].columns:
        path = symbol_file(pair, "5m")
        data = price_input(checked({"path": str(Path(plan["datadir"]) / path),
                                    "sha256": fingerprints[path]}), ["open", "close", "volume"])
        data = data.where(data.volume.gt(0), axis=0)
        prices[pair] = data.close.reindex(clocks - DELAY).set_axis(clocks)
        enter = data.open.reindex(clocks + DELAY).set_axis(clocks)
        for h, length in HOLD.items():
            exit_ = data.open.reindex(clocks + DELAY + length).set_axis(clocks)
            targets[h][pair] = exit_.div(enter).sub(1)
    values["close"] = pd.DataFrame(prices, index=clocks)
    same = values["close"].gt(0) & values["gap"].notna()
    adequate = same.sum(axis=1).ge(12)
    values = {name: data.where(same).loc[adequate] for name, data in values.items()}
    destinations = {}
    for h, length in HOLD.items():
        eligible = adequate & (clocks + DELAY + length <= stop)
        if h == "24h":
            eligible &= clocks.hour == 12
        destinations[h] = pd.DataFrame(targets[h], index=clocks).where(same).loc[eligible]
    return values, destinations, status


def payoff(scores, targets):
    outcomes = {name: [] for name in scores}
    matched = []
    for date, target in targets.iterrows():
        picks = {name: target.reindex(score.loc[date].nlargest(4).index).to_numpy()
                 for name, score in scores.items()}
        if not all(len(values) == 4 and np.isfinite(values).all() for values in picks.values()):
            continue
        matched.append(date.isoformat())
        for name, values in picks.items():
            outcomes[name].extend(values)
    by_cost = {}
    for bp in (15, 8):
        fee = bp / 10000
        by_cost[str(bp)] = {}
        for name, values in outcomes.items():
            net = (1 + np.asarray(values)) * (1 - fee) / (1 + fee) - 1
            tails = summarize_tail(net.tolist())
            if tails is not None:
                tails["mean"] = float(net.mean())
            by_cost[str(bp)][name] = tails
    return {"by_cost": by_cost, "matched": matched}


def screen(native, tails):
    active, *controls = NAMES
    by_window = native["full"]
    gate = {
        "native_ok": all(row["status"] == "ok" for group in native.values() for row in group.values()),
        "ic": by_window[active]["ic_mean"] > max(.02, *(by_window[name]["ic_mean"] for name in controls)),
        "ir": by_window[active]["ir"] > .15,
    }
    for year in PLANS:
        gate[f"{year}_clocks"] = len(tails[year]["matched"]) >= 50
        gate[f"{year}_ic"] = native[year][active]["ic_mean"] > 0
        for bp, stats in tails[year]["by_cost"].items():
            main = stats[active]
            gate[f"{year}_{bp}bp"] = main is not None and (
                main["mean"] > max(0, *(stats[name]["mean"] for name in controls))
                and main["up_5pct"] > max(stats[name]["up_5pct"] for name in controls)
                and main["down_5pct"] <= max(stats[name]["down_5pct"] for name in controls)
            )
    return gate


def main():
    zoo = HERE / "zoo"
    sourced = [HERE / "protocol.json", Path(__file__), AGENT / "src/factors/registry.py",
               AGENT / "src/factors/factor_analysis_core.py", AGENT / "src/tools/factor_analysis_tool.py",
               HERE.parent / "crypto_panic_rebound_20261126_v1/study.py",
               HERE.parent / "perp_discount_reversal_20261126_v1/study.py", *sorted(zoo.glob("core/*.py"))]
    frozen = {"strategy_sources": [receipt(path) for path in sourced],
              "plans": {year: receipt(p) for year, p in PLANS.items()}, "result_observed": False}
    anchor = HERE / "freeze.json"
    if anchor.exists():
        assert frozen == read(anchor)
    else:
        write(anchor, frozen)
    registry = Registry(zoo_root=zoo)
    assert set(registry.list()) == set(NAMES) and not registry.health()["failed"], registry.health()
    index = build_inputs(frozen, HERE / "days")
    write(HERE / "inputs.json", {"freeze": receipt(anchor), "sources": index})
    output = HERE / "diagnostics"
    output.mkdir(exist_ok=False)
    panels, all_prices, quality = {}, {}, {}
    for year, source in frozen["plans"].items():
        frame, all_prices[year], quality[year] = panel(read(checked(source)), index)
        panels[year] = {name: registry.compute(name, frame) for name in NAMES}
        assert all(value.notna().equals(frame["close"].notna()) for value in panels[year].values())
    reports, native_runs = {}, 0
    for h in HOLD:
        sections = {year: (panels[year], all_prices[year][h]) for year in PLANS}
        sections["full"] = (
            {name: pd.concat([frame[name] for frame, _ in sections.values()]).sort_index(axis=1)
             for name in NAMES},
            pd.concat([labels for _, labels in sections.values()]).sort_index(axis=1),
        )
        results, payoffs = {}, {}
        for year, (scores, prices) in sections.items():
            path = output / h / year
            path.mkdir(parents=True)
            labels = path / "labels.csv.gz"
            prices.to_csv(labels, compression="gzip")
            filtered = {name: x.loc[prices.index] for name, x in scores.items()}
            results[year] = {name: native_review(path / name, values, labels)
                             for name, values in filtered.items()}
            payoffs[year] = payoff(filtered, prices)
            native_runs += len(results[year])
        reports[h] = {"native": results, "tails": payoffs}
    gates = screen(reports["4h"]["native"], reports["4h"]["tails"])
    write(HERE / "result.json", {"inputs": receipt(HERE / "inputs.json"), "source_coverage": quality,
                                 "native_factor_analysis_runs": native_runs, "outcomes": reports,
                                 "gates": gates, "advance": all(gates.values()), "funded_accounts": 0})
    print("advance", all(gates.values()), flush=True)


if __name__ == "__main__":
    main()
