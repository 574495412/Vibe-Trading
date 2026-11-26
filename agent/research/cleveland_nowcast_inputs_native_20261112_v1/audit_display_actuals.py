"""Cross-source identity check only: display actuals never enter predictors."""

import json
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent


def main():
    raw = json.loads((HERE / "runtime/reference/nowcast_year.json").read_text())
    display = {}
    for chart in raw:
        period = str(pd.Period(chart["chart"]["subcaption"], freq="M"))
        for series in chart["dataset"]:
            if series["seriesname"] not in ["Actual CPI Inflation", "Actual Core CPI Inflation"]:
                continue
            name = "CPI_YOY" if series["seriesname"] == "Actual CPI Inflation" else "CORE_CPI_YOY"
            values = {float(point["value"]) for point in series["data"] if point["value"] != ""}
            display[name, period] = sorted(values)
    protocol = json.loads((HERE / "protocol.json").read_text())
    initial = pd.read_csv(protocol["initial_release_contract"])
    initial = initial[initial.series_id.isin(["CPI_YOY", "CORE_CPI_YOY"])]
    rows = []
    for row in initial.itertuples(index=False):
        values = display.get((row.series_id, row.reference_period), [])
        rows.append(
            dict(
                series_id=row.series_id,
                reference_period=row.reference_period,
                bls_initial=float(row.value),
                cleveland_display_values=values,
                exact_match=len(values) == 1 and abs(values[0] - row.value) < 1e-9,
            )
        )
    result = dict(
        role="cross_source_diagnostic_only",
        rows=rows,
        exact_matches=sum(r["exact_match"] for r in rows),
        unknown_or_conflicting=sum(not r["exact_match"] for r in rows),
        display_actuals_used_as_forecasts=False,
        original_bls_source_remains_actual_owner=True,
    )
    (HERE / "display_actual_reconciliation.json").write_text(json.dumps(result, indent=2) + "\n")
    print(
        "DISPLAY_ACTUAL_DIAGNOSTIC",
        result["exact_matches"],
        "exact;",
        result["unknown_or_conflicting"],
        "different/missing;no predictor mutation",
    )


if __name__ == "__main__":
    main()
