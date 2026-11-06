"""Da, Gurun and Warachka (2014), equation (1), information discreteness.

https://doi.org/10.1093/rfs/hhu003 . Raw ID is NOT an unconditional alpha.
Interpret lower ID only conditional on formation-period returns (PRET).
"""

from src.factors.base import fip_formation

__alpha_meta__ = {
    "id": "core_equity_fip_id",
    "nickname": "FIP information discreteness",
    "theme": ["momentum"],
    "formula_latex": r"sgn(PRET)(p_{neg}-p_{pos})",
    "columns_required": ["close"],
    "extras_required": ["total_return"],
    "universe": ["equity_us"],
    "frequency": ["1M"],
    "decay_horizon": 126,
    "min_warmup_bars": 253,
    "stage": "research",
    "notes": "Twelve full calendar months preceding the observation month; skip the observation month. "
    "Zero-return days remain in the denominator. Any missing session return makes the window unknown. "
    "PRET=0 is undefined. Lower ID is continuity, not a buy direction absent PRET conditioning. "
    "Monthly cash implementation is an explicit adaptation of the paper six-month long-short experiment.",
}


def formation(panel):
    return fip_formation(panel["total_return"])


def compute(panel):
    return formation(panel)[1]
