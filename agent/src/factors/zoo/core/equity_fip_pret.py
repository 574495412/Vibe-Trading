"""Formation-period return paired with source-defined FIP information discreteness."""

from src.factors.base import fip_formation

__alpha_meta__ = {
    "id": "core_equity_fip_pret",
    "nickname": "FIP twelve-month PRET control",
    "theme": ["momentum"],
    "formula_latex": r"\prod_{d\in prior\ 12\ full\ months}(1+r_d)-1",
    "columns_required": ["close"],
    "extras_required": ["total_return"],
    "universe": ["equity_us"],
    "frequency": ["1M"],
    "decay_horizon": 126,
    "min_warmup_bars": 253,
    "stage": "research",
    "notes": "Companion PRET for FIP; observation month skipped. Explicit calendar window, not the existing 252/21-session M12.",
}


def compute(panel):
    return fip_formation(panel["total_return"])[0]
