"""Generic characteristic/state product,not an independently discovered alpha."""

import numpy as np

__alpha_meta__ = {
    "id": "core_macro_state_interaction",
    "theme": ["momentum"],
    "formula_latex": r"z_{i,t}\,m_t",
    "columns_required": ["close"],
    "extras_required": ["ranked_stock_characteristic", "admitted_macro_state"],
    "universe": ["equity_us"],
    "frequency": ["1M"],
    "min_warmup_bars": 0,
    "decay_horizon": 21,
    "stage": "research",
    "notes": "Generic macro interaction inspired by GKX,not its920covariate replication. "
    "Caller owns known-as-of macro clocks and stock preprocessing. Same-date positive "
    "common multiplication preserves stock rank IC;its role is temporal model conditioning,not new independent alpha.",
}


def compute(panel):
    stock = panel["ranked_stock_characteristic"]
    state = panel["admitted_macro_state"]
    if not stock.index.equals(state.index) or not stock.columns.equals(state.columns):
        raise ValueError("Exactly aligned stock/state axes required")
    state = state.where(np.isfinite(state))
    if state.nunique(axis=1, dropna=True).gt(1).any():
        raise ValueError("One common macro value per decision required")
    return (stock * state).where(np.isfinite(stock) & state.notna())
