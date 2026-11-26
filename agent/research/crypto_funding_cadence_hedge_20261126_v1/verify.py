"""Rebuild the paired cashflows and matched date statistics."""

from pathlib import Path

import numpy as np
import pandas as pd

from study import HERE, MODELS, read, receipt, write


def main():
    path = HERE / "result.json"
    result = read(path)
    observations = pd.DataFrame(result["observations"])
    weights = 1 / (1 + observations.beta)
    checks, errors = 0, []
    for rate, outcome in result["by_cost_bp"].items():
        fee = int(rate) / 10_000
        alt_quantity_cost = weights / (1 + fee)
        btc_quantity_cost = (1 - weights) / (1 + fee)
        alt_sale = alt_quantity_cost * (1 + observations.alt_price_return)
        btc_cover = btc_quantity_cost * (1 + observations.btc_price_return)
        alt_delta = alt_sale - weights - alt_sale * fee - alt_quantity_cost * observations.alt_funding_paid
        btc_delta = btc_quantity_cost - btc_cover - fee * (btc_quantity_cost + btc_cover)
        btc_delta += btc_quantity_cost * observations.btc_funding_paid
        frame = pd.DataFrame({"clock": observations.clock, "full_alt": alt_delta / weights, "matched_alt_cash": alt_delta,
                              "paired": alt_delta + btc_delta, "short_leg_net": btc_delta})
        days = frame.groupby("clock", sort=True).mean()
        written = pd.DataFrame(outcome["daily_endpoints"]).T
        assert days.index.equals(written.index)
        differences = days - written[days.columns]
        np.testing.assert_allclose(differences, 0, atol=1e-12, rtol=0)
        errors.append(float(differences.abs().to_numpy().max()))
        checks += len(days) * len(days.columns)
        for model in MODELS:
            values = days[model]
            expected = outcome["pooled"][model]
            np.testing.assert_allclose([values.mean(), values.ge(.05).mean(), values.le(-.05).mean()],
                                      [expected["mean"], expected["up_5pct"], expected["down_5pct"]], atol=1e-12, rtol=0)
    write(HERE / "verification.json", {"result": receipt(path), "source": receipt(Path(__file__)),
                                      "individual_endpoints_checked": checks, "maximum_absolute_return_error": max(errors)})
    print(checks, max(errors))


if __name__ == "__main__":
    main()
