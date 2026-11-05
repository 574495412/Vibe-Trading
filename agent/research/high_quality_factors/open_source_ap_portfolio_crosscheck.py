"""Independent Decimal/Arrow cross-check of frozen published monthly receipt."""
import hashlib
import json
from decimal import Decimal
from pathlib import Path

import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "open_source_ap"
PIN = {
    "PredictorPortsFull.parquet": "76599d94beab94cc8973d8a126e8efbed98ee79f677738c55b2389f17387ba96",
    "PredictorLSretWide.parquet": "fc01df25d4383153cb3ae9e0dd730cc34b6d15a5207abeff09f34beda45bca58",
}
for name, digest in PIN.items():
    if hashlib.sha256((DATA / name).read_bytes()).hexdigest() != digest:
        raise ValueError(f"unexpected input hash: {name}")

long = pq.read_table(DATA / "PredictorPortsFull.parquet", columns=["signalname", "port", "date", "ret"],
                     filters=[("signalname", "==", "Mom12m")]).to_pylist()
wide = pq.read_table(DATA / "PredictorLSretWide.parquet", columns=["date", "Mom12m"]).to_pylist()
receipt = json.loads((ROOT / "OPEN_SOURCE_AP_PORTFOLIO_RECEIPT.json").read_text())
lookup = {(r["port"], str(r["date"])[:7]): (str(r["date"]), r["ret"]) for r in long}
wide_lookup = {str(r["date"])[:7]: (str(r["date"]), r["Mom12m"]) for r in wide}
if len(lookup) != len(long) or len(wide_lookup) != len(wide):
    raise ValueError("duplicate upstream keys")
max_diff = Decimal(0)
for row in receipt["months"]:
    month = row["month"]
    for name in ("01", "10", "LS", "wide"):
        pair = wide_lookup.get(month) if name == "wide" else lookup.get((name, month))
        date, val = (None, None) if pair is None else pair
        if row["dates"][name] != date or row["returns_percent"][name] != val:
            raise ValueError(f"receipt disagrees with input: {month} {name}")
    values = row["returns_percent"]
    if all(values[name] is not None for name in ("01", "10", "LS")):
        diff = abs(Decimal.from_float(values["LS"]) - Decimal.from_float(values["10"]) + Decimal.from_float(values["01"]))
        max_diff = max(max_diff, diff)
    if values["LS"] is not None and values["wide"] is not None:
        max_diff = max(max_diff, abs(Decimal.from_float(values["LS"]) - Decimal.from_float(values["wide"])))
for label, lo, hi in (("2005-2017", 2005, 2017), ("2018-2021", 2018, 2021), ("2022-2025", 2022, 2025)):
    rows = [r for r in receipt["months"] if lo <= int(r["month"][:4]) <= hi]
    for name in ("01", "10", "LS", "wide"):
        vals = [Decimal.from_float(r["returns_percent"][name]) for r in rows if r["returns_percent"][name] is not None]
        reported = receipt["periods"][label][name]["annualized_arithmetic_percent"]
        expected = (sum(vals) * 12 / len(vals)) if vals else None
        if expected is not None and abs(expected - Decimal.from_float(reported)) > Decimal("1e-10"):
            raise ValueError(f"summary mismatch: {label} {name}")
print(json.dumps({"verified_months": len(receipt["months"]), "max_publisher_difference_pp": str(max_diff),
                  "period_means_recomputed": 12, "status": "PASS"}))
