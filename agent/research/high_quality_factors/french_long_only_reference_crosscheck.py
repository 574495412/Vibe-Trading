"""Independently recompute a published reference using pandas, not its parser."""
import hashlib
import io
import json
import math
import zipfile
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
PATH = ROOT / "data/french_long_only_reference/10_Portfolios_Prior_12_2_CSV.zip"
EXPECTED = "688467caa28578a8dca70698537c4f03c406b246350b6f3e9c396e15e1e7964f"


def close(actual, expected, label):
    if not math.isclose(float(actual), float(expected), rel_tol=1e-12, abs_tol=1e-12):
        raise ValueError(f"independent calculation mismatch: {label}")


def main():
    if hashlib.sha256(PATH.read_bytes()).hexdigest() != EXPECTED:
        raise ValueError("unexpected source bytes")
    with zipfile.ZipFile(PATH) as archive:
        lines = archive.read("10_Portfolios_Prior_12_2.csv").decode("latin-1").splitlines()
    start = next(i for i, line in enumerate(lines) if line.strip() == "Average Equal Weighted Returns -- Monthly")
    end = next(i for i, line in enumerate(lines) if line.strip() == "Average Value Weighted Returns -- Annual")
    panel = pd.read_csv(io.StringIO("\n".join(lines[start + 1:end])), index_col=0)
    panel.columns = panel.columns.str.strip()
    panel.index = pd.to_numeric(panel.index, errors="raise")
    panel = panel.loc[(panel.index >= 200501) & (panel.index <= 202512)].astype(float)
    if len(panel) != 252 or not panel.index.is_unique or panel.isna().any().any() or panel.isin([-99.99, -999]).any().any():
        raise ValueError("unexpected monthly coverage or missing data")
    panel["winner"] = panel["Hi PRIOR"]
    panel["benchmark"] = panel.iloc[:, :10].mean(axis=1)
    panel["diff"] = panel["winner"] - panel["benchmark"]
    receipt = json.loads((ROOT / "FRENCH_LONG_ONLY_REFERENCE_RECEIPT.json").read_text())
    for row in receipt["months"]:
        key = int(row["month"].replace("-", ""))
        for label, field in (("winner", "winner_percent"), ("benchmark", "decile_average_percent"),
                             ("diff", "winner_minus_decile_average_pp")):
            close(panel.loc[key, label], row[field], f"{key}/{label}")
    checks = [("2005-2017", 2005, 2017), ("2018-2021", 2018, 2021), ("2022-2025", 2022, 2025)]
    for label, low, high in checks:
        sub = panel.loc[(panel.index // 100 >= low) & (panel.index // 100 <= high)]
        result = receipt["periods"][label]
        if len(sub) != result["paired_months"]:
            raise ValueError(f"count mismatch: {label}")
        close(12 * sub["winner"].mean(), result["winner_arithmetic_annual_percent"], label + "/winner")
        close(12 * sub["benchmark"].mean(), result["comparator_arithmetic_annual_percent"], label + "/benchmark")
        close(sub["diff"].mean(), result["difference_mean_pp_month"], label + "/diff")
        close((sub["diff"] > 0).mean(), result["winner_strictly_higher_fraction"], label + "/frequency")
    print(json.dumps({"monthly_rows_checked": len(panel), "periods_checked": len(checks), "status": "PASS"}))


if __name__ == "__main__":
    main()
