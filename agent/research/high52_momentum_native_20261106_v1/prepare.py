"""Native registry features and frozen targets; never computes account returns."""

import sys
import numpy as np
import pandas as pd
import exchange_calendars as xcals
from freeze import HERE, ROOT, R, read, save, sha

sys.path.insert(0, str(ROOT / "agent"))
from src.factors.registry import Registry


def select(scores, n, budget):
    pool = sorted(s for s, x in scores["HIGH"].items() if np.isfinite(x) and np.isfinite(scores["MOM"].get(s, np.nan)))
    if len(pool) < n:
        return {k: {} for k in ["HIGH", "MOM", "COMBO"]}
    ranks = {k: pd.Series({s: scores[k][s] for s in pool}).rank(pct=True).to_dict() for k in ["HIGH", "MOM"]}
    vals = {
        **{k: {s: scores[k][s] for s in pool} for k in ["HIGH", "MOM"]},
        "COMBO": {s: (ranks["HIGH"][s] + ranks["MOM"][s]) / 2 for s in pool},
    }
    return {k: {s: budget / n for s in sorted(pool, key=lambda s: (-v[s], s))[:n]} for k, v in vals.items()}


def main():
    assert not (HERE / "prepared.json").exists()
    p = read(HERE / "protocol.json")
    for f, d in p["source_hashes"].items():
        assert sha(f) == d, f
    up = read(R / "conservative_native_20261106_v1/prepared.json")
    hp = read(R / "source_strategy_rd_20261106_v1/prepared.json")
    ue = read(R / "conservative_native_20261106_v1/execution_contract_v2.json")
    uc = read(R / "conservative_native_20261106_v1/protocol.json")
    nominal = pd.read_parquet(R / "broad_price_units_20261105_v1/nominal_price_candidates.parquet")
    pub = pd.read_parquet(R / "broad_price_units_20261105_v1/release_subset.parquet")
    mapping = nominal.groupby("historical_symbol").package_label.first().to_dict()
    source_manifest = up["price_manifest"] + hp["prices"]
    for r in source_manifest:
        assert sha(r["path"]) == r["sha256"]
    allprices = {r["symbol"]: pd.read_csv(r["path"], index_col=0, parse_dates=True) for r in up["price_manifest"]}
    for s, g in nominal.groupby("historical_symbol"):
        if s + ".US" in allprices:
            continue
        assert not g.error.notna().any()
        f = g.set_index(pd.to_datetime(g.date))[
            [f"nominal_candidate_{x}" for x in ["open", "high", "low", "close"]]
        ].astype(float)
        f.columns = ["open", "high", "low", "close"]
        f["volume"] = 0.0
        allprices[s + ".US"] = f
    for r in hp["prices"]:
        if r["symbol"].endswith(".HK"):
            allprices[r["symbol"]] = pd.read_csv(r["path"], index_col=0, parse_dates=True)
    members = {ss[0] + ".US": c for c, ss in p["issuer_members"].items() if len(ss) == 1}
    life = read(R / "quarterly_earnings_inputs_20261105_v1/features.json")
    registry = Registry()
    prepared = {
        "protocol_sha256": sha(HERE / "protocol.json"),
        "prices": [],
        "markets": {},
        "events": {"US": ue["events"], "HK": hp["events"]["HK"]},
        "hk_lots": hp["hk_lots"],
        "calendars": {
            "HK": hp["calendars"]["HK"],
            "US": {"monthly_execution": uc["rebalance_dates"], "settlement_dates": uc["settlement_dates"]},
        },
        "sources": {r["path"]: r["sha256"] for r in source_manifest},
        "source_hashes": p["source_hashes"],
        "registry_health": registry.health(),
    }
    decisions = {}
    correlations = {}
    for market, c in p["markets"].items():
        schedule = xcals.get_calendar(
            "XNYS" if market == "US" else "XHKG", start="2020-01-01", end="2027-01-01"
        ).sessions
        index = schedule[(schedule >= ("2020-01-01" if market == "US" else c["warmup_start"])) & (schedule <= c["end"])]
        stocks = sorted(members) if market == "US" else sorted(hp["hk_members"])
        close = pd.DataFrame(index=index, columns=stocks, dtype=float)
        if market == "US":
            groups = {s: g.set_index(pd.to_datetime(g.date)).adj_close for s, g in pub.groupby("ticker")}
            for s in stocks:
                close[s] = groups[mapping[s[:-3]]].reindex(index)
        else:
            for s in stocks:
                close[s] = allprices[s].total_return.reindex(index)
        close = close.where(np.isfinite(close) & close.gt(0))
        valid = close.notna().rolling(253, min_periods=253).sum().eq(253)
        factors = {
            "HIGH": registry.compute(p["factor_ids"]["HIGH"], {"close": close}).where(valid),
            "MOM": registry.compute(
                p["factor_ids"]["MOM"], {"close": close, "cash_dividend": close * 0, "split_ratio": close * 0 + 1}
            ).where(valid),
        }
        first_decision = schedule[schedule < pd.Timestamp(c["start"])][-1]
        months = pd.DatetimeIndex(
            [
                d
                for d in index
                if schedule[schedule.get_loc(d) + 1].month != d.month and first_decision <= d < pd.Timestamp(c["end"])
            ]
        )
        eligible = pd.DataFrame(True, index=months, columns=stocks)
        for d in months:
            for s in stocks:
                eligible.loc[d, s] = (
                    all(np.isfinite(f.loc[d, s]) for f in factors.values())
                    and d in allprices[s].index
                    and np.isfinite(allprices[s].loc[d, "close"])
                    and allprices[s].loc[d, "close"] > 0
                )
                if market == "US" and life[str(d.date())].get(members[s], {}).get("source_state", {}).get(
                    "lifecycle_exclusion"
                ):
                    eligible.loc[d, s] = False
        ff = {k: f.reindex(months).where(eligible) for k, f in factors.items()}
        ff["COMBO"] = (ff["HIGH"].rank(axis=1, pct=True) + ff["MOM"].rank(axis=1, pct=True)) / 2
        for d in months:
            targets = select(
                {k: f.loc[d].where(eligible.loc[d]).to_dict() for k, f in factors.items()}, c["n"], c["budget"]
            )
            if market == "US":
                targets.update(
                    {
                        "SPY": {"SPY.US": 1.0},
                        "QQQ": {"QQQ.US": 1.0},
                        "MTUM": {"MTUM.US": 1.0},
                        "INCUMBENT": {"QUAL.US": 0.5, "MTUM.US": 0.5},
                    }
                )
            else:
                i = index.get_loc(d)
                score = {
                    s: (close[s].iloc[i - 21] / close[s].iloc[i - 252] - 1)
                    / close[s].pct_change(fill_method=None).iloc[i - 62 : i + 1].std()
                    for s in stocks
                }
                chosen = sorted(stocks, key=lambda s: (-score[s], s))[:3]
                targets.update({"INCUMBENT": {s: 0.8 / 3 for s in chosen}, "2800": {"2800.HK": 1.0}})
            decisions.setdefault(market, {})[str(d.date())] = {
                "execution_session": str(schedule[schedule.get_loc(d) + 1].date()),
                "allocations": {k: {"weights": {s[:-3]: v for s, v in t.items()}} for k, t in targets.items()},
            }
        fdir = HERE / "inputs" / market / "factors"
        fdir.mkdir(parents=True, exist_ok=True)
        future = pd.DataFrame(index=months, columns=stocks, dtype=float)
        omitted = 0
        for i, d in enumerate(months):
            end = months[i + 1] if i + 1 < len(months) else pd.Timestamp(c["end"])
            for s in stocks:
                material = any(
                    e["symbol"] == s
                    and str(d.date()) < e["date"] <= str(end.date())
                    and e["kind"] not in ["dividend", "split"]
                    for e in prepared["events"][market]
                )
                if eligible.loc[d, s] and not material:
                    future.loc[d, s] = close.loc[end, s] / close.loc[d, s] - 1
                else:
                    omitted += 1
        for k, f in ff.items():
            f.to_csv(fdir / (k + ".csv"))
        future.to_csv(fdir / "returns.csv")
        close.to_csv(HERE / "inputs" / market / "total_return.csv")
        eligible.to_csv(HERE / "inputs" / market / "eligible.csv")
        a, b = [ff[k].rank(axis=1, pct=True).to_numpy().ravel() for k in ["HIGH", "MOM"]]
        ok = np.isfinite(a) & np.isfinite(b)
        correlations[market] = {
            "component_rank_correlation": float(np.corrcoef(a[ok], b[ok])[0, 1]),
            "exact_existing_factors_reused": True,
            "no_new_factor_registration_claim": True,
            "labels_omitted": omitted,
        }
        needed = set(stocks)
        needed |= {"SPY.US", "QQQ.US", "MTUM.US", "QUAL.US"} if market == "US" else {"2800.HK"}
        needed |= {e["child"] for e in prepared["events"][market] if e.get("child") and e["symbol"] in needed}
        daily = index[index >= c["warmup_start"]]
        for s in sorted(needed):
            f = allprices[s][["open", "high", "low", "close", "volume"]].reindex(daily).copy()
            for k, fr in ff.items():
                f["score_" + k] = fr[s].reindex(daily).ffill() if s in stocks else np.nan
            f["eligible"] = eligible[s].astype(float).reindex(daily).ffill().fillna(0) if s in stocks else 0.0
            f["total_return"] = close[s].reindex(daily) if s in stocks else 1.0
            f["control_weight"] = 0.0
            path = HERE / "inputs" / market / "prices" / (s + ".csv")
            path.parent.mkdir(parents=True, exist_ok=True)
            f.to_csv(path, index_label="date")
            prepared["prices"].append({"symbol": s, "path": str(path), "sha256": sha(path)})
        prepared["markets"][market] = {
            "stock_symbols": stocks,
            "all_symbols": sorted(needed),
            "monthly_dates": [str(d.date()) for d in months],
            "eligible_counts": [int(eligible.loc[d].sum()) for d in months],
        }
    save(HERE / "inputs/decisions.json", decisions["US"])
    save(HERE / "inputs/decisions_HK.json", decisions["HK"])
    save(HERE / "correlations.json", correlations)
    prepared["decision_hashes"] = {
        str(HERE / "inputs" / f): sha(HERE / "inputs" / f) for f in ["decisions.json", "decisions_HK.json"]
    }
    prepared["input_hashes"] = {str(f): sha(f) for f in (HERE / "inputs").rglob("*.csv")}
    save(HERE / "prepared.json", prepared)
    print(
        {
            m: {"symbols": len(x["stock_symbols"]), "eligible": (min(x["eligible_counts"]), max(x["eligible_counts"]))}
            for m, x in prepared["markets"].items()
        }
    )
    print(correlations)


if __name__ == "__main__":
    main()
