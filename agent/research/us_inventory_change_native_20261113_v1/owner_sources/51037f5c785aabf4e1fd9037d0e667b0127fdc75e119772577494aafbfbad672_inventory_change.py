"""Independent negative inventory-change characteristic, without portfolios."""
import numpy as np


def negative_inventory_change_assets(panel):
    current = panel["fund:annual_inventory"]
    previous = panel["fund:previous_annual_inventory"]
    assets = panel["fund:annual_assets"]
    prior_assets = panel["fund:previous_annual_assets"]
    valid = (current.ge(0) & previous.ge(0) & assets.gt(0) & prior_assets.gt(0))
    for frame in [current, previous, assets, prior_assets]:
        valid &= np.isfinite(frame)
    return (-(current - previous) / ((assets + prior_assets) / 2)).where(valid)
