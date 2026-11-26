"""Build a causal four-hour tape from the native Freqtrade source archive reader."""

from pathlib import Path

import numpy as np
import pandas as pd

from research.crypto.nfi40_boost_profit_tail_20261125_v1.run import checked, read, receipt, save
from research.crypto.nfi80_extended_windows_20261126_v1.annual_inputs import load_csv

HERE = Path(__file__).resolve().parent
HOUR4 = pd.Timedelta(hours=4)
WARMUP = 44 * HOUR4




def market_bars(source, start, stop):
    blocks = []
    for archive in source["archives"]:
        if archive["family"] != "klines" or archive.get("interval") != "5m" or "archive" not in archive:
            continue
        data = load_csv(archive)
        if str(data.iloc[0, 0]) == "open_time":
            data = data.iloc[1:]
        fields = data[[0, 2, 4, 5, 7]].apply(pd.to_numeric, errors="raise")
        stamps = fields.pop(0).astype("int64")
        dates = pd.to_datetime(stamps, unit="us" if stamps.iloc[0] > 10 ** 14 else "ms", utc=True)
        fields.columns = ("high", "close", "base", "quote")
        fields.index = pd.DatetimeIndex(dates)
        blocks.append(fields.loc[(fields.index >= start) & (fields.index < stop)])
    price = pd.concat(blocks)
    assert not price.empty and price.index.is_unique and price.index.is_monotonic_increasing
    assert price.index.equals(price.index.floor("5min"))
    assert np.isfinite(price).all(axis=None) and price[["base", "quote"]].ge(0).all(axis=None)
    assert (price.high >= price.close).all() and (price.close > 0).all()
    active = price.base.gt(0).eq(price.quote.gt(0))
    assert active.all()
    grouped = price.resample("4h")
    bars = grouped.agg({"high": "max", "close": "last", "base": "sum", "quote": "sum"})
    bars = bars.where(grouped.size().eq(48) & bars.base.gt(0), axis=0)
    return bars.set_axis(bars.index + HOUR4), len(blocks)


def main():
    frozen = read(HERE / "freeze.json")
    for row in frozen["source_files"]:
        checked(row)
    projected = {}
    out = HERE / "projected"
    out.mkdir(exist_ok=False)
    for year, (plan_receipt, archive_index) in frozen["annual_inputs"].items():
        plan = read(checked(plan_receipt))
        indexes = read(checked(archive_index))["pair_receipts"]
        start = pd.Timestamp(plan["start"]) - WARMUP
        stop = pd.Timestamp(plan["comparison_end"])
        pairs = sorted(set(plan["pairs"]) - {"BTC/USDT:USDT"})
        tapes, counts = {}, {}
        for ix, pair in enumerate(pairs, start=1):
            source = read(checked(indexes[pair]))
            assert source["pair"] == pair
            tapes[pair], counts[pair] = market_bars(source, start, stop)
            if ix % 50 == 0 or ix == len(pairs):
                print(year, "verified volume tapes", ix, "of", len(pairs), flush=True)
        combined = pd.concat(tapes, names=["pair", "close_time"])
        path = out / f"{year}.parquet"
        combined.to_parquet(path)
        projected[year] = {"path": receipt(path), "archives_by_pair": counts}
    save(out / "manifest.json", {"frozen_manifest": receipt(HERE / "freeze.json"), "years": projected})


if __name__ == "__main__":
    main()
