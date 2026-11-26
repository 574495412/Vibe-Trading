"""Project officially checksummed Binance archives into matched hourly quote flow."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent
FT = HERE.parents[3] / "freqtrade"
BASE = FT / "user_data/crypto_quant/nfi80_extended_windows_20261126_v1"
HOUR = pd.Timedelta(hours=1)
FIT = 720
sys.path.insert(0, str(FT))
from research.crypto.nfi40_boost_profit_tail_20261125_v1.run import checked, read, receipt, save
from research.crypto.nfi80_extended_windows_20261126_v1.annual_inputs import load_csv


def hourly_flow(case, start, stop):
    monthly = [row for row in case["archives"] if row["family"] == "klines" and row["interval"] == "5m"]
    blocks = []
    for source in monthly:
        raw = load_csv(source)
        if str(raw.iloc[0, 0]) == "open_time":
            raw = raw.iloc[1:]
        stamps = pd.to_numeric(raw[0], errors="raise").astype("int64")
        dates = pd.to_datetime(stamps, unit="us" if stamps.iloc[0] > 10 ** 14 else "ms", utc=True)
        values = raw[[7, 10]].apply(pd.to_numeric, errors="raise").astype("float64")
        values.columns = ["quote", "taker"]
        values.index = pd.DatetimeIndex(dates)
        blocks.append(values.loc[(values.index >= start) & (values.index < stop)])
    bars = pd.concat(blocks)
    assert len(bars) and bars.index.is_unique and bars.index.is_monotonic_increasing
    assert bars.index.equals(bars.index.floor("5min"))
    assert np.isfinite(bars).all(axis=None) and bars.ge(0).all(axis=None)
    assert (bars.taker <= bars.quote + 1e-8 + 1e-10 * bars.quote).all()
    groups = bars.resample("h")
    totals = groups[["quote", "taker"]].sum()
    ratio = 2 * totals.taker.div(totals.quote.where(totals.quote > 0)) - 1
    return ratio.where(groups.size().eq(12)).set_axis(totals.index + HOUR), len(monthly)


def main():
    output = HERE / "hourly_taker_inputs"
    output.mkdir(exist_ok=False)
    manifest = {}
    for year in ("2024", "2025"):
        folder = BASE / f"annual_{year}"
        parent = receipt(folder / "registrations/original-plan.json")
        plan = read(checked(parent))
        sources = receipt(folder / "intake_progress.json")
        indices = read(checked(sources))["pair_receipts"]
        pairs = sorted(set(plan["pairs"]) - {"BTC/USDT:USDT"})
        start = pd.Timestamp(plan["start"]) - (FIT + 2) * HOUR
        stop = pd.Timestamp(plan["comparison_end"])
        grid = pd.date_range(start, stop, freq="h")
        tapes = {}
        monthly_files = 0
        for ix, pair in enumerate(pairs, start=1):
            case = read(checked(indices[pair]))
            assert case["pair"] == pair
            tape, archives = hourly_flow(case, start, stop)
            tapes[pair] = tape.reindex(grid)
            monthly_files += archives
            if ix % 25 == 0 or ix == len(pairs):
                print(year, "quote tapes", ix, "of", len(pairs), flush=True)
        target = output / f"{year}.parquet"
        pd.DataFrame(tapes).to_parquet(target, index=True)
        manifest[year] = {"year_plan": parent, "published_archive_index": sources,
                          "hourly": receipt(target), "source_5m_archives_verified": monthly_files}
    save(output / "manifest.json", {"years": manifest, "projector": receipt(Path(__file__)),
                                    "annual_reader": receipt(FT / "research/crypto/"
                                        "nfi80_extended_windows_20261126_v1/annual_inputs.py"),
                                    "outputs_are_diagnostics_inputs": True, "orders_enabled": False})


if __name__ == "__main__":
    main()
