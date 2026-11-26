"""Local strict annual-input extension for admitted monthly SEC snapshots.

These functions prepare native fundamental fields, never select stocks or
calculate portfolio returns. Archived companyfacts and supplied filing clocks
are conditional inputs, not proof of historical API vintages or identity.
"""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping

import numpy as np
import pandas as pd

from backtest.loaders._fundamental_schema import SEC_CONCEPT_MAP

RATIO_COLUMNS = ('fund:asset_growth', 'fund:gross_profitability')


def _clock(value: Any) -> pd.Timestamp:
    result = pd.Timestamp(value)
    if pd.isna(result) or result.tzinfo is None:
        raise ValueError('Require a known timezone-aware availability/decision clock')
    return result.tz_convert('UTC')


def _number(value: Any) -> Decimal | None:
    try:
        n = Decimal(str(value))
        return n if n.is_finite() else None
    except (InvalidOperation, ValueError):
        return None


def index_annual_rnd_facts(companyfacts):
    """Exact reported annualR&D tag;no acquired-IPRD/component substitute."""
    index={}
    node=companyfacts.get('facts',{}).get('us-gaap',{}).get('ResearchAndDevelopmentExpense',{})
    for unit,rows in node.get('units',{}).items():
        for row in rows:
            key=(row.get('accn'),row.get('start'),row.get('end'),row.get('form'))
            index.setdefault(key,[]).append(dict(row,unit=unit,tag='ResearchAndDevelopmentExpense'))
    return index


def admit_annual_rnd(annual,index,*,asof,max_age_days=550):
    """One selected annual disclosure;missing new report cannot reuse oldR&D.

    The owning annual snapshot supplies issuer/accession/acceptance+processing
    metadata. This reader validates its exact annual period and original USD
    facts at the decision. It does not supply a market-cap denominator.
    """
    now=_clock(asof);out=dict(status='UNKNOWN',reason='invalid_or_unavailable_annual',value=None,source_rows=[])
    if type(max_age_days) is not int or max_age_days<1:raise ValueError('Positive annual availability age required')
    if not isinstance(annual,Mapping) or not annual.get('available_at'):return out
    known=_clock(annual['available_at']);start=annual.get('annual_start');end=annual.get('period_end')
    if (known>now or now-known>pd.Timedelta(days=max_age_days) or annual.get('annual_start_conflict',True)
            or not start or not end or not 330<=(date.fromisoformat(end)-date.fromisoformat(start)).days+1<=400
            or date.fromisoformat(end)>now.date() or annual.get('form') not in {'10-K','10-K/A'}
            or not annual.get('accession')):return out
    out.update(accession=annual['accession'],form=annual['form'],annual_start=start,period_end=end,available_at=known.isoformat())
    rows=index.get((annual['accession'],start,end,annual['form']),[])
    visible=[r for r in rows if r.get('filed') and date.fromisoformat(r['filed'])<=now.date()]
    usd=[r for r in visible if r['unit']=='USD']
    out['source_rows']=usd
    if not visible:out['reason']='missing_reported_annual_rnd';return out
    if not usd:out['reason']='wrong_rnd_unit';return out
    values=[_number(r.get('val')) for r in usd]
    if any(v is None for v in values):out['reason']='invalid_rnd_value';return out
    if len(set(values))!=1:out['reason']='conflicting_rnd_values';return out
    number=float(values[0])
    if not np.isfinite(number) or (number==0 and values[0]!=0):out['reason']='unrepresentable_rnd_value';return out
    out.update(status='KNOWN_REPORTED_RND',reason='same_accession_exact_annual_usd',value=str(values[0]))
    return out


def admit_annual_inputs(annual: Mapping[str, Any], *, asof: Any,
                        companyfacts: Mapping[str, Any] | None = None,
                        max_age_days: int = 550) -> dict[str, Any]:
    """Admit same-accession, same-unit consecutive annual accounting inputs.

    ``available_at`` is supplied by the owning filing-index audit (in the
    research adapter: accepted time plus one hour). No earlier filing is used
    when the selected filing lacks a field. Current and comparative assets
    come from that same accession; they are not a lag of a daily filled series.
    """
    now, available = _clock(asof), _clock(annual.get('available_at'))
    empty = {**dict.fromkeys(RATIO_COLUMNS, np.nan), 'available_at': available,
             'gross_profit_source': 'unknown', 'reason': 'unavailable_or_invalid_annual'}
    if max_age_days < 1:
        raise ValueError('max_age_days must be positive')
    if available > now or now - available > pd.Timedelta(days=max_age_days) or annual.get('annual_start_conflict', True):
        return empty
    start, end = annual.get('annual_start'), annual.get('period_end')
    if not start or not end or not 330 <= (date.fromisoformat(end) - date.fromisoformat(start)).days + 1 <= 400:
        return empty
    accession = annual.get('accession')
    if not accession:
        return empty
    fields = annual.get('fields', {})

    def field(name: str, expected_end: str, expected_start: str | None = None) -> Decimal | None:
        row = fields.get(name, {})
        n = _number(row.get('value'))
        sources = row.get('source_rows', [])
        if (row.get('status') != 'AVAILABLE' or row.get('unit') != 'USD' or n is None
                or row.get('end') != expected_end or row.get('start') != expected_start or not sources):
            return None
        for source in sources:
            if (source.get('accn') != accession or source.get('end') != expected_end
                    or source.get('start') != expected_start or _number(source.get('val')) != n
                    or source.get('form') not in {'10-K', '10-K/A'}):
                return None
            if not source.get('filed') or date.fromisoformat(source['filed']) > now.date():
                return None
        return n

    assets = field('assets', end)
    if assets is None or assets <= 0:
        return {**empty, 'reason': 'invalid_current_assets'}
    output = {**empty, 'reason': 'partial_or_complete'}
    previous_end = (date.fromisoformat(start) - timedelta(days=1)).isoformat()
    previous = field('previous_assets', previous_end)
    if previous is not None and previous > 0:
        output['fund:asset_growth'] = float((assets - previous) / previous)
    reported = field('gross_profit', end, start)
    direct = fields.get('gross_profit', {})
    # An explicitly conflicting direct field cannot be rescued by another path.
    direct_conflict = direct.get('status') != 'AVAILABLE' and direct.get('reason') not in {None, 'missing'}
    if direct.get('status') == 'AVAILABLE' and reported is None:
        direct_conflict = True
    revenue = field('revenue', end, start)
    costs: set[Decimal] = set()
    if companyfacts is not None:
        gaap = companyfacts.get('facts', {}).get('us-gaap', {})
        for concept in SEC_CONCEPT_MAP['cogs']:
            for item in gaap.get(concept, {}).get('units', {}).get('USD', []):
                if (item.get('accn') == accession and item.get('start') == start and item.get('end') == end
                        and item.get('form') in {'10-K', '10-K/A'} and item.get('filed')
                        and date.fromisoformat(item['filed']) <= now.date()):
                    n = _number(item.get('val'))
                    if n is not None:
                        costs.add(n)
    derived = revenue - next(iter(costs)) if revenue is not None and revenue >= 0 and len(costs) == 1 and next(iter(costs)) >= 0 else None
    if len(costs) > 1 or direct_conflict or (reported is not None and derived is not None and reported != derived):
        output.update(gross_profit_source='conflict', reason='gross_profit_conflict')
        return output
    gross = derived if derived is not None else reported
    if gross is not None:
        output['fund:gross_profitability'] = float(gross / assets)
        output['gross_profit_source'] = 'revenue_minus_cogs' if derived is not None else 'reported_gross_profit'
    return output


def annual_snapshot_panel(source: Mapping[str, Any], *, snapshot_clocks: Mapping[str, Any],
                          decision_clocks: pd.Series, companyfacts: Mapping[str, Any] | None = None,
                          max_age_days: int = 550, max_snapshot_age_days: int = 45) -> pd.DataFrame:
    """Expand whole known snapshots, including UNKNOWN rows, onto daily clocks.

    Snapshot clocks must be the actual monthly observation timestamps; this
    cannot infer unobserved intervening filings from a monthly archive. A new
    UNKNOWN snapshot invalidates the old value rather than cell-wise ffill.
    Annual and snapshot ages expire on the daily decision clock.
    """
    if not decision_clocks.index.is_unique or not decision_clocks.index.is_monotonic_increasing:
        raise ValueError('Require unique chronological decision labels')
    decisions = pd.DatetimeIndex([_clock(v) for v in decision_clocks])
    if not decisions.is_unique or not decisions.is_monotonic_increasing:
        raise ValueError('Require unique chronological decision clocks')
    if max_snapshot_age_days < 1:
        raise ValueError('max_snapshot_age_days must be positive')
    rows, times = [], []
    for day, value in sorted(snapshot_clocks.items()):
        clock = _clock(value)
        state = source.get('states', {}).get(day, {})
        annual = source.get('annual_records', {}).get(state.get('accession'))
        row = {**dict.fromkeys(RATIO_COLUMNS, np.nan), 'available_at': pd.NaT,
               'gross_profit_source': 'unknown', 'reason': 'latest_snapshot_unknown'}
        if annual is not None and state.get('status') == 'DISCLOSURE_CHECKED_NOT_SECURITY_ADMITTED':
            row = admit_annual_inputs(annual, asof=clock, companyfacts=companyfacts, max_age_days=max_age_days)
        rows.append(row)
        times.append(clock)
    snapshots = pd.DatetimeIndex(times)
    if not len(snapshots) or not snapshots.is_unique or not snapshots.is_monotonic_increasing:
        raise ValueError('Require nonempty unique chronological snapshot clocks')
    values = pd.DataFrame(rows, index=snapshots)
    positions = snapshots.get_indexer(decisions, method='ffill')
    output = values.iloc[np.maximum(positions, 0)].copy()
    output.index = decision_clocks.index
    output['snapshot_at'] = [snapshots[p] if p >= 0 else pd.NaT for p in positions]
    annual_at = pd.DatetimeIndex(pd.to_datetime(output['available_at'], utc=True))
    observed_at = pd.DatetimeIndex(pd.to_datetime(output['snapshot_at'], utc=True))
    valid = ((positions >= 0) & annual_at.notna() & observed_at.notna() & (annual_at <= decisions)
             & (decisions - annual_at <= pd.Timedelta(days=max_age_days))
             & (decisions - observed_at <= pd.Timedelta(days=max_snapshot_age_days)))
    output.loc[~valid, list(RATIO_COLUMNS)] = np.nan
    output.loc[~valid, 'reason'] = 'no_current_known_snapshot'
    output.loc[positions < 0, 'available_at'] = pd.NaT
    output.loc[positions < 0, 'gross_profit_source'] = 'unknown'
    return output
