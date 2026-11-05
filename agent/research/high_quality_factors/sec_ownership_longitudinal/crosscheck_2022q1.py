"""Compare prior Q1 receipt to same-source rows, not independent SEC data."""
import hashlib
import json
from pathlib import Path

import pandas as pd
from audit import normalize_symbols

ROOT = Path(__file__).resolve().parents[1]
prior = ROOT / "SEC_FORM345_IDENTITY_SNAPSHOT_RECEIPT.json"
annual = ROOT / "data/sec_ownership_snapshot_a9c886a/2022.parquet"
archive = ROOT / "data/sec_form345_identity/2022q1_form345_mirror.zip"
expected = {
    prior: "cc8a5df0644f17dadd7c514624d9aa1f2c55b13f629e9a32271a503c15d93d50",
    annual: "d1d0ffb0a1f4441367d5326e7bf516b74f80866618247d11685c48a8da77e88a",
    archive: "bc733530b3360ec59b624041043a4b50619feba4cd8a13aea441d171d6d2c2c5",
}
for path, digest in expected.items():
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f"input mismatch: {path.name}")
f = pd.read_parquet(annual, columns=["filingDate", "issuerTicker", "issuerCik", "accession", "rawArchiveKey"])
f["filingDate"] = pd.to_datetime(f.filingDate)
f = f[(f.filingDate >= "2022-01-01") & (f.filingDate < "2022-03-31")].copy()
f["symbol"] = normalize_symbols(f.issuerTicker)
f["cik"] = f.issuerCik.astype("string").str.strip().str.zfill(10)
f = f.drop_duplicates(["accession", "symbol", "cik"])
key = "disclosures/raw/sec345/datasets/2022q1/" + expected[archive] + ".zip"
if set(f.rawArchiveKey) != {key}:
    raise ValueError("filing records do not all point to the prior Q1 bytes")
observed = {symbol: sorted(set(ciks)) for symbol, ciks in f.groupby("symbol").cik}
labels = json.loads(prior.read_text())["labels"]
differences = [{"ticker": item["ticker"], "prior": item["ciks"],
                "annual": observed.get(item["ticker"], [])} for item in labels
               if item["ciks"] != observed.get(item["ticker"], [])]
print(json.dumps({"labels": len(labels), "q1_distinct_accession_symbol_cik_rows": len(f),
                  "differing_labels": differences, "status": "PASS" if not differences else "FAIL",
                  "independent_source_verification": False}, indent=2))
