"""Independent quote/proxy/characteristic and actual native diagnostic audit."""
from collections import Counter
from pathlib import Path
from decimal import Decimal
from math import log,fsum,isfinite
import sqlite3
import numpy as np
import pandas as pd
import yaml
from scipy.stats import spearmanr
from common import HERE,read,sha,save,panel
from source_reference import expected_cap


def main():
    assert not(HERE/'independent_verification.json').exists()
    p=read(HERE/'research_protocol.json');freeze=read(HERE/'implementation_freeze.json')
    for path,d in {**freeze['owner_hashes'],**freeze['input_hashes']}.items():assert sha(path)==d,path
    out=HERE/'runtime';baseline=panel(p['inputs']['baseline']);nominal=panel(out/'nominal_price.csv');caps=panel(out/'market_proxy.csv')
    originals=read(p['inputs']['reported_proxy']);clocks=read(p['inputs']['snapshot_clocks'])
    scores={n:panel(out/n/'raw.csv')for n in p['factors']};primary=read(HERE/'screen_results.json')
    pd.testing.assert_frame_equal(nominal,panel(p['inputs']['nominal']),check_exact=True)
    pd.testing.assert_frame_equal(caps,panel(p['inputs']['prior_admitted_proxy']),check_exact=True)
    prior=read(p['inputs']['parent_prepared'])['markets']['US'];quote_cells=0
    for source in yaml.safe_load(Path(prior['bridge']).read_text())['sources']:
        symbol=source['symbol']
        if symbol not in baseline:continue
        first=pd.read_csv(source['path'],nrows=0).columns[0]
        original=pd.read_csv(source['path'],usecols=[first,'close'],index_col=0,parse_dates=True,float_precision='round_trip').close
        for day in baseline.index:
            a=original.get(day,np.nan);b=nominal.at[day,symbol]
            assert (pd.isna(a)and pd.isna(b))or a==b,(symbol,day,a,b)
            quote_cells+=1
    assert quote_cells==20790
    states=read(out/'native_input_admissions.json');assert len(states)==20790
    finite=Counter();maximum=Counter();unknowns=Counter();proxy_values=0
    for state in states:
        day=state['decision'];date=pd.Timestamp(day);symbol=state['symbol'];quote=nominal.at[date,symbol]
        now=pd.Timestamp(clocks[day]['asof']);assert state['asof']==now.isoformat()or pd.Timestamp(state['asof'])==now
        cap=expected_cap(originals.get(day,{}).get(state['cik']),symbol[:-3],now,quote)
        accepted=state['admission'];known=cap is not None
        assert known==(accepted['status']=='KNOWN_REPORTED_MARKET_PROXY')
        if known:
            assert Decimal(accepted['value'])==cap and float(cap)==caps.at[date,symbol];proxy_values+=1
        else:assert pd.isna(caps.at[date,symbol]);unknowns[accepted['reason']]+=1
        eligible=pd.notna(baseline.at[date,symbol])
        for name,value in [('Size',cap),('Price',quote if np.isfinite(quote)and quote>0 else None)]:
            observed=scores[name].at[date,symbol]
            if not eligible or value is None:assert pd.isna(observed)
            else:
                expected=-log(float(value));error=abs(expected-observed);assert error<1e-12
                maximum[name]=max(maximum[name],error);finite[name]+=1
    native_ic_rows=native_nav_points=0;max_ic=max_nav=0.
    for name,screen in primary.items():
        assert finite[name]==int(scores[name].notna().sum().sum())
        for split in screen['summaries']:
            folder=out/name/'diagnostics'/split
            # Match the native CSV reader precisely for ties and serialized inputs.
            factor=pd.read_csv(folder/'factor.csv',index_col=0,parse_dates=True)
            labels=pd.read_csv(folder/'returns.csv',index_col=0,parse_dates=True)
            observed_ic=panel(folder/'analysis/ic_series.csv');observed_nav=panel(folder/'analysis/group_equity.csv');equity=np.ones(5)
            for day in factor.index:
                valid=[s for s in factor if isfinite(factor.at[day,s])and isfinite(labels.at[day,s])]
                correlation=spearmanr([factor.at[day,s]for s in valid],[labels.at[day,s]for s in valid]).statistic
                error=abs(float(observed_ic.loc[day].iloc[0])-correlation);assert error<1e-12
                max_ic=max(max_ic,error);native_ic_rows+=1
                ordered=sorted(valid,key=lambda s:factor.at[day,s]);groups=[[]for _ in range(5)]
                for rank,symbol in enumerate(ordered,1):groups[min(4,max(0,(5*(rank-1)-1)//(len(ordered)-1)))].append(symbol)
                equity*=1+np.array([fsum(float(labels.at[day,s])for s in group)/len(group)for group in groups])
                error=float(np.max(np.abs(equity-observed_nav.loc[day].to_numpy())));assert error<1e-12
                max_nav=max(max_nav,error);native_nav_points+=5
    assert native_ic_rows==28*sum(s['actual_FA_calls']for s in primary.values())and native_nav_points==5*native_ic_rows
    with sqlite3.connect((out/'sdm/strategy_store.db').as_uri()+'?mode=ro',uri=True)as db:
        rows=db.execute('SELECT id,status,decay_horizon FROM artifacts').fetchall()
        assert len(rows)==2 and db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==0
        for name,screen in primary.items():
            artifact=read(out/name/'sdm_registration.json')['artifact'];observed=next(row for row in rows if row[0]==artifact['id'])
            assert observed[2]==artifact['decay_horizon']==(252 if name=='Size'else 21)
            if not screen['conditional_account_admission']:assert observed[1]=='disabled'
    for path,d in {**freeze['owner_hashes'],**freeze['input_hashes']}.items():assert sha(path)==d,path
    save(HERE/'independent_verification.json',dict(stock_month_admission_states=len(states),raw_nominal_quote_cells=quote_cells,
        independent_known_market_proxy_values=proxy_values,proxy_unknown_reasons=dict(unknowns),
        independent_characteristic_values=dict(finite),max_formula_error=dict(maximum),native_IC_rows=native_ic_rows,
        native_group_NAV_points=native_nav_points,max_IC_error=max_ic,max_group_NAV_error=max_nav,
        actual_SQLite_artifacts=rows,actual_bench_rows=0,registration_decay_metadata_matches=True,
        no_independent_funded_engine=True,original_paper_replication=False,goal_complete=False))
    print('VERIFIED_SIZE_PRICE',quote_cells,dict(finite),native_ic_rows,native_nav_points,rows,flush=True)


if __name__=='__main__':main()
