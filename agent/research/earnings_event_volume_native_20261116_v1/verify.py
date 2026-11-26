"""Independent source-window/scalar-statistic and native-artifact audit only.

Does not import the native event-volume loader/Registry or simulate an account.
"""
from collections import Counter
from decimal import Decimal
from math import fsum, sqrt
from pathlib import Path
import json
import sqlite3

import exchange_calendars as xcals
import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from freeze import HERE, RESEARCH, read, save, sha


def panel(path):
    return pd.read_csv(path,index_col=0,parse_dates=True,float_precision='round_trip')


def main():
    assert not (HERE/'independent_verification.json').exists()
    p = read(HERE/'protocol.json'); frozen = read(HERE/'implementation_freeze.json')
    for path,h in {**frozen['files'],**frozen['input_hashes']}.items():
        assert sha(path)==h,path
    paths = {k:Path(v['path']) for k,v in p['inputs'].items()}
    out = HERE/'runtime'; result = read(HERE/'screen_results.json')
    baseline = panel(paths['baseline']); raw = panel(out/'raw.csv')
    volume = panel(paths['volume']).reindex(columns=baseline.columns)
    means = {n:panel(out/(n+'.csv')) for n in ['event_share_volume_mean','reference_share_volume_mean']}
    selected = {(r['decision'],s):r for s,rows in read(paths['event_manifest']).items() for r in rows}
    units = read(paths['unit_events'])
    unit_pairs = [(r['symbol'],pd.Timestamp(r['date'])) for r in units['pure_splits']+units['nonordinary']]
    cal = xcals.get_calendar('XNYS',start='2019-12-01',end='2027-12-31')
    days = list(volume.index); day_positions = {d:i for i,d in enumerate(days)}
    clocks = read(paths['decision_clocks'])
    reasons = Counter(); cells = known = checked_volume_values = 0; max_mean_error = max_factor_error = 0.
    for observed in read(out/'snapshots.json'):
        cells += 1; symbol = observed['symbol']; day = observed['decision']; label = pd.Timestamp(day)
        cutoff = pd.Timestamp(clocks[day]['asof'])
        row = selected.get((day,symbol)); evt = ref = None
        reason = 'no_original_selected_event'
        if row is not None:
            available = pd.Timestamp(row['known_at']); acceptance = available-pd.Timedelta(hours=1)
            anchor_date = pd.Timestamp(acceptance.tz_convert('America/New_York').date())
            assert observed['known_at'] == row['known_at'] and observed['accession'] == row['accession']
            assert observed['legacy_event_report_date'] == row['report_date']
            if available>cutoff or pd.Timestamp(row['window_close_utc'])>cutoff:
                reason = 'original_event_not_yet_admissible'
            else:
                d0 = cal.date_to_session(anchor_date,direction='next')
                i = day_positions.get(d0)
                if i is None or i<63 or i+1>=len(days):
                    reason = 'insufficient_complete_session_history'
                else:
                    reference_days = [days[i+j] for j in range(-63,-7)]
                    event_days = [days[i+j] for j in [-1,0,1]]
                    assert observed['reference_sessions'] == [str(d.date()) for d in reference_days]
                    assert observed['event_sessions'] == [str(d.date()) for d in event_days]
                    assert observed['anchor'] == str(d0.date())
                    if cal.session_close(event_days[-1])>cutoff:
                        reason = 'event_volume_not_completed'
                    elif any(s==symbol and days[i-63]<=d<=days[i+1] for s,d in unit_pairs):
                        reason = 'crossed_known_unit_event'
                    else:
                        a = [volume.at[d,symbol] for d in event_days]
                        b = [volume.at[d,symbol] for d in reference_days]
                        checked_volume_values += len(a)+len(b)
                        if not all(np.isfinite(x) and x>=0 for x in a+b):
                            reason = 'missing_or_invalid_daily_volume'
                        elif fsum(b)==0:
                            reason = 'zero_reference_or_nonfinite_ratio'
                        else:
                            # Decimal sum/division is independent of native fsum means.
                            evt = sum(map(lambda x:Decimal(str(x)),a))/Decimal(3)
                            ref = sum(map(lambda x:Decimal(str(x)),b))/Decimal(56)
                            reason = None; known += 1
        assert observed['reason']==reason,(day,symbol,observed['reason'],reason)
        assert observed['status'] == ('known' if reason is None else 'unknown')
        reasons[reason or 'admitted'] += 1
        for name,wanted in [('event_share_volume_mean',evt),('reference_share_volume_mean',ref)]:
            value = means[name].at[label,symbol]
            if wanted is None:
                assert pd.isna(value) and observed['event_mean' if name.startswith('event') else 'reference_mean'] is None
            else:
                delta = abs(float(wanted)-value); assert delta<=max(1e-9,abs(value)*5e-15)
                max_mean_error = max(max_mean_error,delta)
        if evt is None or pd.isna(baseline.at[label,symbol]):
            assert pd.isna(raw.at[label,symbol])
        else:
            expected = float(evt/ref-1); error = abs(raw.at[label,symbol]-expected)
            assert error < max(1e-13,abs(expected)*1e-13)
            max_factor_error = max(max_factor_error,error)
    assert cells==42*495 and known==sum(means['event_share_volume_mean'].notna().sum())
    pd.testing.assert_frame_equal(panel(out/'matched_baseline.csv'),baseline.where(raw.notna()),check_exact=True)
    # All finite predictive labels reconcile to next actual month-end prices.
    prices = panel(paths['price']); blocked = panel(paths['nonordinary']).astype(bool)
    labels = panel(paths['labels']); label_cells = 0; max_label_error = 0.
    old_mask = read(RESEARCH/'dollar_volume_source_native_20261115_v1/protocol.json')['inputs']['labels']
    assert sha(old_mask['path'])==old_mask['sha256']
    assert labels.notna().equals(panel(old_mask['path']).notna())
    for day in labels.index:
        month = day.to_period('M')+1
        end = cal.sessions_in_range(month.start_time,month.end_time.normalize())[-1]
        for symbol,value in labels.loc[day].dropna().items():
            window = prices.loc[day:end,symbol]
            assert np.isfinite(window).all() and window.gt(0).all()
            assert not blocked.loc[window.index[1:],symbol].any()
            error = abs(window.iloc[-1]/window.iloc[0]-1-value)
            assert error < 1e-14
            max_label_error = max(max_label_error,error); label_cells += 1
    assert label_cells==20314
    ic_cells = group_cells = 0; max_ic = max_nav = 0.; diagnostics = []
    for entry in read(out/'factor_receipts.json'):
        folder = out/'diagnostics'/entry['policy']/entry['split']
        # Native tool reads default pandas parser, not round_trip.
        factor = pd.read_csv(folder/'factor.csv',index_col=0,parse_dates=True)
        target = pd.read_csv(folder/'returns.csv',index_col=0,parse_dates=True)
        actual_ic = panel(folder/'analysis/ic_series.csv').iloc[:,0]
        actual_nav = panel(folder/'analysis/group_equity.csv'); nav = np.ones(5); values = []
        for day in factor.index:
            common = [s for s in factor if np.isfinite(factor.at[day,s]) and np.isfinite(target.at[day,s])]
            f = [factor.at[day,s] for s in common]; y = [target.at[day,s] for s in common]
            ic = float(spearmanr(f,y).statistic); values.append(ic)
            error = abs(ic-actual_ic.at[day]); assert error<1e-13; max_ic = max(max_ic,error); ic_cells += 1
            ordered = sorted(range(len(common)),key=lambda j:(f[j],j)); n = len(ordered)
            for g in range(5):
                members = [y[ordered[j]] for j in range(n)
                    if (j+1>=1+g*(n-1)/5 if g==0 else j+1>1+g*(n-1)/5)
                    and j+1<=1+(g+1)*(n-1)/5]
                nav[g] *= 1+fsum(members)/len(members)
                error = abs(nav[g]-actual_nav.at[day,'Group_'+str(g+1)])
                assert error < 2e-13; max_nav = max(max_nav,error); group_cells += 1
        a = np.asarray(values); std = float(a.std(ddof=1))
        summary = dict(ic_mean=round(float(a.mean()),6),ic_std=round(std,6),
            ir=round(float(a.mean())/std,4),ic_positive_ratio=round(float((a>0).mean()),4),ic_count=len(a))
        assert summary == read(folder/'analysis/ic_summary.json')
        diagnostics.append(dict(policy=entry['policy'],split=entry['split'],summary=summary))
    dedup = read(out/'deduplication.json')
    for path,h in dedup['peer_hashes'].items():
        assert sha(path)==h,path
    # Independent scalar Pearson for the largest three observed correlations.
    corr_cells = 0; max_corr_error = 0.
    bundle = RESEARCH/'qlib_xgboost_source_native_20261113_v1/runtime/features/features.npz'
    axes = panel(bundle.parent/'baseline.csv')
    with np.load(bundle) as archive:
        for row in dedup['compared'][:3]:
            name = row['peer']
            other = (pd.DataFrame(archive[name.split(':',1)[1]],index=axes.index,columns=axes.columns)
                     if name.startswith('cached_Alpha158_model_input:') else panel(name)).reindex_like(raw)
            correlations = []
            for day in raw.index:
                common = [s for s in raw if pd.notna(raw.at[day,s]) and pd.notna(other.at[day,s])]
                if len(common)<30: continue
                x = [raw.at[day,s] for s in common]; y = [other.at[day,s] for s in common]
                a = fsum(x)/len(x); b = fsum(y)/len(y)
                xx = fsum((v-a)**2 for v in x); yy = fsum((v-b)**2 for v in y)
                if xx==0 or yy==0: continue
                corr = fsum((v-a)*(w-b) for v,w in zip(x,y))/sqrt(xx*yy)
                correlations.append(abs(corr)); corr_cells += len(x)
            error = abs(fsum(correlations)/len(correlations)-row['mean_abs_pearson'])
            assert error<1e-13; max_corr_error = max(max_corr_error,error)
    baseline_readback = read(paths['baseline_readback'])
    financial = baseline_readback['original14financial_files_exact']
    for path,h in financial.items(): assert sha(path)==h,path
    assert len(financial)==14
    artifact = read(out/'sdm_registration.json')['artifact']['id']
    with sqlite3.connect((out/'sdm/strategy_store.db').resolve().as_uri()+'?mode=ro',uri=True) as db:
        status = db.execute('SELECT status FROM artifacts WHERE id=?',(artifact,)).fetchone()[0]
        benches = db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]
    assert benches==0
    assert status == ('created' if result['conditional_account_admission'] else 'disabled')
    for path,h in {**frozen['files'],**frozen['input_hashes']}.items(): assert sha(path)==h,path
    save(HERE/'independent_verification.json',dict(stock_decisions=cells,admitted_input_cells=known,
        reasons=dict(reasons),source_daily_volume_values_checked=checked_volume_values,
        Decimal_mean_max_abs_error=max_mean_error,Decimal_factor_max_abs_error=max_factor_error,
        verified_nominal_price_labels=label_cells,max_label_error=max_label_error,
        IC_cells_checked=ic_cells,group_NAV_cells_checked=group_cells,max_IC_error=max_ic,max_group_NAV_error=max_nav,
        diagnostics=diagnostics,scalar_peer_correlation_cells=corr_cells,max_peer_correlation_error=max_corr_error,
        actual_SQLite_status=status,actual_bench_rows=benches,original_financial_files_exact=14,
        no_independent_funded_return_engine=True,account_CAGR=None,account_max_drawdown=None,
        independent_OOS=False,goal_complete=False,orders=0,services_changed=False))
    print('INDEPENDENT_EVENT_VOLUME_VERIFIED',cells,known,ic_cells,group_cells,flush=True)


if __name__ == '__main__':
    main()
