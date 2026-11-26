"""Supporting causal-prefix recomputation through the same native input owners."""

from copy import deepcopy

import exchange_calendars as xcals
import numpy as np
import pandas as pd

from common import HERE, read, save, sha
from build_inputs import panel
from backtest.loaders.sec_material_agreements import agreement_response_windows, agreement_source_coverage
from backtest.loaders.macro_response_windows import prepared_response_endpoints
from src.factors.registry import Registry
from src.quantlib.event_response_history import completed_response_moments


def recompute(corpus, symbol, prices, market, mask, closes, cutoffs, registry):
    windows = agreement_response_windows(corpus, closes, cutoffs)["windows"]
    ends = pd.DatetimeIndex([w["sessions"][-1] for w in windows])
    if windows:
        endpoints = prepared_response_endpoints(prices[[symbol]], market, ends,
            [dict(decision=w["sessions"][-1], sessions=w["sessions"]) for w in windows], event_mask=mask[[symbol]])
        valid = endpoints["panel"]["close"][symbol].notna()
        if valid.any():
            # The diagnostic prefix may consist entirely of unsupported source
            # endpoints. Never weaken Registry's95%-NaN guard or invent values.
            response = registry.compute("core_completed_window_excess_return",
                {key:frame.loc[valid] for key,frame in endpoints["panel"].items()}).reindex(ends)
        else:
            response = pd.DataFrame(index=ends, columns=[symbol], dtype=float)
    else:
        response = pd.DataFrame(index=ends, columns=[symbol], dtype=float)
    moments = completed_response_moments(response, windows, cutoffs)["panel"]
    coverage = agreement_source_coverage(corpus, cutoffs)
    for number, (day, cutoff) in enumerate(cutoffs.items()):
        eligible = [w for w in windows if cutoff-pd.Timedelta(days=365) <= pd.Timestamp(w["available_at"]) <= pd.Timestamp(w["completion_at"]) <= cutoff]
        complete = all(pd.notna(response.at[pd.Timestamp(w["sessions"][-1]), symbol]) for w in eligible)
        if not coverage.iloc[number].source_coverage_known or not complete:
            for name in moments:
                moments[name].at[day,symbol] = np.nan
    return moments


def main():
    p = read(HERE/"protocol.json")
    receipt = read(HERE/"runtime/inputs/receipt.json")
    for path,digest in receipt["dependencies"].items():
        assert sha(path)==digest,path
    source = HERE.parent/"us_connors_vix_native_20261112_v1/runtime/inputs_full_history"
    prices,mask = panel(source/"price.csv"),panel(source/"nonordinary.csv")
    market = panel(HERE.parent/"source_strategy_rd_20261106_v1/inputs/SPY.US.csv").close.reindex(prices.index)
    expected = {name:panel(HERE/"runtime/inputs"/(name+".csv")) for name in ["weighted_sum","weight_sum","complete_windows"]}
    dates = expected["weighted_sum"].index[:22]
    pivot = dates[-1]
    clocks = read(p["decision_clocks"])
    cutoffs = pd.Series([pd.Timestamp(clocks[str(d.date())]["asof"]) for d in dates],index=dates)
    closes = xcals.get_calendar("XNYS",start=prices.index[0],end=prices.index[-1]).schedule.close.reindex(prices.index)
    altered,market_altered,mask_altered = prices.copy(),market.copy(),mask.copy()
    altered.loc[altered.index>pivot] *= 19
    market_altered.loc[market_altered.index>pivot] *= 23
    mask_altered.loc[mask_altered.index>pivot] = True
    corpora = read(HERE/"runtime/inputs/corpora.json")
    results = {variant:{key:pd.DataFrame(np.nan,index=dates,columns=prices.columns) for key in expected}
               for variant in ["source_and_price_truncation","future_price_and_event_mask_mutation"]}
    registry = Registry()
    for corpus in corpora:
        prefix = deepcopy(corpus)
        prefix["events"] = [r for r in corpus["events"] if pd.Timestamp(r["fallback_known_at"]) <= cutoffs.iloc[-1]]
        for symbol in corpus["symbols"]:
            for variant,c,stock,benchmark,events,session in [
                ("source_and_price_truncation",prefix,prices.loc[:pivot],market.loc[:pivot],mask.loc[:pivot],closes.loc[:pivot]),
                ("future_price_and_event_mask_mutation",corpus,altered,market_altered,mask_altered,closes)]:
                computed = recompute(c,symbol,stock,benchmark,events,session,cutoffs,registry)
                for key in expected:
                    results[variant][key][symbol] = computed[key][symbol]
    for variant in results:
        for key in expected:
            pd.testing.assert_frame_equal(expected[key].loc[dates],results[variant][key],check_exact=True)
    save(HERE/"causal_prefix_verification.json",dict(original_decisions_checked=len(dates),issuer_stock_decisions=len(dates)*len(prices.columns),
        panel_cells_per_variant=len(dates)*len(prices.columns)*len(expected),variants=list(results),
        exact_values_and_unknown_masks=True,source_corpus_is_current_capture_not_certified_historical_vintage=True,
        native_owners=["sec_material_agreements","filing_windows","macro_response_windows","event_response_history"],
        account_returns_computed=False,independent_oos=False))
    print("CAUSAL_PREFIX_EXACT",len(dates),"decisions;2variants",flush=True)


if __name__ == "__main__":
    main()
