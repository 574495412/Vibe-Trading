"""Seven-day token price reversal at the supply observation clock."""

__alpha_meta__ = {
    "id": "core_crypto_supply_price_control",
    "theme": ["reversal"],
    "formula_latex": r"-\log (C_{t-2}/C_{t-9})",
    "columns_required": ["close"],
    "extras_required": ["past_return"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 7,
    "min_warmup_bars": 10,
    "stage": "research",
}


def compute(panel):
    return -panel["past_return"]
