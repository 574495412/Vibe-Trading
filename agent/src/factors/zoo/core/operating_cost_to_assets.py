"""Positive operating-cost/asset characteristic;source imputation is caller-owned."""

import numpy as np

__alpha_meta__ = {
    "id": "core_operating_cost_to_assets",
    "theme": ["leverage"],
    "formula_latex": r"(COGS+SGA)/Assets",
    "columns_required": ["fund:operating_cost_cogs", "fund:operating_cost_sga", "fund:operating_cost_assets"],
    "universe": ["equity_us"],
    "frequency": ["1M"],
    "min_warmup_bars": 0,
    "decay_horizon": 252,
    "stage": "research",
    "notes": "Positive OpenSourceAP OPLeverage arithmetic adapted to same-accession SEC annual USD fields. "
    "Native input owner retains strict versus explicitly flagged missing-SGA-as-zero proxy;not financial leverage or account leverage. "
    "Issuer coverage,class mapping,availability and Compustat tag equivalence remain separate checks.",
}


def compute(panel):
    cogs, sga, assets = [panel[k] for k in __alpha_meta__["columns_required"]]
    valid = np.isfinite(cogs) & np.isfinite(sga) & np.isfinite(assets) & assets.gt(0)
    result=(cogs+sga)/assets
    return result.where(valid & np.isfinite(result))
