"""Stream a pinned public-domain WIKI price mirror; inventory only, never backtest.

The mirror's bytes and claims are not authenticated by Nasdaq. Coverage, ticker
identity, point-in-time availability, trading status and execution remain unknown.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.csv as csv


EXPECTED = "adfd226694c6f3ec2c56b585d973764180a39a3ec516601721e90096dc1de94f"
MEMBER = "WIKI_PRICES.csv"
FIELDS = ("ticker", "date", "open", "close", "ex-dividend", "split_ratio")


def digest(path: Path) -> str:
    h = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def inventory(path: Path) -> dict:
    if path.is_symlink() or not path.is_file() or digest(path) != EXPECTED:
        raise ValueError("missing, symlinked or unexpected archive bytes")
    annual = {}
    symbols = set()
    first = last = None
    total = 0
    with ZipFile(path) as archive:
        entries = archive.infolist()
        if len(entries) != 1 or entries[0].filename != MEMBER or entries[0].file_size != 1797003576:
            raise ValueError("unexpected archive contents")
        with archive.open(entries[0]) as member:
            reader = csv.open_csv(
                member,
                read_options=csv.ReadOptions(block_size=16 * 1024 * 1024),
                convert_options=csv.ConvertOptions(
                    include_columns=list(FIELDS),
                    column_types={"ticker": pa.string(), "date": pa.date32(),
                                  "open": pa.float64(), "close": pa.float64(),
                                  "ex-dividend": pa.float64(), "split_ratio": pa.float64()}),
            )
            for batch in reader:
                frame = batch.to_pandas()
                if frame["ticker"].isna().any() or frame["date"].isna().any():
                    raise ValueError("missing ticker or date")
                dates = pd.to_datetime(frame["date"])
                total += len(frame)
                symbols.update(frame["ticker"].unique())
                lo, hi = dates.min().date().isoformat(), dates.max().date().isoformat()
                first = min(first, lo) if first else lo
                last = max(last, hi) if last else hi
                for year in range(2004, 2019):
                    select = dates.dt.year == year
                    if not select.any():
                        continue
                    sub = frame.loc[select]
                    item = annual.setdefault(str(year), {"rows": 0, "positive_finite_open": 0,
                                                           "positive_finite_close": 0, "tickers": set(),
                                                           "dividend_positive_rows": 0, "split_nonunit_rows": 0})
                    item["rows"] += len(sub)
                    item["tickers"].update(sub["ticker"].unique())
                    for col in ("open", "close"):
                        values = sub[col].to_numpy()
                        item[f"positive_finite_{col}"] += int((np.isfinite(values) & (values > 0)).sum())
                    d = sub["ex-dividend"].to_numpy()
                    s = sub["split_ratio"].to_numpy()
                    item["dividend_positive_rows"] += int((np.isfinite(d) & (d > 0)).sum())
                    item["split_nonunit_rows"] += int((np.isfinite(s) & (s > 0) & (s != 1)).sum())
            # Reading every member byte to EOF causes ZipExtFile to check CRC.
            if member.read(1) != b"":
                raise ValueError("CSV reader did not consume entire member")
    for item in annual.values():
        item["ticker_labels"] = len(item.pop("tickers"))
    if digest(path) != EXPECTED:
        raise ValueError("archive changed during inventory")
    return {"status": "NOT_ADMITTED", "archive_sha256": EXPECTED, "archive_bytes": path.stat().st_size,
            "member": MEMBER, "member_bytes": entries[0].file_size, "member_crc32": f"{entries[0].CRC:08x}",
            "member_crc_verified_on_full_read": True, "rows": total, "ticker_labels": len(symbols),
            "first_date": first, "last_date": last, "annual_2004_2018": annual,
            "limitations": ["Mirror is not publisher-authenticated or a historic revision stream.",
                            "Ticker labels are not permanent security IDs or proven historical membership.",
                            "Positive price fields do not prove tradability or actual fills.",
                            "Dividend and split row counts do not prove complete events or payment availability.",
                            "No candidate return, factor signal or account performance was computed."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    print(json.dumps(inventory(args.archive), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
