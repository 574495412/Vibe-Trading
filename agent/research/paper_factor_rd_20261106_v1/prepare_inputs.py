"""Prepare source-bound features and independent target checks; no account simulator."""

from pathlib import Path
import hashlib
import json
import sys
import math
import numpy as np
import pandas as pd
import exchange_calendars as xcals

HERE = Path(__file__).resolve().parent
R = HERE.parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "agent"))


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def save(p, x):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(x, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


def main():
    p = json.loads((HERE / "protocol.json").read_text())
    for path, digest in p["input_sha256"].items():
        assert sha(path) == digest, path
    out = HERE / "inputs"
    out.mkdir(exist_ok=False)
    old = R / "native_factor_migration_20261106_v1"
    oldp = json.loads((old / "protocol.json").read_text())
    decisions = json.loads((R / "earnings_factor_rd_20261106_v1/formation/decisions.json").read_text())
    members = json.loads((R / "earnings_factor_rd_20261106_v1/protocol.json").read_text())["issuer_members"]
    dates = pd.to_datetime(list(decisions))
    cols = sorted(members)
    mapping_path = R / "broad_price_units_20261105_v1/nominal_price_candidates.parquet"
    mapping = pd.read_parquet(mapping_path).groupby("historical_symbol").package_label.first().to_dict()
    raw = pd.read_parquet(R / "broad_price_units_20261105_v1/release_subset.parquet")
    sessions = xcals.get_calendar("XNYS", start="2020-01-01", end="2027-01-01").sessions
    sessions = sessions[(sessions >= "2020-01-02") & (sessions <= p["end"])]
    wide = raw.pivot(index="date", columns="ticker", values="adj_close").reindex(sessions)
    symbols = sorted(set().union(*map(set, members.values())))
    close = pd.DataFrame({s: wide[mapping.get(s, s)] for s in symbols})
    close = close.where(np.isfinite(close) & close.gt(0))
    returns = close.pct_change(fill_method=None)
    action_missing = []
    for e in p["events"]:
        s = e["symbol"][:-3]
        if e["kind"] not in ("dividend", "split") and s in returns and pd.Timestamp(e["date"]) in returns.index:
            returns.loc[e["date"], s] = np.nan
            action_missing.append({k: e[k] for k in ("symbol", "date", "kind")})
    from src.factors.registry import Registry

    registry = Registry()
    panel = {"close": close, "total_return": returns}
    fids = {
        "MAX_LOW": "core_equity_max_month",
        "FIP_CONT": "core_equity_fip_id",
        "FIP_PRET": "core_equity_fip_pret",
        "LOWVOL63": "core_low_volatility_63",
        "PATH63": "core_path_efficiency_63",
    }
    stock = {n: registry.compute(fid, panel).reindex(dates) for n, fid in fids.items()}
    stock["FIP_CONT"] = -stock["FIP_CONT"]
    issuer = {
        n: pd.DataFrame({c: df[ss].mean(axis=1).where(df[ss].notna().all(axis=1)) for c, ss in members.items()})
        for n, df in stock.items()
    }
    common = pd.DataFrame(False, index=dates, columns=cols)
    prices = {}
    input_hashes = {str(mapping_path): sha(mapping_path)}
    for m in oldp["price_manifest"]:
        assert sha(m["path"]) == m["sha256"], m["path"]
        input_hashes[m["path"]] = m["sha256"]
        prices[m["symbol"][:-3]] = pd.read_csv(m["path"], index_col=0, parse_dates=True)[
            ["open", "high", "low", "close", "volume"]
        ]
    for day, d in decisions.items():
        for cik in d["common"]:
            ss = members[cik]
            valid = all(pd.notna(issuer[n].loc[day, cik]) for n in ("MAX_LOW", "FIP_CONT", "FIP_PRET"))
            valid &= all(
                s in prices and pd.Timestamp(day) in prices[s].index and prices[s].loc[day, "close"] >= 5 for s in ss
            )
            common.loc[day, cik] = valid
    expected = {}
    winner = common.copy() & False
    for day, d in decisions.items():
        pool = sorted(c for c in cols if common.loc[day, c])
        top = sorted(pool, key=lambda c: (-issuer["FIP_PRET"].loc[day, c], c))[: math.ceil(len(pool) / 5)]
        winner.loc[day, top] = True
        allocations = {}
        for name in p["names"]:
            if name in ("SPY", "MTUM"):
                weights = {name: 1.0}
            else:
                candidate = top if name.startswith("FIP") else pool
                selected = (
                    candidate
                    if name == "COMMON_EQ"
                    else sorted(candidate, key=lambda c: (-issuer[name].loc[day, c], c))[:20]
                )
                iw = 0.05 * min(len(pool), 20) / len(pool) if name == "COMMON_EQ" and pool else 0.05
                weights = {s: iw / len(members[c]) for c in selected for s in members[c]}
            allocations[name] = {"weights": weights}
        expected[day] = {
            "execution_session": d["execution_session"],
            "allocations": allocations,
            "common": pool,
            "pret_winners": top,
        }
    save(out / "decisions.json", expected)
    fdir = out / "factors"
    fdir.mkdir()
    oldlabels = old / "inputs_v2/factors/future_returns.csv"
    labels = pd.read_csv(oldlabels, index_col=0, parse_dates=True).reindex(index=dates, columns=cols)
    input_hashes[str(oldlabels)] = sha(oldlabels)
    factor_masks = {"MAX_LOW": common, "FIP_CONT": winner, "FIP_PRET": common}
    for n, mask in factor_masks.items():
        issuer[n].where(mask).to_csv(fdir / f"{n}.csv")
        labels.where(mask).to_csv(fdir / f"{n}_returns.csv")
    common.to_csv(fdir / "common.csv")
    # Correlations are feature-only; no future labels participate in deduplication.
    peers = {n: issuer[n] for n in ("LOWVOL63", "PATH63")}
    for n in ("EQ", "M12"):
        path = old / "inputs_v2/factors" / f"{n}.csv"
        peers[n] = pd.read_csv(path, index_col=0, parse_dates=True).reindex(index=dates, columns=cols)
        input_hashes[str(path)] = sha(path)
    correlations = {}
    for n in ("MAX_LOW", "FIP_CONT"):
        correlations[n] = {}
        for k, peer in peers.items():
            mask = factor_masks[n] & issuer[n].notna() & peer.notna()
            a = issuer[n].where(mask).rank(axis=1, pct=True).to_numpy().ravel()
            b = peer.where(mask).rank(axis=1, pct=True).to_numpy().ravel()
            valid = np.isfinite(a) & np.isfinite(b)
            corr = float(np.corrcoef(a[valid], b[valid])[0, 1])
            correlations[n][k] = {
                "rank_correlation": corr,
                "cells": int(valid.sum()),
                "class": "duplicate"
                if abs(corr) > 0.99
                else "variant"
                if abs(corr) >= 0.90
                else "below_variant_threshold",
            }
    # Freeze price/feature bridge files before any native factor labels are evaluated.
    eligible_symbols = sorted({s for d in expected.values() for c in d["common"] for s in members[c]})
    needed = set(eligible_symbols) | {"SPY", "MTUM"}
    needed |= {e["child"][:-3] for e in p["events"] if e.get("child") and e["symbol"][:-3] in needed}
    sym_cik = {s: c for c, ss in members.items() for s in ss}
    manifest = []
    for s in sorted(needed):
        df = prices[s].copy()
        c = sym_cik.get(s) if s in eligible_symbols else None
        # Map issuer-averaged features identically to each class; native engine
        # owns all ranking and target formation, including deterministic ties.
        features = pd.DataFrame(index=dates)
        for n in ("MAX_LOW", "FIP_CONT", "FIP_PRET"):
            features["score_" + n] = issuer[n][c] if c else np.nan
        features["score_COMMON_EQ"] = 0.0
        features["paper_pret"] = issuer["FIP_PRET"][c] if c else np.nan
        features["eligible"] = common[c].astype(float) if c else 0.0
        features = features.reindex(sessions).ffill().reindex(df.index)
        for key in features:
            df[key] = features[key]
        df["issuer_key"] = int(c) if c else 0
        df["eligible"] = df["eligible"].fillna(0)
        df.index.name = "date"
        path = out / "prices" / f"{s}.US.csv"
        path.parent.mkdir(exist_ok=True)
        df.to_csv(path)
        manifest.append({"symbol": s + ".US", "path": str(path), "sha256": sha(path)})
    save(
        HERE / "prepared.json",
        {
            "protocol_sha256": sha(HERE / "protocol.json"),
            "input_hashes": input_hashes,
            "price_manifest": manifest,
            "stock_symbols": eligible_symbols,
            "factor_files": {str(q): sha(q) for q in fdir.glob("*.csv")},
            "decisions_sha256": sha(out / "decisions.json"),
            "action_unknown_returns": action_missing,
            "correlations": correlations,
            "coverage": {
                str(day.date()): {
                    "common": int(common.loc[day].sum()),
                    "fip_winners": int(winner.loc[day].sum()),
                    "label_known_common": int(labels.loc[day].where(common.loc[day]).notna().sum()),
                }
                for day in dates
            },
            "native_factor_source_hashes": {
                fid: sha(ROOT / "agent/src/factors/zoo/core" / (fid.removeprefix("core_") + ".py"))
                for fid in fids.values()
            },
            "new_factor_or_account_results_seen": False,
        },
    )
    print(
        json.dumps(
            {
                "prices": len(manifest),
                "monthends": len(dates),
                "common_range": [int(common.sum(axis=1).min()), int(common.sum(axis=1).max())],
                "correlations": correlations,
            }
        )
    )


if __name__ == "__main__":
    main()
