"""Annual operating cash flow less cash PP&E capex divided by market equity."""
import numpy as np

__alpha_meta__ = {
    "id": "core_equity_free_cash_yield",
    "nickname": "自由现金流收益率",
    "theme": ["value"],
    "formula_latex": r"(\mathrm{CFO}_{\mathrm{FY}}-\mathrm{CapEx}_{\mathrm{FY}})/\widehat{\mathrm{ME}}",
    "columns_required": ["fund:annual_operating_cash_flow", "fund:annual_cash_capex", "fund:reported_market_value"],
    "universe": ["equity_us"],
    "frequency": ["1M"],
    "decay_horizon": 63,
    "min_warmup_bars": 1,
    "stage": "research",
    "notes": "Cash PP&E capex is a nonnegative outflow from the same admitted annual filing. Missing capex is unknown.",
}


def compute(panel):
    cash = panel["fund:annual_operating_cash_flow"]
    capex = panel["fund:annual_cash_capex"]
    value = panel["fund:reported_market_value"]
    net = cash.where(np.isfinite(cash)) - capex.where(np.isfinite(capex) & capex.ge(0))
    return net.div(value.where(np.isfinite(value) & value.gt(0)))
