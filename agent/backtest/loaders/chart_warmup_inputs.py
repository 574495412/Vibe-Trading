"""Native as-of-only completion of pre-account chart context from cached bars.

This never edits account quotes or admits a trade. Publisher-normalized OHLC
candidates remain conditional research data; volume is not converted into a
legal share quantity. All existing bars and the classifier contract are fixed.
"""
import numpy as np
import pandas as pd

FIELDS=["open","high","low","close","volume"]
BASES={"PROVIDER_DECLARED_NOMINAL","PROVIDER_EVENT_NORMALIZED_OHLC"}


def _source_float(value):
    try:return float(value)
    except (TypeError,ValueError):return np.nan


def cached_chart_context(account, nominal, volumes, *, symbol, sessions):
    span=pd.DatetimeIndex(sessions)
    if len(span)!=39 or span.has_duplicates or not span.is_monotonic_increasing:
        raise ValueError("Exact39ordered exchange sessions required")
    if not account.index.is_unique or not account.index.is_monotonic_increasing or account.empty:
        raise ValueError("Observed ordered original account quotes required")
    original=account.reindex(span)[FIELDS].copy()
    needed=span[span<account.index[0]]
    result=dict(frame=original,reason=None,warmup_rows_added=0,asof_overlap_rows=0,
                original_account_bars_unchanged=True,historical_firstseen_certified=False)
    if not len(needed):
        return result

    def unknown(reason):return dict(result,reason=reason)

    # Restrict source observations to the actual context before inspecting
    # identity, units or overlap. Future discrepancies cannot erase past inputs.
    n=nominal.loc[nominal["historical_symbol"].eq(symbol)].copy()
    n["date"]=pd.to_datetime(n["date"])
    n=n.loc[n["date"].isin(span)]
    if len(n)!=39 or n["date"].duplicated().any():
        return unknown("cached_nominal_context_missing_or_duplicate")
    if n["package_label"].nunique()!=1 or n["package_label"].isna().any():
        return unknown("cached_package_identity_ambiguous")
    if n["error"].notna().any() or not n["price_basis"].isin(BASES).all():
        return unknown("cached_nominal_units_unknown")
    label=n["package_label"].iloc[0]
    v=volumes.loc[volumes["ticker"].eq(label)].copy()
    v["date"]=pd.to_datetime(v["date"])
    v=v.loc[v["date"].isin(span)]
    if len(v)!=39 or v["date"].duplicated().any():
        return unknown("cached_volume_context_missing_or_duplicate")
    n=n.set_index("date").reindex(span);v=v.set_index("date").reindex(span)
    if not n["provider_source"].eq(v["source"]).all() or n["provider_source"].nunique()!=1:
        return unknown("cached_provider_context_disagrees")
    history=pd.DataFrame({field:n["nominal_candidate_"+field].map(_source_float)
                          for field in FIELDS[:4]},index=span)
    history["volume"]=pd.to_numeric(v["volume"],errors="coerce")
    values=history.to_numpy(float)
    if not np.isfinite(values).all() or (values[:,:4]<=0).any() or (values[:,4]<0).any():
        return unknown("cached_context_nonfinite_or_invalid")
    overlap=span[span>=account.index[0]]
    if not len(overlap) or not np.array_equal(original.loc[overlap].to_numpy(float),history.loc[overlap].to_numpy(float)):
        return unknown("asof_ohlcv_overlap_disagrees")
    combined=original.copy()
    combined.loc[needed,FIELDS]=history.loc[needed,FIELDS]
    pd.testing.assert_frame_equal(combined.loc[overlap],original.loc[overlap],check_exact=True)
    return dict(result,frame=combined,warmup_rows_added=len(needed),asof_overlap_rows=len(overlap),
                cached_package_label=label,conditional_price_basis=True,
                share_entitlements_or_tradability_certified=False)
