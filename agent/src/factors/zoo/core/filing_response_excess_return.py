"""A pre-admitted filing window's stock return less its benchmark return."""

import numpy as np

__alpha_meta__ = {
    "id": "core_filing_response_excess_return",
    "nickname": "财报相关申报窗口市场调整收益",
    "theme": ["momentum"],
    "formula_latex": r"C_{i,end}/C_{i,start}-C_{b,end}/C_{b,start}",
    "columns_required": ["close"],
    "extras_required": ["event_stock_start", "event_benchmark_start", "event_benchmark_end"],
    "universe": ["equity_us", "equity_hk"],
    "frequency": ["1M"],
    "min_warmup_bars": 0,
    "decay_horizon": 21,
    "stage": "research",
    "notes": "Local research: close is the admitted event-window ending economic feature close, aligned to the decision panel. US SEC and HKEX clocks/endpoints require separate caller admission; HK uses causal cash-reinvestment features and same-session 2800.HK, not a standard earnings surprise. Metadata support does not certify feed vintage or strategy validity.",
}


def compute(panel):
    end = panel["close"].where(lambda f: np.isfinite(f) & f.gt(0))
    start = panel["event_stock_start"].where(lambda f: np.isfinite(f) & f.gt(0))
    benchmark_end = panel["event_benchmark_end"].where(lambda f: np.isfinite(f) & f.gt(0))
    benchmark_start = panel["event_benchmark_start"].where(lambda f: np.isfinite(f) & f.gt(0))
    return end.div(start).sub(benchmark_end.div(benchmark_start))
