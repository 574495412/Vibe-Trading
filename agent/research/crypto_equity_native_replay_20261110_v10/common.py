"""Standard-library bootstrap for isolated native research."""

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
V2 = HERE.parent / "crypto_equity_allocation_20261110_v2"
V3 = HERE.parent / "crypto_equity_settlement_20261110_v3"
ETF = HERE.parent / "factor_etf_combinations_20261105_v1"
HK = HERE.parent / "hk_expansion_rd_20261107_v2"


def read(path):
    return json.loads(Path(path).read_text())


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()
