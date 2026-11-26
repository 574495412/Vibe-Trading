"""Configure isolation before importing project tools."""

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
V2 = HERE.parent / "crypto_equity_allocation_20261110_v2"
SOURCE = HERE.parent / "source_strategy_rd_20261106_v1"
HK_SOURCE = HERE.parent / "hk_expansion_rd_20261107_v2"


def read(path):
    return json.loads(Path(path).read_text())


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()
