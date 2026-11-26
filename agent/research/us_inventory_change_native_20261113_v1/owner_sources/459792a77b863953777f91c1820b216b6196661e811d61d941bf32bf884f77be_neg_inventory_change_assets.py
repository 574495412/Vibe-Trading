"""Research-only SEC comparative-year adaptation of OpenSourceAP ChInv."""
from src.quantlib.inventory_change import negative_inventory_change_assets as compute

__alpha_meta__ = {
    "id": "core_neg_inventory_change_assets", "nickname": "Negative annual inventory change over average assets",
    "theme": ["growth", "quality"],
    "formula_latex": r"-\frac{Inventory_t-Inventory_{t-1}}{(Assets_t+Assets_{t-1})/2}",
    "columns_required": ["fund:annual_inventory"],
    "extras_required": ["fund:previous_annual_inventory", "fund:annual_assets", "fund:previous_annual_assets"],
    "universe": ["equity_us"], "frequency": ["1M"], "min_warmup_bars": 0,
    "decay_horizon": 252, "stage": "research",
    "notes": "Independent mathematical adaptation with pinned ChInv negative direction. Caller must admit same-selected-filing annual USD InventoryNet/Assets at current and prior fiscal endpoints; no missing-as-zero/component substitution. SEC comparative fiscal values differ from source12month-lagged Compustat monthly snapshots; current API/acceptance clocks do not certify historical firstseen or paper reproduction. Registry definition is not accepted independent alpha or funded return evidence. No GPL code imported/executed.",
}
