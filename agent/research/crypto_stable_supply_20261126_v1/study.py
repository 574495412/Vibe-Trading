"""Test the ranking gap between native-asset prices and chain stablecoin supply."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
import sys
from urllib.parse import quote

import numpy as np
import pandas as pd
import requests


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from crypto_panic_rebound_20261126_v1.study import (
    AGENT, DELAY, FT, PLANS as RECENT, Registry, checked, loaded_bars, native_review, read, receipt, write,
)


EARLY = (FT / "user_data/crypto_quant/nfi80_extended_windows_20261126_v1"
         / "annual_2024/registrations/original-plan.json")
PLANS = {"2024": EARLY, **RECENT}
API = "https://stablecoins.llama.fi/stablecoincharts/"
DAY = pd.Timedelta(days=1)
HOLD = 7 * DAY
GAP = "core_crypto_supply_price_gap"
BASELINES = ("core_crypto_supply_momentum", "core_crypto_supply_price_control")
FACTORS = (GAP, *BASELINES)


def fetch(root, chain):
    url = API + quote(chain, safe="")
    response = requests.get(url, timeout=(5, 20))
    response.raise_for_status()
    target = root / f"{chain}.json"
    target.write_bytes(response.content)
    rows = read(target)
    assert isinstance(rows, list)
    return {"url": url, "requested_at_utc": datetime.now(UTC).isoformat(), "raw": receipt(target),
            "records": len(rows)}


def amount(rows):
    times = pd.to_datetime([int(row["date"]) for row in rows], unit="s", utc=True)
    assert times.is_unique and times.is_monotonic_increasing and times.equals(times.normalize())
    nominal = pd.Series([float(row.get("totalCirculating", {}).get("peggedUSD", np.nan)) for row in rows],
                        index=times)
    return nominal.where(nominal.ge(1e7))


def admitted_window(plan, archived_supply):
    permitted = sorted(set(plan["pairs"]) & set(archived_supply))
    assert len(permitted) >= 8
    start, end = pd.Timestamp(plan["start"]), pd.Timestamp(plan["comparison_end"])
    clocks = pd.date_range(start, end, freq="W-MON")
    clocks = clocks[clocks + DELAY + HOLD <= end]
    recent, older = clocks - 2 * DAY, clocks - 9 * DAY
    schedule = read(checked(plan["historical_schedule"]))["days"]
    members = pd.DataFrame(
        [dict.fromkeys(schedule[clock.date().isoformat()]["pairs"], True) for clock in clocks],
        index=clocks,
    ).reindex(columns=permitted).eq(True)
    for clock in clocks:
        row = schedule[clock.date().isoformat()]
        assert len(set(row["pairs"])) == 80 and pd.Timestamp(row["latest_input_close"]) < clock
    shape, growth, past, price = {}, {}, {}, {}
    files = read(checked(plan["data_receipts"]))
    for pair in permitted:
        close = loaded_bars(plan, files, pair, "1d", "close")
        assert close.index.equals(close.index.floor("D"))
        close = close.set_axis(close.index + DAY)
        supply = archived_supply[pair]
        growth[pair] = np.log(supply.reindex(recent).set_axis(clocks) / supply.reindex(older).set_axis(clocks))
        past[pair] = np.log(close.reindex(recent).set_axis(clocks) / close.reindex(older).set_axis(clocks))
        shape[pair] = close.reindex(recent).set_axis(clocks)
        execution = loaded_bars(plan, files, pair, "5m", "open")
        entry = execution.reindex(clocks + DELAY).set_axis(clocks)
        exit_ = execution.reindex(clocks + DELAY + HOLD).set_axis(clocks)
        price[pair] = exit_.div(entry).sub(1)
    growth, past = pd.DataFrame(growth), pd.DataFrame(past)
    usable = members & growth.notna() & past.notna()
    any_support = usable.sum(axis=1).ge(8)
    panel = {key: frame.where(usable).loc[any_support] for key, frame in {
        "close": pd.DataFrame(shape), "growth": growth, "past_return": past,
    }.items()}
    returns = pd.DataFrame(price).where(usable).loc[any_support]
    return panel, returns, {
        "candidate_calendar_weeks": len(clocks), "qualified_weeks": int(any_support.sum()),
        "available_names": permitted, "comparison_end_utc": end.isoformat(),
        "market_data_vintage": plan["data_receipts"],
    }


def paired_tails(scores, labels):
    for_name = {name: [] for name in FACTORS}
    common_dates = []
    for clock, returns in labels.iterrows():
        ranking = {name: frame.loc[clock].nlargest(2, keep="first").index for name, frame in scores.items()}
        sample = {name: returns.loc[top].to_numpy() for name, top in ranking.items()}
        if not all(len(rows) == 2 and np.isfinite(rows).all() for rows in sample.values()):
            continue
        for name, realized in sample.items():
            for_name[name].extend(realized)
        common_dates.append(clock.isoformat())
    summaries = {}
    for bps in (15, 8):
        fee = bps / 1e4
        summaries[str(bps)] = {}
        for n, raw in for_name.items():
            values = (1 + np.asarray(raw)) * (1 - fee) / (1 + fee) - 1
            summaries[str(bps)][n] = {
                "observations": len(values), "mean": float(values.mean()), "up_5pct": float((values >= .05).mean()),
                "down_5pct": float((values <= -.05).mean()),
            } if len(values) else None
    return {"matched_dates": common_dates, "by_cost": summaries}


def evaluate(native, tails):
    main = native[GAP]["full"]
    checks = {
        "matched_weeks_each_year": all(len(tails[y]["matched_dates"]) >= 30 for y in PLANS),
        "native_ok": all(status["status"] == "ok" for x in native.values() for status in x.values()),
        "full_ic": main["ic_mean"] > max(.03, *(native[n]["full"]["ic_mean"] for n in BASELINES)),
        "full_ir": main["ir"] > .5, "full_positive_share": main["ic_positive_ratio"] > .55,
        "positive_ic_each_year": all(native[GAP][y]["ic_mean"] > 0 for y in PLANS),
    }
    for cost, values in tails["full"]["by_cost"].items():
        row = values[GAP]
        checks[f"{cost}bp_tail"] = row is not None and row["mean"] > 0 and all(
            row["mean"] > values[name]["mean"] and row["up_5pct"] > values[name]["up_5pct"]
            and row["down_5pct"] <= values[name]["down_5pct"] for name in BASELINES
        )
    return checks


def main():
    protocol = HERE / "protocol.json"
    mapping = read(protocol)["mapping"]
    root = HERE / "diagnostics"
    raw = root / "provider_vintage"
    raw.mkdir(parents=True, exist_ok=False)
    with ThreadPoolExecutor(max_workers=6) as workers:
        captured = dict(zip(mapping, workers.map(lambda name: fetch(raw, name), mapping), strict=True))
    supply = {f"{symbol}/USDT:USDT": amount(read(checked(captured[chain]["raw"])))
              for chain, symbol in mapping.items()}
    files = [protocol, Path(__file__), *PLANS.values(),
             HERE.parent / "crypto_panic_rebound_20261126_v1/study.py",
             HERE.parent / "perp_discount_reversal_20261126_v1/study.py",
             AGENT / "src/factors/registry.py", AGENT / "src/factors/factor_analysis_core.py",
             AGENT / "src/tools/factor_analysis_tool.py", *sorted((HERE / "zoo/core").glob("*.py"))]
    write(HERE / "freeze.json", {"source_files": [receipt(p) for p in files], "raw_vintage": captured,
                                 "economics_observed_at_freeze": False})
    owner = Registry(zoo_root=HERE / "zoo")
    assert set(owner.list()) == set(FACTORS) and not owner.health()["failed"], owner.health()
    scores, labels, cover = {}, {}, {}
    for year, path in PLANS.items():
        plan = read(path)
        features, labels[year], cover[year] = admitted_window(plan, supply)
        scores[year] = {name: owner.compute(name, features) for name in FACTORS}
        assert all(r.notna().equals(features["close"].notna()) for r in scores[year].values())
        print(year, cover[year]["qualified_weeks"], "admitted weekly clocks", flush=True)
    scores["full"] = {name: pd.concat([scores[year][name] for year in PLANS]).sort_index(axis=1) for name in FACTORS}
    labels["full"] = pd.concat(list(labels.values())).sort_index(axis=1)
    native = {name: {} for name in FACTORS}
    tails = {}
    for name, targets in labels.items():
        if not len(targets):
            raise ValueError(f"No clock with sufficient shared data for {name}")
        csv = root / f"{name}_labels.csv.gz"
        targets.to_csv(csv, compression="gzip")
        tails[name] = paired_tails(scores[name], targets)
        for factor, values in scores[name].items():
            native[factor][name] = native_review(root / factor / name, values, csv)
    checks = evaluate(native, tails)
    write(HERE / "result.json", {"native": native, "tails": tails, "coverage": cover, "gates": checks,
                                "predictive_pass": all(checks.values()), "wallet_admitted": False,
                                "native_factor_analysis_runs": 12, "orders_enabled": False})
    print("predictive gates passed", all(checks.values()), flush=True)


if __name__ == "__main__":
    main()
