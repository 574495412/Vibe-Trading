"""Independent source-price OLS, actual label horizon, IC/group and store audit.

No native input or regression helper is imported; this script is reconciliation
only and cannot create primary research exposures or account returns.
"""
from pathlib import Path
from math import log,fsum
from collections import Counter
import hashlib,json,sqlite3
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
import exchange_calendars as xcals

HERE=Path(__file__).resolve().parent
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def panel(p):return pd.read_csv(p,index_col=0,parse_dates=True,float_precision='round_trip')
def save(n,v):(HERE/n).write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n')

def main():
    assert not (HERE/'independent_verification.json').exists()
    protocol=read(HERE/'protocol.json');freeze=read(HERE/'implementation_freeze.json');out=HERE/'runtime'
    dependencies={**freeze['owner_hashes'],**freeze['input_hashes']}
    for p,h in dependencies.items():assert sha(p)==h,p
    parent=Path(protocol['inputs']['raw_policy_seal']['path']);parent_manifest=read(parent)
    for p,h in parent_manifest['files'].items():assert sha(p)==h,p
    paths={k:Path(v['path'])for k,v in protocol['inputs'].items()}
    policy=pd.read_parquet(paths['raw_policy']);events=policy[policy.event_kind.eq('Monetary Events')&policy.instrument.eq('ED4')].sort_values('event_at').reset_index(drop=True)
    close=panel(paths['price']);blocked=panel(paths['blocked']).astype(bool);market=panel(paths['market']).close.reindex(close.index)
    baseline=panel(paths['baseline']);raw=panel(out/'raw_policy_beta_continuation.csv');native_response=panel(out/'event_responses.csv')
    # Event response index is a string identity, not a date; retain exact IDs.
    native_response=pd.read_csv(out/'event_responses.csv',index_col=0,float_precision='round_trip')
    observed={k:panel(out/(k+'.csv'))for k in ['beta','intercept','n','shock_sumsq','latest_shock']}
    records=read(out/'event_records.json');histories=read(out/'history.json')
    cal=xcals.get_calendar('XNYS',start=close.index[0]-pd.Timedelta(days=7),end=close.index[-1]+pd.Timedelta(days=7))
    values={};completions={};response_cells=0;response_error=0.
    for k,event in events.iterrows():
        day=event.event_at.tz_convert('America/New_York').tz_localize(None).normalize();record=records[k]
        assert record['event_id']==event.event_id and record['event_at']==event.event_at.isoformat()
        data={s:np.nan for s in close};where=close.index.get_indexer([day])[0]
        if where>0:
            previous=close.index[where-1];b=[market.at[d]for d in [previous,day]]
            for symbol in close:
                p=[close.at[d,symbol]for d in [previous,day]]
                if all(np.isfinite(x)and x>0 for x in p+b)and not blocked.loc[[previous,day],symbol].any():
                    data[symbol]=log(p[1]/p[0])-log(b[1]/b[0])
            completions[event.event_id]=max(cal.session_close(day),event.modeled_available_at)
            assert record['previous_session']==str(previous.date())
            assert pd.Timestamp(record['response_complete_at'])==completions[event.event_id]
        else:assert record['response_complete_at']is None
        expected=np.array(list(data.values()));actual=native_response.loc[event.event_id].to_numpy()
        np.testing.assert_allclose(actual,expected,atol=1e-14,rtol=1e-14,equal_nan=True)
        assert record['valid_stocks']==int(np.isfinite(expected).sum())
        finite=np.isfinite(expected)
        if finite.any():response_error=max(response_error,float(np.max(np.abs(expected[finite]-actual[finite]))))
        response_cells+=len(close.columns);values[event.event_id]=data
    coef_cells=0;score_cells=0;coefficient_error=0.;score_error=0.;windows=0
    for day,history in zip(baseline.index,histories):
        cutoff=cal.session_close(day);eligible=events[events.modeled_available_at.le(cutoff)];latest=eligible.iloc[-1]
        assert history['latest_event_id']==latest.event_id
        pos=latest.name;selected=events.iloc[max(0,pos-40):pos]
        assert history['fixed_source_window_ids']==selected.event_id.tolist()
        ids=[r.event_id for r in selected.itertuples(index=False)if r.event_id in completions and completions[r.event_id]<latest.event_at and r.modeled_available_at<latest.event_at]
        assert ids==history['training_event_ids']and latest.event_id not in ids
        estimated={};windows+=1
        for symbol in close:
            joint=[r for r in selected.itertuples(index=False)if r.event_id in ids and r.value_known and np.isfinite(r.value)and np.isfinite(values[r.event_id][symbol])]
            xs=np.array([r.value for r in joint]);ys=np.array([values[r.event_id][symbol]for r in joint])
            assert observed['n'].at[day,symbol]==len(joint)
            sxx=fsum((x-fsum(xs)/len(xs))**2 for x in xs)if len(xs) else 0.
            assert abs(observed['shock_sumsq'].at[day,symbol]-sxx)<1e-11
            if len(joint)<24 or sxx<=1e-12:
                assert pd.isna(observed['beta'].at[day,symbol])and pd.isna(observed['intercept'].at[day,symbol]);estimated[symbol]=np.nan
            else:
                coefficient=np.linalg.lstsq(np.column_stack([np.ones(len(xs)),xs]),ys,rcond=None)[0]
                actual=np.array([observed['intercept'].at[day,symbol],observed['beta'].at[day,symbol]])
                np.testing.assert_allclose(actual,coefficient,atol=1e-11,rtol=1e-11)
                coefficient_error=max(coefficient_error,float(np.max(np.abs(actual-coefficient))))
                estimated[symbol]=coefficient[1];coef_cells+=2
            assert observed['latest_shock'].at[day,symbol]==latest.value
        admitted=[s for s in close if np.isfinite(estimated[s])and np.isfinite(baseline.at[day,s])]
        # Independent scalar rank formula, including ties; no Registry call.
        for symbol in close:
            if symbol not in admitted:assert pd.isna(raw.at[day,symbol]);continue
            b=estimated[symbol];less=sum(estimated[s]<b for s in admitted);equal=sum(estimated[s]==b for s in admitted)
            expected=((less+(equal+1)/2)/len(admitted)-.5)*latest.value
            error=abs(raw.at[day,symbol]-expected);assert error<1e-10
            score_error=max(score_error,error);score_cells+=1

    # Inspect the frozen input, not the protocol's mistaken prose description.
    labels=panel(paths['labels']).reindex(index=baseline.index,columns=baseline.columns)
    monthly_ends=[];counts=[];difference21=0;mask_differences21=0
    for day in baseline.index:
        end=close.index[close.index.to_period('M')==day.to_period('M')+1][-1]
        span=close.loc[day:end];known=np.isfinite(span).all()&span.gt(0).all()&~blocked.loc[day:end].iloc[1:].any()&baseline.loc[day].notna()
        expected=(close.loc[end]/close.loc[day]-1).where(known)
        np.testing.assert_allclose(labels.loc[day],expected,atol=1e-12,rtol=1e-12,equal_nan=True)
        location=close.index.get_loc(day);span21=close.iloc[location:location+22]
        valid21=np.isfinite(span21).all()&span21.gt(0).all()&~blocked.loc[span21.index].iloc[1:].any()&baseline.loc[day].notna()
        fixed21=(span21.iloc[-1]/span21.iloc[0]-1).where(valid21)
        shared=expected.notna()&fixed21.notna()
        difference21+=int(((expected-fixed21).abs().gt(1e-12)&shared).sum())
        mask_differences21+=int(expected.notna().ne(fixed21.notna()).sum())
        counts.append(len(span)-1);monthly_ends.append(dict(decision=str(day.date()),label_end=str(end.date()),forward_sessions=len(span)-1))
    save('label_contract_discrepancy.json',dict(status='frozen_numeric_source_unchanged_description_corrected',
        original_protocol_text=protocol['label'],actual_frozen_source='Next actual XNYS monthend simple price return with all intervening prices valid and no crossed nonordinary event',
        source_before_result_frozen_SHA=protocol['inputs']['labels']['sha256'],source_current_SHA=sha(paths['labels']),
        full_evaluation_label_cells=int(labels.size),forward_session_min=min(counts),forward_session_max=max(counts),
        next_monthend_vs_fixed21_joint_value_differences=difference21,finite_mask_differences=mask_differences21,
        actual_endpoint_records=monthly_ends,numeric_inputs_changed=False,new_factor_analysis_calls=0,
        conclusion_scope='Negative result applies to actual frozen next-monthend labels,not an unperformed fixed21session prediction test',
        no_postresult_label_or_holding_change=True))
    ic_rows=group_points=0;ic_error=nav_error=0.
    for name in ['all','first_half','second_half']:
        folder=out/'diagnostics'/name
        f=pd.read_csv(folder/'factor.csv',index_col=0,parse_dates=True);r=pd.read_csv(folder/'returns.csv',index_col=0,parse_dates=True)
        observed_ic=pd.read_csv(folder/'analysis/ic_series.csv',index_col=0,parse_dates=True)
        observed_nav=pd.read_csv(folder/'analysis/group_equity.csv',index_col=0,parse_dates=True);growth=np.ones(5)
        for day in f.index:
            shared=[s for s in f if np.isfinite(f.at[day,s])and np.isfinite(r.at[day,s])]
            vals=[f.at[day,s]for s in shared]
            if np.ptp(vals)>0:
                expected=spearmanr(vals,[r.at[day,s]for s in shared]).statistic
                actual=observed_ic.loc[day].iloc[0];assert abs(actual-expected)<1e-12
                ic_error=max(ic_error,abs(actual-expected));ic_rows+=1
            else:assert day not in observed_ic.index
            ordered=sorted(shared,key=lambda s:f.at[day,s]);groups=[[]for _ in range(5)]
            for rank,symbol in enumerate(ordered,1):groups[min(4,max(0,(5*(rank-1)-1)//(len(shared)-1)))].append(symbol)
            growth*=1+np.array([fsum(r.at[day,s]for s in g)/len(g)for g in groups])
            error=float(np.max(np.abs(observed_nav.loc[day].to_numpy()-growth)));assert error<1e-12
            nav_error=max(nav_error,error);group_points+=5
    artifact=read(out/'registration.json')['artifact']['id']
    with sqlite3.connect((out/'sdm/strategy_store.db').as_uri()+'?mode=ro',uri=True)as db:
        assert db.execute('SELECT status FROM artifacts WHERE id=?',(artifact,)).fetchone()[0]=='disabled'
        assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==0
    for p,h in dependencies.items():assert sha(p)==h,p
    save('independent_verification.json',dict(status='verified_negative_next_monthend_candidate',source_parent_seal_files_verified=len(parent_manifest['files']),
        native_event_windows_checked=len(events),independent_daily_response_cells=response_cells,maximum_response_error=response_error,
        independent_exposure_snapshots=windows,independent_OLS_coefficient_cells=coef_cells,maximum_coefficient_error=coefficient_error,
        independent_factor_score_cells=score_cells,maximum_score_error=score_error,actual_label_cells_checked=int(labels.size),
        label_contract_discrepancy_retained=True,actual_native_IC_rows_checked=ic_rows,actual_native_group_NAV_points_checked=group_points,
        maximum_IC_error=ic_error,maximum_group_NAV_error=nav_error,actual_disabled_SDM_record=True,actual_account_bench_rows=0,
        actual_new_factor_analysis_calls_in_verifier=0,independent_account_simulator=False,goal_complete=False))
    print('INDEPENDENTLY_VERIFIED',windows,'snapshots',coef_cells,'OLScoefficients',score_cells,'factorcells',ic_rows,'ICrows',group_points,'groupNAV')
if __name__=='__main__':main()
