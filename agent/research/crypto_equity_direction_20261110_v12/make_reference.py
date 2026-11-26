"""Generate independent-library fixtures, without importing the new factor."""

import hashlib
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE / "runtime/reference_pkg"))
import talib  # noqa: E402


def clean(values):
    return [float(v) if np.isfinite(v) else None for v in values]


assert talib.__version__ == "0.8.2"
talib.set_unstable_period("PLUS_DI", 0)
talib.set_unstable_period("MINUS_DI", 0)
prior = json.loads((ROOT / "agent/tests/data/adx14_talib_reference.json").read_text())
cases = [{k: c[k] for k in ["name", "high", "low", "close"]} for c in prior["cases"]]
for name, close in [("up", np.linspace(10, 100, 100)), ("down", np.linspace(100, 10, 100))]:
    cases.append({"name": name, "high": list(close + 1), "low": list(close - 1), "close": list(close)})
for case in cases:
    high, low, close = [np.array(case[k], dtype=float) for k in ["high", "low", "close"]]
    plus = talib.PLUS_DI(high, low, close, timeperiod=14)
    minus = talib.MINUS_DI(high, low, close, timeperiod=14)
    case.update(plus_di14=clean(plus), minus_di14=clean(minus), directional_balance14=clean(plus - minus))
first = cases[0]
gap = np.full(len(first["close"]), np.nan)
for start, end in [(0, 40), (41, len(gap))]:
    high, low, close = [np.array(first[k][start:end], dtype=float) for k in ["high", "low", "close"]]
    gap[start:end] = talib.PLUS_DI(high, low, close, timeperiod=14) - talib.MINUS_DI(high, low, close, timeperiod=14)
binaries = list((HERE / "runtime/reference_pkg").rglob("*.so")) + list((HERE / "runtime/reference_pkg").rglob("*.dylib"))
result = {"wrapper_version": talib.__version__, "library_version": talib.__ta_version__.decode(),
    "unstable_periods": {k: talib.get_unstable_period(k) for k in ["PLUS_DI", "MINUS_DI"]},
    "library_binaries": {str(f): hashlib.sha256(f.read_bytes()).hexdigest() for f in binaries},
    "cases": cases, "gap_reference": {"missing_index": 40, "directional_balance14": clean(gap)},
    "new_factor_implementation_imported": False}
(ROOT / "agent/tests/data/directional14_talib_reference.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
print("Generated6 independent-library fixtures plus an explicitly restarted gap")
