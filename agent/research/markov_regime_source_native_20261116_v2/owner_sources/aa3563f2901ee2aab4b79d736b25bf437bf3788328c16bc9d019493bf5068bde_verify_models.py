"""Independent Hamilton recursion plus actual native future/prefix refits."""
from pathlib import Path
from datetime import datetime,timezone
import copy,hashlib,json,math
import numpy as np
import pandas as pd
from scipy.special import logsumexp
HERE=Path(__file__).resolve().parent
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def main():
    assert not(HERE/'independent_model_verification.json').exists()
    p=read(HERE/'protocol.json');frozen=read(HERE/'implementation_freeze.json')
    for group in ['owner_hashes','input_hashes']:
        for name,h in frozen[group].items():assert sha(name)==h,name
    source=read(p['raw_source']['path']);z=source['chart']['result'][0];q=z['indicators']['quote'][0]['close'];a=z['indicators']['adjclose'][0]['adjclose']
    close=pd.read_csv(HERE/'native_spy_adjusted.csv',index_col=0,parse_dates=True,float_precision='round_trip').close
    source_values={pd.Timestamp(t,unit='s',tz='UTC').tz_convert('America/New_York').tz_localize(None).normalize():float(x)*(float(y)/float(x))for t,x,y in zip(z['timestamp'],q,a)if pd.Timestamp(t,unit='s',tz='UTC').tz_convert('America/New_York').tz_localize(None).normalize()<=close.index[-1]}
    assert close.index.equals(pd.DatetimeIndex(source_values))
    for day,v in source_values.items():assert close.at[day]==v,(day,close.at[day],v)
    records=read(HERE/'native_model_records.json');known=[r for r in records if r['known']]
    if p.get('technical_resume'):
        previous=Path(p['technical_resume']['previous_study'])
        assert sha(previous/'evidence_manifest.json')==p['technical_resume']['previous_manifest_sha256']
        old=[r for r in read(previous/'native_model_records.json')if r['known']]
        assert len(old)==2
        by_day={r['execution']:r for r in known}
        for row in old:
            current=by_day[row['execution']]
            assert current['parameters']==row['parameters'] and current['filtered_last']==row['filtered_last'] and current['risk_on']==row['risk_on']
    maximum=llerror=0.;states={};observations=0
    for i,r in enumerate(known):
        end=pd.Timestamp(r['source_session']);window=close.loc[:end].iloc[-756:]
        assert len(window)==756 and str(window.index[0].date())==r['window_start'] and str(end.date())==r['window_end']
        y=window.to_numpy()[1:]/window.to_numpy()[:-1]-1
        par=r['parameters'];p00,p10=par['p[0->0]'],par['p[1->0]'];P=np.array([[p00,p10],[1-p00,1-p10]])
        probability=np.array([p10,1-p00])/(1-p00+p10);mu=np.array([par['const[0]'],par['const[1]']]);var=np.array([par['sigma2[0]'],par['sigma2[1]']]);ll=0.
        assert 0<var[0]<var[1] and r['converged']
        for value in y:
            prediction=P@probability
            logw=np.log(prediction)-.5*(np.log(2*math.pi*var)+(value-mu)**2/var)
            normalization=float(logsumexp(logw));probability=np.exp(logw-normalization);ll+=normalization;observations+=1
        error=float(np.max(np.abs(probability-r['filtered_last'])));maximum=max(maximum,error);llerror=max(llerror,abs(ll-r['log_likelihood']))
        assert error<1e-9 and abs(ll-r['log_likelihood'])<1e-6,(r['execution'],error,ll-r['log_likelihood'])
        gate=bool(np.argmax(probability)==0);assert gate==r['risk_on']
        states[r['execution']]=dict(risk_on=gate,source_session=r['source_session'],filtered_probability=probability.tolist())
        if (i+1)%100==0:print('INDEPENDENT_HAMILTON_ENDPOINTS',i+1,flush=True)
    # Real reruns use a native source reader/model on future-mutated and clipped
    # original payloads. They verify causality, not a new model hypothesis.
    from backtest.loaders.markov_regime_inputs import markov_adjusted_spy_source,markov_regimes_at_open
    refits=[]
    for r in ([known[0],known[len(known)//2],known[-1]]if known else []):
        end=pd.Timestamp(r['source_session']);day=pd.Timestamp(r['execution'])
        prefix=[]
        for mode in ['future_mutation','prefix_truncation']:
            changed=copy.deepcopy(source);result=changed['chart']['result'][0]
            dates=pd.to_datetime(result['timestamp'],unit='s',utc=True).tz_convert('America/New_York').tz_localize(None).normalize();positions=np.flatnonzero(dates<=end)
            for part in [result['indicators']['quote'][0],result['indicators']['adjclose'][0]]:
                for key,values in part.items():
                    if mode=='prefix_truncation':part[key]=[values[i]for i in positions]
                    else:
                        for i in np.flatnonzero(dates>end):values[i]=999999999999.
            if mode=='prefix_truncation':result['timestamp']=[result['timestamp'][i]for i in positions]
            native=markov_adjusted_spy_source(changed,source_sha256='f'*64,end_session=end)['close']
            pd.testing.assert_series_equal(native,close.loc[:end],check_exact=True)
            rerun=markov_regimes_at_open(native,pd.DatetimeIndex([day]))[0]
            assert rerun['parameters']==r['parameters'] and rerun['filtered_last']==r['filtered_last'] and rerun['risk_on']==r['risk_on']
            refits.append(dict(execution=r['execution'],mode=mode,exact=True))
    save(HERE/'independent_model_verification.json',dict(checked_at=datetime.now(timezone.utc).isoformat(),primary_daily_fit_attempts=len(records),known_model_endpoints_checked=len(known),unknown_models=len(records)-len(known),adjusted_source_rows_checked=len(close),independent_Hamilton_return_observations=observations,max_posterior_error=maximum,max_log_likelihood_error=llerror,risk_gate_by_execution=states,actual_additional_validation_refits=len(refits),validation_refits=refits,all877_admitted=len(known)==877,new_factor_analysis_calls=0,new_accounts=0,goal_complete=False))
    print('VERIFIED_MARKOV_ENDPOINTS',len(known),observations,maximum,llerror,flush=True)
if __name__=='__main__':main()
