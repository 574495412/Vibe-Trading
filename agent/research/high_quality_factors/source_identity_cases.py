"""Inspect fixed source labels around disclosed security events; no economics.

This does not turn same-name labels into permanent identities, infer fills, or
repair the data. The accompanying report links primary-source disclosures.
"""

import argparse
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path

import pandas as pd
import pyarrow.dataset as ds


ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data/sp500_20261031"
HASHES = {
    "prices.parquet": "65d2a2df81f23db4ccf40e52023b0fd853f486ff4aa4ef477acd207df0217d26",
    "membership_intervals.parquet": "1e22ffca5e15d52872912413c55e64ead85bbb835e2148f5bbaaf84f33ea7cd0",
    "no_trade_days.csv": "e6ce9efaeea91b3e3e8198a6a3b20bf56d217e82fe83c83b133fab27492de2f1",
}
CASES = {
    "META": ("2022-06-08", "2022-06-09"),
    "FB": ("2022-06-08", "2022-06-09"),
    "TWTR": ("2022-10-27", "2022-10-28", "2022-10-31", "2022-11-01"),
    "LEHMQ-201203": ("2008-09-16", "2008-09-17", "2008-09-18"),
}


def verify(path):
    for name, expected in HASHES.items():
        digest = sha256()
        with (path / name).open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        if digest.hexdigest() != expected:
            raise ValueError(f"source hash mismatch: {name}")


def inspect(path):
    verify(path)
    labels = list(CASES)
    dates = sorted({datetime.fromisoformat(day) for days in CASES.values() for day in days})
    dataset = ds.dataset(path / "prices.parquet", format="parquet")
    prices = dataset.to_table(columns=["ticker", "date", "open", "close", "source"],
                              filter=ds.field("ticker").isin(labels) & ds.field("date").isin(dates)).to_pandas()
    intervals = pd.read_parquet(path / "membership_intervals.parquet")
    flags = pd.read_csv(path / "no_trade_days.csv", parse_dates=["date"])
    if prices.duplicated(["ticker", "date"]).any() or flags.duplicated(["ticker", "date"]).any():
        raise ValueError("duplicate source rows")
    output = []
    for label, days in CASES.items():
        for text in days:
            day = pd.Timestamp(text)
            membership = intervals[(intervals.ticker == label) & (intervals.start <= day)
                                   & (intervals.end.isna() | (day < intervals.end))]
            price = prices[(prices.ticker == label) & (prices.date == day)]
            flag = flags[(flags.ticker == label) & (flags.date == day)]
            if len(membership) > 1 or len(price) > 1 or len(flag) > 1:
                raise ValueError("ambiguous source rows")
            def positive(column):
                if price.empty or pd.isna(price.iloc[0][column]):
                    return None
                value = float(price.iloc[0][column])
                return bool(pd.notna(value) and value > 0 and value < float("inf"))
            output.append({"label": label, "date": text,
                           "source_membership_active": bool(len(membership)),
                           "price_row_present": bool(len(price)),
                           "open_positive": positive("open"), "close_positive": positive("close"),
                           "source": str(price.iloc[0].source) if len(price) and pd.notna(price.iloc[0].source) else None,
                           "publisher_no_trade_flag": bool(len(flag))})
    verify(path)
    return {"source_hashes": HASHES, "cases": output,
            "limits": ["effective membership is not point-in-time knowledge",
                       "a label is not proof of security identity",
                       "positive price and absent vendor flag do not prove executable trade",
                       "no account or factor outcome was calculated"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DATA)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    receipt = inspect(args.data_dir)
    args.output.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(receipt, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
