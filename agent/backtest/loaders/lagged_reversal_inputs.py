"""Native exact-calendar lag binding for the source medium-run reversal.

Reuse existing completed-month, event-boundary and eligibility ownership;
this module neither fills missing returns nor computes an account return.
"""
from backtest.loaders.momrev_inputs import momrev_monthly_inputs

LAGS = (13, 14, 15, 16, 17, 18)


def medium_run_reversal_inputs(price, blocked, decisions, eligible):
    """Supply six exact month lags under the existing 37-month identity guard."""
    base = momrev_monthly_inputs(price, blocked, decisions, eligible)
    fields = {'close': base['panel']['close'],
              'selection_eligible': base['panel']['selection_eligible']}
    monthly = base['monthly_return']
    for lag in LAGS:
        frame = monthly.reindex(decisions.to_period('M') - lag).copy()
        frame.index = decisions
        fields[f'reversal_month_lag{lag}'] = frame
    return dict(panel=fields, monthly_close=base['monthly_close'], monthly_return=monthly,
                monthly_events=base['monthly_events'],
                existing_old_momentum=base['panel']['momrev_old_momentum'],
                existing_short_momentum=base['panel']['momrev_short_momentum'],
                event_free=base['event_free'])
