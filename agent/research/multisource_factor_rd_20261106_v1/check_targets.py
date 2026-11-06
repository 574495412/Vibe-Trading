"""Check the native selection code against frozen independently sorted targets."""

import importlib.util
import json
from pathlib import Path
import pandas as pd

HERE = Path(__file__).resolve().parent


def main():
    spec = importlib.util.spec_from_file_location("paper_native_signal_check", HERE / "signal_template.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    prepared = json.loads((HERE / "prepared.json").read_text())
    decisions = json.loads((HERE / "inputs/decisions.json").read_text())
    data = {
        m["symbol"]: pd.read_csv(m["path"], index_col=0, parse_dates=True)
        for m in prepared["price_manifest"]
        if m["symbol"] != "MTUM.US"
    }
    checked = 0
    for name in ("HQM", "CLENOW90", "DBETA80", "M12_PRICE", "SLOPE90", "BETA80", "COMMON_EQ"):
        mod.MODE = name
        for df in data.values():
            df["paper_score"] = df["score_" + name]
            df["risk_volatility"] = df["vol12"]
        result = mod.SignalEngine().generate(data)
        for day, d in decisions.items():
            weights = d["allocations"][name]["weights"]
            for s, series in result.items():
                actual = float(series.get(pd.Timestamp(day), 0))
                expected = weights.get(s[:-3], 0)
                assert abs(actual - expected) < 1e-10, (name, day, s, actual, expected)
                checked += 1
    (HERE / "target_preflight.json").write_text(
        json.dumps({"target_cells_checked": checked, "all_match": True}, indent=2) + "\n"
    )
    print("Native SignalEngine matched", checked, "frozen target cells")


if __name__ == "__main__":
    main()
