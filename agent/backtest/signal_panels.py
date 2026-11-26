"""Local precomputed-score adapter for native SignalEngine interfaces.

This supplies scores and holdings-aware target weights only. The owning native
engine still owns fills, costs, settlement, corporate actions and account NAV.
It does not certify feature provenance, target maturity or predictive validity.
"""
from pathlib import Path
import hashlib
import re
from collections.abc import Mapping
import numpy as np
import pandas as pd
from backtest.loaders.cboe_vix import _calendar


def read_score_panel(path, expected_sha256):
    """Read an exact immutable local score file; no URL or implicit refresh."""
    if not isinstance(expected_sha256,str) or re.fullmatch('[0-9a-f]{64}',expected_sha256) is None:
        raise ValueError('Exact source SHA256 required')
    path=Path(path).expanduser().resolve()
    with path.open('rb') as stream:
        h=hashlib.sha256()
        for chunk in iter(lambda:stream.read(1024*1024),b''):h.update(chunk)
    if h.hexdigest()!=expected_sha256:raise ValueError('Score panel SHA256 mismatch')
    return pd.read_csv(path,index_col=0,parse_dates=True,float_precision='round_trip')


def carry_monthly_budgets(decisions, exposure_by_execution):
    """Carry already completed source observations to each daily execution.

    Input mapping is executionDate -> (earlierSourceDecision, budget), e.g.
    the existing native monthly SignalEngine's frozen schedule. No future
    monthly observation is used before its first declared execution date.
    """
    calendar=_calendar(decisions)
    if not isinstance(exposure_by_execution,Mapping) or not exposure_by_execution:
        raise ValueError('Explicit observed monthly budget mapping required')
    entries=[]
    for key,value in exposure_by_execution.items():
        if not isinstance(value,(tuple,list)) or len(value)!=2:raise ValueError('Source decision and budget pair required')
        execution=pd.Timestamp(key);observation=pd.Timestamp(value[0]);budget=value[1]
        if (execution.tz is not None or observation.tz is not None or execution!=execution.normalize()
            or observation!=observation.normalize() or observation>=execution
            or isinstance(budget,(bool,np.bool_)) or not isinstance(budget,(int,float,np.number))
            or not np.isfinite(budget) or not 0<=budget<=1):
            raise ValueError('Earlier dated budget observation in [0,1] required')
        entries.append((execution,observation,float(budget)))
    entries.sort();epochs=pd.DatetimeIndex([r[0] for r in entries])
    if not epochs.is_unique:raise ValueError('Unique monthly execution dates required')
    # All input monthly observations are validated with their own XNYS range,
    # including an observation immediately before the first daily panel row.
    import exchange_calendars as xcals
    source_calendar=xcals.get_calendar('XNYS',start=min(r[1] for r in entries)-pd.Timedelta(days=14),
                                      end=max(epochs.max(),decisions[-1])+pd.Timedelta(days=14))
    for execution,observation,budget in entries:
        if observation not in source_calendar.sessions or execution!=source_calendar.next_session(observation):
            raise ValueError('Monthly budget must first apply at next XNYS session')
    rows=[]
    for day in decisions:
        execution=calendar.next_session(day);position=epochs.searchsorted(execution,side='right')-1
        if position<0:raise ValueError('No previously admitted budget; no warmup fallback')
        _,observation,budget=entries[position]
        if observation>day:raise ValueError('Future budget observation cannot be carried')
        rows.append(dict(execution=execution,decision=day,budget_observation=observation,budget=budget))
    return pd.DataFrame(rows).set_index('execution')


class PanelRankingSignalEngine:
    """Daily point-in-time scores through supported native timed selector.

    Caller must separately admit provenance, predictive/duplicate gates and
    the account contract. Construct one wrapper SignalEngine in a native run,
    using an immutable panel and explicit schedule. No account result here.
    """
    def __init__(self, scores, schedule, *, top_k=10, n_drop=1):
        if (not isinstance(scores,pd.DataFrame) or scores.empty or not scores.columns.is_unique
            or not all(isinstance(s,str) and s for s in scores.columns)
            or any(type(v) is not int for v in [top_k,n_drop]) or top_k<1 or not 0<=n_drop<=top_k):
            raise ValueError('Named daily score panel and explicit holdings selector required')
        calendar=_calendar(scores.index)
        try:values=scores.to_numpy(dtype=float)
        except (TypeError,ValueError):raise ValueError('Numeric finite-or-NaN scores required') from None
        if np.isinf(values).any():raise ValueError('Infinite scores are unsupported')
        if (not isinstance(schedule,pd.DataFrame) or list(schedule.columns)!=['decision','budget_observation','budget']
            or not isinstance(schedule.index,pd.DatetimeIndex) or not schedule.index.is_unique
            or schedule.index.tz is not None or not schedule.index.is_monotonic_increasing
            or len(schedule)!=len(scores)):
            raise ValueError('Exact ordered daily execution/budget schedule required')
        expected=pd.DatetimeIndex([calendar.next_session(day) for day in scores.index])
        observed=pd.DatetimeIndex(pd.to_datetime(schedule['decision']))
        sources=pd.DatetimeIndex(pd.to_datetime(schedule['budget_observation']))
        budgets=schedule['budget'].to_numpy(dtype=float)
        if (not schedule.index.equals(expected) or not observed.equals(scores.index)
            or sources.hasnans or sources.tz is not None or not sources.equals(sources.normalize())
            or (sources>observed).any() or not np.isfinite(budgets).all() or (budgets<0).any() or (budgets>1).any()):
            raise ValueError('Next-XNYS execution and already completed bounded budgets required')
        self.scores=pd.DataFrame(values.copy(),index=scores.index.copy(),columns=scores.columns.copy())
        self.schedule=schedule.copy(deep=True);self.top_k=top_k;self.n_drop=n_drop

    def generate(self,data_map):
        if not isinstance(data_map,dict) or not data_map:raise ValueError('Native per-symbol observed price map required')
        symbols=sorted(data_map);observed={}
        for symbol,frame in data_map.items():
            if (not isinstance(frame,pd.DataFrame) or not isinstance(frame.index,pd.DatetimeIndex)
                or frame.index.tz is not None or not frame.index.is_unique or not frame.index.is_monotonic_increasing
                or 'close' not in frame):
                raise ValueError('Ordered native per-symbol observed dates required')
            close=frame['close'].to_numpy(dtype=float,na_value=np.nan)
            observed[symbol]=self.scores.index.isin(frame.index[np.isfinite(close)&(close>0)])
        # A forecast for a stock without an observed current native price row
        # must not influence another stock's cross-sectional rank. No backfill.
        panel=self.scores.reindex(columns=symbols)
        panel=panel.where(np.column_stack([observed[s] for s in symbols]))
        counts=panel.notna().sum(axis=1)
        spread=panel.max(axis=1)-panel.min(axis=1)
        if (counts<self.top_k).any() or spread.le(1e-12).any():
            raise ValueError('Enough observed nondegenerate ranks required; no alphabetical or cash fallback')
        ranks=panel.rank(axis=1,ascending=False,method='first')
        strength=(len(symbols)+1-ranks).div(len(symbols)).fillna(0.)
        return {s:strength[s].reindex(data_map[s].index).fillna(0.) for s in symbols}

    def select_rebalance_targets_at(self,scores,held,timestamp):
        timestamp=pd.Timestamp(timestamp)
        if timestamp.tz is not None or timestamp!=timestamp.normalize() or timestamp not in self.schedule.index:
            raise ValueError('Declared daily execution clock required')
        row=self.schedule.loc[timestamp]
        if not pd.Timestamp(row['budget_observation'])<=pd.Timestamp(row['decision'])<timestamp:
            raise ValueError('Already completed budget and score decisions required')
        if not isinstance(scores,Mapping) or not all(np.isfinite(v) for v in scores.values()):
            raise ValueError('Known native lagged score strengths required')
        ordered=sorted((s for s,value in scores.items() if value>0),key=lambda s:(-scores[s],s))
        if len(ordered)<self.top_k:raise ValueError('Insufficient known lagged ranks; no cash or baseline fallback')
        incumbents=[s for s in ordered if s in held][:self.top_k]
        protected=set(incumbents[:max(0,len(incumbents)-self.n_drop)])
        additions=[s for s in ordered if s not in protected][:self.top_k-len(protected)]
        return dict.fromkeys(sorted(protected.union(additions)),float(row['budget'])/self.top_k)
