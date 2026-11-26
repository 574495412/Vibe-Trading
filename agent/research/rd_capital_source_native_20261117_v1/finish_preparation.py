"""Finish from verified native cached snapshots, retaining one real clock loss."""
from collections import Counter
import pandas as pd
import numpy as np
from common import HERE,read,save,sha,panel
from backtest.loaders.annual_rd_capital_inputs import rd_capital_calendar_lags
from src.factors.registry import Registry


def main():
    out=HERE/'runtime_v2';assert not(out/'raw.csv').exists()
    for path,digest in read(HERE/'completion_freeze.json')['files'].items():assert sha(path)==digest,path
    p=read(HERE/'protocol.json');base=panel(p['inputs']['baseline']['path']);dates=base.index
    keys=['rd'+('_lag'+str(lag)+'m'if lag else '')for lag in [0,12,24,36,48]]+['assets','market_proxy']
    fields={'fund:rdcap_'+key:base*np.nan for key in keys}
    status=Counter();reasons=Counter();changed=[];future_rows=future_issuers=0
    files=sorted((out/'issuers').glob('*.json'));assert len(files)==495
    for path in files:
        issuer=read(path);symbol=issuer['symbol'];prior=read(HERE/'runtime/issuers'/path.name)
        # Both failed attempts had identical annual snapshots; only the new
        # close-time component reconstruction changes the market-proxy records.
        assert issuer['states']==prior['states']and issuer['proofs']==prior['proofs']
        history=[];labels=[]
        for state in issuer['states']:
            proof=issuer['proofs'][state['proof_sha256']]
            history.append(dict(rd=proof['rd'],assets=proof['assets']));labels.append(pd.Timestamp(state['date']))
            status[proof['status']+':'+proof['reason']]+=1
        assert len(history)==90
        snapshots=pd.DataFrame(history,index=pd.DatetimeIndex(labels))
        lagged=rd_capital_calendar_lags(snapshots,dates)
        for key in keys[:-1]:fields['fund:rdcap_'+key][symbol]=pd.to_numeric(lagged[key])
        for state in issuer['market_proxy_states']:
            result=state['admitted'];reasons[result['reason']]+=1
            if result['status']=='KNOWN_REPORTED_MARKET_PROXY':fields['fund:rdcap_market_proxy'].at[pd.Timestamp(state['decision']),symbol]=float(result['value'])
        future_rows+=issuer['actual_future_fact_rows'];future_issuers+=issuer['actual_future_fact_rows']>0
    cap=fields['fund:rdcap_market_proxy'];prior_cap=panel(p['inputs']['prior_cap']['path'])
    assert not(cap.notna()&prior_cap.isna()).any().any()
    assert cap.where(cap.notna()).equals(prior_cap.where(cap.notna()))
    lost=prior_cap.notna()&cap.isna()
    for day in dates:
        for symbol in base.columns[lost.loc[day]]:changed.append(dict(symbol=symbol,decision=str(day.date()),reason='selected_shares_not_available_at_close'))
    assert changed==[dict(symbol='MLM.US',decision='2025-04-30',reason='selected_shares_not_available_at_close')]
    save(HERE/'proxy_clock_actual_difference.json',dict(prior_known_cells=int(prior_cap.notna().sum().sum()),
        close_known_cells=int(cap.notna().sum().sum()),known_values_exact=True,unknown_losses=changed,
        parity_assumption_rejected=True,late_share_fact_not_used=True,financial_rules_unchanged=True))
    for key,values in fields.items():values.to_csv(out/(key.removeprefix('fund:')+'.csv'))
    registry=Registry();raw=registry.compute(p['factor_id'],fields).where(base.notna())
    raw.to_csv(out/'raw.csv');base.where(raw.notna()).to_csv(out/'matched_baseline.csv')
    save(out/'registry_metadata.json',registry.get(p['factor_id']).meta)
    probes=[]
    for stop in [dates[6],dates[20],dates[34]]:
        changed={k:v.copy()for k,v in fields.items()}
        for value in changed.values():value.loc[value.index>stop]*=13
        perturb=registry.compute(p['factor_id'],changed).where(base.notna()).loc[:stop]
        truncated=registry.compute(p['factor_id'],{k:v.loc[:stop]for k,v in fields.items()}).where(base.loc[:stop].notna())
        pd.testing.assert_frame_equal(raw.loc[:stop],perturb,check_exact=True)
        pd.testing.assert_frame_equal(perturb,truncated,check_exact=True)
        probes.append(dict(cutoff=str(stop.date()),raw_cells_each_comparison=perturb.size))
    save(out/'Registry_causal_probes.json',probes)
    all_known=sum(values.notna().astype(int)for key,values in fields.items()if key.removeprefix('fund:rdcap_')in keys[:5]).eq(5)
    save(HERE/'input_verification_v3.json',dict(issuers=495,annual_months=90,stock_month_snapshots=44550,
        formation_factor_cells=20790,snapshot_status_counts=dict(status),proxy_reasons=dict(reasons),
        five_rd_known_cells=int(all_known.sum().sum()),raw_finite_cells=int(raw.notna().sum().sum()),
        minimum_raw_stocks=int(raw.notna().sum(axis=1).min()),maximum_raw_stocks=int(raw.notna().sum(axis=1).max()),
        actual_future_probe_issuers=495,issuers_with_actual_future_rows=future_issuers,actual_future_fact_rows_changed=future_rows,
        native_Registry_calls=7,small_size_before_RD_and_baseline_masks=True,source_missing_zero_convention_not_reproduced=True,
        original_annual_snapshots_exact=True,late_MLM_share_proxy_unknown=True,new_market_SEC_dividend_action_requests=0,goal_complete=False))
    print('PREPARED_RDCAP',int(raw.notna().sum().sum()),int(raw.notna().sum(axis=1).min()),int(raw.notna().sum(axis=1).max()),flush=True)


if __name__=='__main__':main()
