"""Feature preparation and independent target checks; native engines own trades."""

from pathlib import Path
import json
import hashlib
import sys
import zipfile
import io
import re
import math
import numpy as np
import pandas as pd
import exchange_calendars as xcals

H = Path(__file__).resolve().parent
R = H.parent
ROOT = H.parents[2]
sys.path.insert(0, str(ROOT / "agent"))


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def save(p, x):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(x, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


def main():
    p = json.loads((H / "protocol.json").read_text())
    for path, digest in p["input_sha256"].items():
        assert sha(path) == digest, path
    out = H / "inputs"
    out.mkdir(exist_ok=False)
    old = R / "native_factor_migration_20261106_v1"
    oldp = json.loads((old / "protocol.json").read_text())
    decisions = json.loads((R / "earnings_factor_rd_20261106_v1/formation/decisions.json").read_text())
    members = json.loads((R / "earnings_factor_rd_20261106_v1/protocol.json").read_text())["issuer_members"]
    cols = sorted(members)
    dates = pd.to_datetime(list(decisions))
    symbols = sorted(set().union(*map(set, members.values())))
    rawpath = R / "broad_price_units_20261105_v1/nominal_price_candidates.parquet"
    raw = pd.read_parquet(rawpath)
    mapping = raw.groupby("historical_symbol").package_label.first().to_dict()
    raw = pd.read_parquet(R / "broad_price_units_20261105_v1/release_subset.parquet")
    sessions = xcals.get_calendar("XNYS", start="2020-01-01", end="2027-01-01").sessions
    sessions = sessions[(sessions >= "2020-01-02") & (sessions <= p["end"])]

    def panel(field):
        wide = raw.pivot(index="date", columns="ticker", values=field).reindex(sessions)
        df = pd.DataFrame({s: wide[mapping.get(s, s)] for s in symbols})
        return df.where(np.isfinite(df) & df.gt(0))

    close = panel("close")
    adjusted = panel("adj_close")
    price_return = close.pct_change(fill_method=None)
    total_return = adjusted.pct_change(fill_method=None)
    actions = []
    for e in p["events"]:
        s = e["symbol"][:-3]
        if e["kind"] not in ("dividend", "split") and s in close and pd.Timestamp(e["date"]) in sessions:
            price_return.loc[e["date"], s] = np.nan
            total_return.loc[e["date"], s] = np.nan
            actions.append({k: e[k] for k in ("symbol", "date", "kind")})
    market = json.loads((H / "market_source.json").read_text())
    assert sha(market["path"]) == market["sha256"]
    z = zipfile.ZipFile(market["path"])
    text = z.read(z.namelist()[0]).decode()
    lines = [line for line in text.splitlines() if re.match(r"^\d{8},", line)]
    ff = pd.read_csv(io.StringIO("date,Mkt-RF,SMB,HML,RF\n" + "\n".join(lines)), index_col=0)
    ff.index = pd.to_datetime(ff.index.astype(str), format="%Y%m%d")
    assert ff.index.is_unique
    ff = ff.reindex(sessions) / 100
    assert ff[["Mkt-RF", "RF"]].notna().all().all()
    from src.factors.registry import Registry
    from src.factors.zoo.core.community_hqm import monthly_returns
    from src.factors.zoo.core.clenow_momentum90 import components as trend_components
    from src.factors.zoo.core.downside_beta12 import components as risk_components

    reg = Registry()
    tpanel = {"close": close, "price_return": price_return}
    trend = reg.compute("core_clenow_momentum90", tpanel)
    slope, _ = trend_components(tpanel)
    riskpanel = {
        "close": adjusted,
        "total_return": total_return,
        "market_excess": pd.DataFrame({s: ff["Mkt-RF"] for s in symbols}),
        "risk_free": pd.DataFrame({s: ff.RF for s in symbols}),
    }
    downside = reg.compute("core_downside_beta12", riskpanel)
    _, beta, vol = risk_components(riskpanel)
    monthly = monthly_returns(price_return)

    def issuer(df):
        return pd.DataFrame({c: df[ss].mean(axis=1).where(df[ss].notna().all(axis=1)) for c, ss in members.items()})

    features = {
        n: issuer(df.reindex(dates))
        for n, df in [("CLENOW90", trend), ("SLOPE90", slope), ("DBETA80", downside), ("BETA80", beta), ("VOL12", vol)]
    }
    for n, df in monthly.items():
        frame = df.reindex(dates.to_period("M"))
        frame.index = dates
        features[f"R{n}"] = issuer(frame)
    features["M12_PRICE"] = features["R12"]
    prices = {}
    input_hashes = {str(rawpath): sha(rawpath), market["path"]: market["sha256"]}
    for m in oldp["price_manifest"]:
        assert sha(m["path"]) == m["sha256"], m["path"]
        input_hashes[m["path"]] = m["sha256"]
        prices[m["symbol"][:-3]] = pd.read_csv(m["path"], index_col=0, parse_dates=True)[
            ["open", "high", "low", "close", "volume"]
        ]
    common = pd.DataFrame(False, index=dates, columns=cols)
    for day, d in decisions.items():
        for c in d["common"]:
            valid = all(pd.notna(df.loc[day, c]) for df in features.values())
            valid &= all(
                s in prices and pd.Timestamp(day) in prices[s].index and prices[s].loc[day, "close"] >= 5
                for s in members[c]
            )
            common.loc[day, c] = valid
    hpanel = {"close": features["R12"] * 0 + 1, "eligible": common.astype(float)}
    for n in (1, 3, 6, 12):
        hpanel[f"return_{n}m"] = features[f"R{n}"]
    features["HQM"] = reg.compute("core_community_hqm", hpanel)
    lowvol = common & False
    expected = {}
    for day, d in decisions.items():
        pool = sorted(c for c in cols if common.loc[day, c])
        removed = sorted(pool, key=lambda c: (-features["VOL12"].loc[day, c], c))[: math.ceil(len(pool) * 0.2)]
        reduced = sorted(set(pool) - set(removed))
        lowvol.loc[day, reduced] = True
        allocations = {}
        for name in p["names"]:
            if name in ("SPY", "MTUM"):
                weights = {name: 1.0}
            else:
                eligible = reduced if name in ("DBETA80", "BETA80") else pool
                selected = (
                    eligible
                    if name == "COMMON_EQ"
                    else sorted(eligible, key=lambda c: (-features[name].loc[day, c], c))[:20]
                )
                iw = 0.05 * min(len(pool), 20) / len(pool) if name == "COMMON_EQ" and pool else 0.05
                weights = {s: iw / len(members[c]) for c in selected for s in members[c]}
            allocations[name] = {"weights": weights}
        expected[day] = {
            "execution_session": d["execution_session"],
            "allocations": allocations,
            "common": pool,
            "risk_low80": reduced,
        }
    save(out / "decisions.json", expected)
    fdir = out / "factors"
    fdir.mkdir()
    oldlabels = old / "inputs_v2/factors/future_returns.csv"
    labels = pd.read_csv(oldlabels, index_col=0, parse_dates=True).reindex(index=dates, columns=cols)
    input_hashes[str(oldlabels)] = sha(oldlabels)
    masks = {
        n: lowvol if n in ("DBETA80", "BETA80") else common for n in p["names"] if n not in ("COMMON_EQ", "SPY", "MTUM")
    }
    for n, mask in masks.items():
        features[n].where(mask).to_csv(fdir / f"{n}.csv")
        labels.where(mask).to_csv(fdir / f"{n}_returns.csv")
    common.to_csv(fdir / "common.csv")
    lowvol.to_csv(fdir / "risk_low80.csv")
    peers = {}
    for n in ("EQ", "M12"):
        path = old / "inputs_v2/factors" / f"{n}.csv"
        peers[n] = pd.read_csv(path, index_col=0, parse_dates=True).reindex(index=dates, columns=cols)
        input_hashes[str(path)] = sha(path)
    for n in ("MAX_LOW", "FIP_CONT"):
        path = R / "paper_factor_rd_20261106_v1/inputs/factors" / f"{n}.csv"
        peers[n] = pd.read_csv(path, index_col=0, parse_dates=True).reindex(index=dates, columns=cols)
        input_hashes[str(path)] = sha(path)
    for n, fid in [("LOWVOL63", "core_low_volatility_63"), ("PATH63", "core_path_efficiency_63")]:
        peers[n] = issuer(reg.compute(fid, {"close": adjusted}).reindex(dates))
    matched = {"HQM": "M12_PRICE", "CLENOW90": "SLOPE90", "DBETA80": "BETA80"}
    correlations = {}
    for n in p["candidates"]:
        correlations[n] = {}
        for k, peer in {**peers, matched[n]: features[matched[n]]}.items():
            mask = masks[n] & features[n].notna() & peer.notna()
            a = features[n].where(mask).rank(axis=1, pct=True).to_numpy().ravel()
            b = peer.where(mask).rank(axis=1, pct=True).to_numpy().ravel()
            valid = np.isfinite(a) & np.isfinite(b)
            corr = float(np.corrcoef(a[valid], b[valid])[0, 1])
            correlations[n][k] = {
                "rank_correlation": corr,
                "cells": int(valid.sum()),
                "class": "duplicate"
                if abs(corr) > 0.99
                else "variant"
                if abs(corr) >= 0.9
                else "below_variant_threshold",
            }
    stock_symbols = sorted({s for d in expected.values() for c in d["common"] for s in members[c]})
    needed = set(stock_symbols) | {"SPY", "MTUM"}
    needed |= {e["child"][:-3] for e in p["events"] if e.get("child") and e["symbol"][:-3] in needed}
    sym_cik = {s: c for c, ss in members.items() for s in ss}
    manifest = []
    for s in sorted(needed):
        df = prices[s].copy()
        c = sym_cik.get(s) if s in stock_symbols else None
        feat = pd.DataFrame(index=dates)
        for n in masks:
            feat["score_" + n] = features[n][c] if c else np.nan
        feat["score_COMMON_EQ"] = 0.0
        feat["vol12"] = features["VOL12"][c] if c else np.nan
        feat["eligible"] = common[c].astype(float) if c else 0.0
        feat = feat.reindex(sessions).ffill().reindex(df.index)
        for k in feat:
            df[k] = feat[k]
        df["issuer_key"] = int(c) if c else 0
        df["eligible"] = df.eligible.fillna(0)
        df.index.name = "date"
        path = out / "prices" / f"{s}.US.csv"
        path.parent.mkdir(exist_ok=True)
        df.to_csv(path)
        manifest.append({"symbol": s + ".US", "path": str(path), "sha256": sha(path)})
    modules = ["community_hqm", "clenow_momentum90", "downside_beta12"]
    save(
        H / "prepared.json",
        {
            "protocol_sha256": sha(H / "protocol.json"),
            "input_hashes": input_hashes,
            "price_manifest": manifest,
            "stock_symbols": stock_symbols,
            "factor_files": {str(q): sha(q) for q in fdir.glob("*.csv")},
            "decisions_sha256": sha(out / "decisions.json"),
            "action_unknown_returns": actions,
            "correlations": correlations,
            "matched_controls": matched,
            "native_factor_source_hashes": {
                "core_" + n: sha(ROOT / "agent/src/factors/zoo/core" / f"{n}.py") for n in modules
            },
            "coverage": {
                str(day.date()): {
                    "common": int(common.loc[day].sum()),
                    "risk_low80": int(lowvol.loc[day].sum()),
                    "known_labels_common": int(labels.loc[day].where(common.loc[day]).notna().sum()),
                }
                for day in dates
            },
            "market_vintage_header": text.splitlines()[0],
            "new_factor_or_account_results_seen": False,
        },
    )
    print(
        json.dumps(
            {
                "prices": len(manifest),
                "coverage": [int(common.sum(axis=1).min()), int(common.sum(axis=1).max())],
                "correlations": correlations,
            }
        )
    )


if __name__ == "__main__":
    main()
