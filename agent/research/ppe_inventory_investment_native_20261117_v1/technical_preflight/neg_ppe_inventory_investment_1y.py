"""Fixed negative gross-PPE/inventory investment formula, local SEC inputs."""
import numpy as np

__alpha_meta__ = {
    'id': 'core_neg_ppe_inventory_investment_1y', 'theme': ['investment'],
    'formula_latex': r'-[(PPE^{gross}_t-PPE^{gross}_{t-12})+(Inventory_t-Inventory_{t-12})]/Assets_{t-12}',
    'columns_required': ['fund:investment_gross_ppe', 'fund:investment_gross_ppe_lag12m',
                         'fund:investment_inventory', 'fund:investment_inventory_lag12m',
                         'fund:investment_assets_lag12m'],
    'extras_required': [], 'universe': ['equity_us'], 'frequency': ['1M'],
    'min_warmup_bars': 0, 'decay_horizon': 21, 'stage': 'research',
    'notes': 'Pinned OpenSourceAP InvestPPEInv negative direction. Exact 0/12-calendar-month as-of annual USD stock balances;literal GrossPPE,InventoryNet andlaggedAssets,notcashcapex/netPPE. Localpositive-assetguard,signedreportedstockvalues,acceptance+1h/550daylatestfiling rules andfixedUS495/monthly diagnostics differ fromCompustat andoriginalcomplex3x3portfolios. No missingzero,comparativefiling shortcut oracceptedalpha claim.'
}


def compute(panel):
    ppe, prior_ppe, inventory, prior_inventory, assets = [panel[k] for k in __alpha_meta__['columns_required']]
    valid = np.isfinite(ppe) & np.isfinite(prior_ppe) & np.isfinite(inventory) & np.isfinite(prior_inventory) & np.isfinite(assets) & assets.gt(0)
    with np.errstate(over='ignore', divide='ignore', invalid='ignore'):
        value = -((ppe-prior_ppe)+(inventory-prior_inventory))/assets
    return value.where(valid & np.isfinite(value))
