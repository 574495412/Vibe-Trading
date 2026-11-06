"""Prepare observed features and independent target/label diagnostics, no simulator."""
import math
import sys

import numpy as np
import pandas as pd
import exchange_calendars as xcals

from common import HERE, ROOT, RESEARCH as R, read, save, sha

sys.path.insert(0, str(ROOT / "agent"))


def main():
    p = read(HERE / "protocol.json")
    for path, digest in p["input_sha256"].items():
        assert sha(path) == digest
    eps_receipt = read(HERE / "eps_receipt.json")
    for path, digest in eps_receipt["files"].items():
        assert sha(path) == digest
    old = read(R / "native_factor_migration_20261106_v1/protocol.json")
    prior = read(R / "earnings_factor_rd_20261106_v1/formation/decisions.json")
    eligibility_path = R / "quarterly_earnings_inputs_20261105_v1/features.json"
    eligibility = read(eligibility_path)
    members = p["issuer_members"]
    dates = pd.to_datetime(list(prior))
    sue = pd.read_csv(HERE / "inputs/admitted_sue.csv", index_col=0, parse_dates=True).reindex(dates)
    raw = pd.read_parquet(R / "broad_price_units_20261105_v1/nominal_price_candidates.parquet")
    pub = pd.read_parquet(R / "broad_price_units_20261105_v1/release_subset.parquet")
    mapping = raw.groupby("historical_symbol").package_label.first().to_dict()
    sessions = xcals.get_calendar("XNYS", start="2020-01-01", end="2027-01-01").sessions
    sessions = sessions[(sessions >= "2020-01-02") & (sessions <= p["end"])]
    published = pub.pivot(index="date", columns="ticker", values="adj_close").reindex(sessions)
    close = pd.DataFrame({s: published[mapping[s]] for ss in members.values() for s in ss})
    m12_stock = close.shift(21) / close.shift(252) - 1
    m12 = pd.DataFrame({c: m12_stock[ss].mean(axis=1).where(m12_stock[ss].notna().all(axis=1)) for c, ss in members.items()}).reindex(dates)
    # Input normalization previously admitted nominal OHLC; no volume/capacity assertion.
    prices = {}
    for m in old["price_manifest"]:
        assert sha(m["path"]) == m["sha256"]
        prices[m["symbol"][:-3]] = pd.read_csv(m["path"], index_col=0, parse_dates=True)[["open", "high", "low", "close", "volume"]]
    for symbol, g in raw.groupby("historical_symbol"):
        if symbol in prices:
            continue
        assert not g.error.notna().any(), symbol
        g = g[(g.date >= p["warmup_start"]) & (g.date <= p["end"])]
        frame = g.set_index(pd.to_datetime(g.date))[["nominal_candidate_" + k for k in ["open", "high", "low", "close"]]].astype(float)
        frame.columns = ["open", "high", "low", "close"]
        frame["volume"] = 0.0
        prices[symbol] = frame
    etf = read(R / "factor_etf_combinations_20261105_v1/data.json")
    for s in ["SPY", "MTUM", "QUAL", "QQQ"]:
        frame = pd.DataFrame.from_dict(etf["prices"][s], orient="index").astype(float)
        frame.index = pd.to_datetime(frame.index)
        prices[s] = frame.sort_index().loc[p["warmup_start"]:p["end"]]
    # QQQ events were already included in native predecessor's all-ETF actions.
    for row in etf["dividends"]["QQQ"].values():
        if p["start"] <= row["ex_date"] <= p["end"]:
            found = [e for e in p["events"] if e["symbol"] == "QQQ.US" and e["kind"] == "dividend" and e["date"] == row["ex_date"]]
            assert len(found) == 1 and abs(float(row["amount"]) - found[0]["amount"]) < 1e-9
    common = pd.DataFrame(False, index=dates, columns=sorted(members))
    reason_counts = {}
    for day in dates:
        counts = {}
        label = str(day.date())
        for c, ss in members.items():
            life = eligibility[label].get(c, {}).get("source_state", {}).get("lifecycle_exclusion")
            reason = "lifecycle" if life else None
            if reason is None and pd.isna(sue.loc[day, c]):
                reason = "sue_unknown"
            if reason is None and pd.isna(m12.loc[day, c]):
                reason = "m12_unknown"
            if reason is None and not all(s in prices and day in prices[s].index and np.isfinite(prices[s].loc[day, "close"]) and prices[s].loc[day, "close"] > 5 for s in ss):
                reason = "price_unknown_or_le5"
            counts[reason or "eligible"] = counts.get(reason or "eligible", 0) + 1
            common.loc[day, c] = reason is None
        reason_counts[label] = counts
    decisions = {}
    for day in dates:
        pool = sorted(common.columns[common.loc[day]])
        n = math.ceil(len(pool) * .05)
        allocations = {}
        for name in p["names"]:
            if name in {"SPY", "MTUM", "QQQ"}:
                weights = {name: 1.0}
            elif name == "INCUMBENT":
                weights = {"QUAL": .5, "MTUM": .5}
            else:
                values = sue if name == "SUE" else m12
                chosen = pool if name == "COMMON_EQ" else sorted(pool, key=lambda c: (-values.loc[day, c], c))[:n]
                weights = {s: 1 / len(chosen) / len(members[c]) for c in chosen for s in members[c]} if chosen else {}
            allocations[name] = {"weights": weights}
        decisions[str(day.date())] = {"execution_session": prior[str(day.date())]["execution_session"], "common": pool, "selected_count": n, "allocations": allocations}
    save(HERE / "inputs/decisions.json", decisions)
    # Strict forward diagnostic labels; do not reuse old EQ's narrower common mask.
    future = pd.DataFrame(index=dates, columns=common.columns, dtype=float)
    missing = []
    for i, day in enumerate(dates):
        end = dates[i + 1] if i + 1 < len(dates) else pd.Timestamp(p["end"])
        for c in common.columns[common.loc[day]]:
            ss = members[c]
            bad_action = any(e["symbol"][:-3] in ss and str(day.date()) < e["date"] <= str(end.date()) and e["kind"] not in {"dividend", "split"} for e in p["events"])
            ret = close.loc[end, ss] / close.loc[day, ss] - 1
            if bad_action or not np.isfinite(ret).all():
                missing.append({"day": str(day.date()), "issuer": c, "reason": "material_action" if bad_action else "missing_endpoint"})
            else:
                future.loc[day, c] = float(ret.mean())
    fdir = HERE / "inputs/factors"
    fdir.mkdir()
    sue.where(common).to_csv(fdir / "SUE.csv")
    m12.where(common).to_csv(fdir / "M12_COMMON.csv")
    future.to_csv(fdir / "returns.csv")
    common.to_csv(fdir / "common.csv")
    # Dedup using contemporaneous exposures, never future-return labels.
    correlations = {}
    for name, path in [("EQ", R / "native_factor_migration_20261106_v1/inputs_v2/factors/EQ.csv"), ("M12", fdir / "M12_COMMON.csv")]:
        peer = pd.read_csv(path, index_col=0, parse_dates=True).reindex(index=dates, columns=sue.columns)
        a, b = sue.where(common).rank(axis=1, pct=True), peer.rank(axis=1, pct=True)
        valid = a.notna() & b.notna()
        x, y = a.to_numpy()[valid.to_numpy()], b.to_numpy()[valid.to_numpy()]
        corr = float(np.corrcoef(x, y)[0, 1])
        correlations[name] = {"rank_correlation": corr, "cells": len(x), "duplicate": abs(corr) > .99}
    stock_symbols = sorted({s for d in decisions.values() for c in d["common"] for s in members[c]})
    needed = set(stock_symbols) | {"SPY", "MTUM", "QUAL", "QQQ"}
    needed |= {e["child"][:-3] for e in p["events"] if e.get("child") and e["symbol"][:-3] in needed}
    sym_cik = {s: c for c, ss in members.items() for s in ss}
    manifest = []
    daily = sessions[sessions >= p["warmup_start"]]
    for s in sorted(needed):
        assert s in prices, ("missing_child_or_price", s)
        frame = prices[s].copy()
        c = sym_cik.get(s) if s in stock_symbols else None
        features = pd.DataFrame(index=dates)
        features["score_SUE"] = sue[c] if c else np.nan
        features["score_M12_COMMON"] = m12[c] if c else np.nan
        features["eligible"] = common[c].astype(float) if c else 0.
        features = features.reindex(daily).ffill().reindex(frame.index)
        for key in features:
            frame[key] = features[key]
        frame["issuer_key"] = int(c) if c else 0
        frame["eligible"] = frame.eligible.fillna(0)
        frame.index.name = "date"
        path = HERE / "inputs/prices" / (s + ".US.csv")
        path.parent.mkdir(exist_ok=True)
        frame.to_csv(path)
        manifest.append({"symbol": s + ".US", "path": str(path), "sha256": sha(path)})
    save(HERE / "prepared.json", {"price_manifest": manifest, "stock_symbols": stock_symbols,
        "protocol_sha256": sha(HERE / "protocol.json"), "eps_receipt_sha256": sha(HERE / "eps_receipt.json"), "eligibility_source": {str(eligibility_path): sha(eligibility_path)},
        "decision_sha256": sha(HERE / "inputs/decisions.json"), "factor_hashes": {str(x): sha(x) for x in fdir.glob("*.csv")},
        "common_counts": {day: len(d["common"]) for day, d in decisions.items()}, "selection_counts": {day: d["selected_count"] for day, d in decisions.items()},
        "eligibility_reasons": reason_counts, "label_missing": missing, "label_valid_cells": int(future.notna().sum().sum()), "correlations": correlations,
        "price_momentum_control": "252-to21-session publisheradjustedclose return; same available pool/count asSUE; diagnostic comparator, not exactQC recipe",
        "future_label_contract": "Gross adjustedclose next-month returns, materialactions missing; not executable account NAV"})
    print({"pool_range": [min(common.sum(axis=1)), max(common.sum(axis=1))], "holdings_range": [min(d["selected_count"] for d in decisions.values()), max(d["selected_count"] for d in decisions.values())], "prices": len(manifest), "dedup": correlations})


if __name__ == "__main__":
    main()
