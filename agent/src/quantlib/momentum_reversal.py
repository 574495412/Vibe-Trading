"""Independent native monthly extreme-quintile intersection characteristic."""
import numpy as np
import pandas as pd


def source_momrev(panel):
    current, short, old, eligible = [panel[k] for k in
        ("close", "momrev_short_momentum", "momrev_old_momentum", "selection_eligible")]
    if eligible.isna().any().any() or not all(pd.api.types.is_bool_dtype(t) for t in eligible.dtypes):
        raise ValueError("Boolean as-of eligibility required")
    live = eligible & np.isfinite(current) & current.gt(0)
    result = current * np.nan
    for day in current.index:
        a_symbols = live.columns[(live.loc[day] & np.isfinite(short.loc[day])).to_numpy()]
        b_symbols = live.columns[(live.loc[day] & np.isfinite(old.loc[day])).to_numpy()]
        if min(len(a_symbols), len(b_symbols)) < 5:
            continue
        a = (pd.qcut(short.loc[day, a_symbols], q=5, labels=False, duplicates="drop") + 1).reindex(current.columns)
        b = (pd.qcut(old.loc[day, b_symbols], q=5, labels=False, duplicates="drop") + 1).reindex(current.columns)
        result.loc[day, (a.eq(5) & b.eq(1)).to_numpy()] = 1.
        result.loc[day, (a.eq(1) & b.eq(5)).to_numpy()] = 0.
    return result
