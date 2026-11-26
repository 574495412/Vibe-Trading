"""Describe the tracked market state preceding the archived copy-trader openings."""

from collections import Counter
from pathlib import Path
import sys

import pandas as pd


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from crypto_weekly_high_anchor_20261126_v1.study import GATE, IndependentShardRead, positive_series
from perp_discount_reversal_20261126_v1.study import checked, read, receipt, write


OLD = HERE.parent / "apex_volume_crypto_native_20261126_v1/okx_lead_sample.json"
STEP = pd.Timedelta(minutes=5)
DAY = pd.Timedelta(days=1)
LAGS = {"1h": pd.Timedelta(hours=1), "24h": DAY}


def opening_buckets(source):
    rows, counts = {}, {}
    for profile in read(checked(source))["selected"]:
        symbol_times = Counter()
        for row in profile["observations"]:
            parts = row["instId"].split("-")
            if len(parts) != 3 or parts[1:] != ["USDT", "SWAP"]:
                raise ValueError("Unexpected instrument class in the archived SWAP sample")
            assert row["posSide"] == "short"
            pair = f"{parts[0]}/USDT:USDT"
            clock = pd.Timestamp(int(row["openTime"]), unit="ms", tz="UTC").floor(STEP)
            symbol_times[pair, clock] += 1
        rank = str(profile["rank"])
        rows[rank] = symbol_times
        counts[rank] = {"source_rows": len(profile["observations"]), "code": profile["code"]}
    return rows, counts


def feature_tables(manifest, clocks):
    scope = read(checked(manifest))
    schedule = read(checked(scope["schedule"]))["days"]
    day = [schedule[t.date().isoformat()] for t in clocks]
    assert all(len(set(row["pairs"])) == 80 and pd.Timestamp(row["latest_input_close"]) < t
               for t, row in zip(clocks, day, strict=True))
    active = pd.DataFrame([dict.fromkeys(row["pairs"], True) for row in day], index=clocks).sort_index(axis=1).eq(True)
    reader = IndependentShardRead(manifest)
    values = {key: {} for key in LAGS}
    for pair in active:
        prices = positive_series(reader(pair, "5m-futures"), "close", positive_volume=True)
        here = prices.reindex(clocks - STEP).set_axis(clocks)
        for name, lag in LAGS.items():
            there = prices.reindex(clocks - STEP - lag).set_axis(clocks)
            values[name][pair] = here.div(there).sub(1)
    tables = {name: pd.DataFrame(data, index=clocks).where(active) for name, data in values.items()}
    common = tables["1h"].notna() & tables["24h"].notna()
    enough = common.sum(axis=1).ge(40)
    tables = {name: table.where(common).where(enough, axis=0) for name, table in tables.items()}
    ranks = {name: rows.rank(axis=1, pct=True, method="average") for name, rows in tables.items()}
    return active, tables, ranks, dict(reader.calls)


def summarize(records):
    usable = [row for row in records if "rank_pct" in row]
    complete = [row for row in usable if "matched_prior_days" in row]
    summary = {"opening_buckets": len(records), "in_active_universe": sum(row["in_native_universe"] for row in records),
               "usable": len(usable), "fully_matched_buckets": len(complete),
               "usable_distinct_utc_dates": len({row["clock"][:10] for row in usable}),
               "observable_pairs": dict(Counter(row["pair"] for row in usable))}
    for lag in LAGS:
        returns = pd.Series([row["prior_return"][lag] for row in usable], dtype=float)
        ranks = pd.Series([row["rank_pct"][lag] for row in usable], dtype=float)
        summary[lag] = {
            "median_prior_return": float(returns.median()) if len(returns) else None,
            "median_relative_percentile": float(ranks.median()) if len(ranks) else None,
            "positive_prior_return_count": int(returns.gt(0).sum()),
            "top_and_bottom_quartile_count": [int(ranks.ge(.75).sum()), int(ranks.le(.25).sum())],
            "average_matched_percentile_gap": (
                sum(row["rank_pct"][lag] - row["matched_prior_days"][lag] for row in complete) / len(complete)
                if complete else None
            ),
        }
    return summary


def main():
    source = receipt(OLD)
    rule = receipt(HERE / "timing_protocol.json")
    market = read(checked(receipt(GATE)))["manifest"]
    by_profile, counts = opening_buckets(source)
    clocks = pd.DatetimeIndex(sorted({t - i * DAY for events in by_profile.values() for _, t in events
                                     for i in range(8)})).as_unit("ns")
    active, tables, ranks, reads = feature_tables(market, clocks)
    results = {}
    for rank, events in by_profile.items():
        records = []
        for (pair, clock), exposures in sorted(events.items(), key=lambda row: (row[0][1], row[0][0])):
            in_universe = bool(pair in active and active.at[clock, pair])
            row = {"pair": pair, "clock": clock.isoformat(), "source_records": exposures, "in_native_universe": in_universe}
            if in_universe and pd.notna(ranks["24h"].at[clock, pair]):
                row["rank_pct"] = {name: float(table.at[clock, pair]) for name, table in ranks.items()}
                row["prior_return"] = {name: float(table.at[clock, pair]) for name, table in tables.items()}
                prior_clocks = [clock - i * DAY for i in range(1, 8)]
                if ranks["24h"].loc[prior_clocks, pair].notna().all():
                    row["matched_prior_days"] = {name: float(table.loc[prior_clocks, pair].mean())
                                                  for name, table in ranks.items()}
            records.append(row)
        assert sum(row["source_records"] for row in records) == counts[rank]["source_rows"]
        results[rank] = {"source_count": counts[rank], "summary": summarize(records), "records": records}
        print(rank, results[rank]["summary"], flush=True)
    write(HERE / "timing_audit.json", {"archived_source": source, "manifest": market, "protocol": rule,
                                       "source": receipt(Path(__file__)), "tape_reads": reads, "profiles": results,
                                       "funded_accounts": 0, "orders_enabled": False})


if __name__ == "__main__":
    main()
