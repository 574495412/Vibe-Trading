"""Annual cash-flow quality, using same-filing, same-period inputs."""

__alpha_meta__ = {
    "id": "core_negaccr",
    "nickname": "NEGACCR 现金流质量",
    "theme": ["quality"],
    "formula_latex": r"(CFO-NI)/Assets",
    "columns_required": ["fund:cfo", "fund:net_income", "fund:total_assets"],
    "extras_required": ["available_at"],
    "universe": ["equity_us"],
    "frequency": ["1d"],
    "decay_horizon": 252,
    "min_warmup_bars": 0,
    "notes": "Annual CFO and net income must share period, filing and currency; total assets from "
    "the same filing. Upstream as-of adapter selects known filings/amendments; timestamps "
    "must be timezone-aware. Late/unknown data stays NaN. Not consolidated accruals or "
    "industry-neutral quality. Costed account results are conditional, not proven alpha.",
}


def compute(panel):
    import pandas as pd

    assets = panel["fund:total_assets"]
    if assets.index.tz is None:
        raise ValueError("Quality decision index must be timezone-aware")
    available = panel["available_at"]
    known = available.notna()
    for symbol in available:
        times = available[symbol]
        if not isinstance(times.dtype, pd.DatetimeTZDtype):
            raise ValueError("available_at must contain timezone-aware datetime columns")
        known[symbol] = times.notna() & (times <= assets.index)
    return ((panel["fund:cfo"] - panel["fund:net_income"]) / assets.where(assets > 0)).where(
        known
    )
