"""Annual operating cash flow divided by the admitted market equity proxy."""
import numpy as np

__alpha_meta__ = {
    "id": "core_equity_operating_cash_yield",
    "nickname": "经营现金流收益率",
    "theme": ["value"],
    "formula_latex": r"\mathrm{CFO}_{\mathrm{FY}}/\widehat{\mathrm{ME}}",
    "columns_required": ["fund:annual_operating_cash_flow", "fund:reported_market_value"],
    "universe": ["equity_us", "equity_hk"],
    "frequency": ["1M"],
    "decay_horizon": 63,
    "min_warmup_bars": 1,
    "stage": "research",
    "notes": "Requires as-of annual cash flow and a positive reported-share market value proxy in the same currency.",
}


def compute(panel):
    cash = panel["fund:annual_operating_cash_flow"]
    value = panel["fund:reported_market_value"]
    return cash.where(np.isfinite(cash)).div(value.where(np.isfinite(value) & value.gt(0)))
