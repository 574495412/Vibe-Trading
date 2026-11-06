"""Prepare frozen inputs for native tools; no account simulation or returns engine."""
from pathlib import Path
from fractions import Fraction
import hashlib
import json
import sys
import numpy as np
import pandas as pd
import exchange_calendars as xcals
from pandas.tseries.holiday import USFederalHolidayCalendar

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
R=HERE.parent
sys.path.insert(0,str(ROOT/'agent'))

def save(path,x):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(x,indent=2,ensure_ascii=False,allow_nan=False)+'\n')

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def prepare():
    out=HERE/'inputs_v2';out.mkdir(exist_ok=False)
    inputs={}
    def read(path):
        p=R/path;inputs[str(p)]=sha(p);return json.loads(p.read_text())
    prior=read('earnings_factor_rd_20261106_v1/protocol.json')
    decisions=read('earnings_factor_rd_20261106_v1/formation/decisions.json')
    dividends=read('cash_yield_combinations_20261105_v1/dividend_inputs.json')
    fmc=read('earnings_factor_rd_20261106_v1/capture/FMC_dividends_parsed.json')
    etf=read('factor_etf_combinations_20261105_v1/data.json')
    splits=read('broad_price_units_20261105_v1/normalization_plan.json')
    lifecycle=read('broad_security_lifecycle_20261105_v1/lifecycle_events.json')
    distributions=read('cash_yield_combinations_20261105_v1/distribution_screen_amendment_v3.json')
    children=read('cash_yield_combinations_20261105_v1/distribution_child_quotes_v3.json')
    names=['EQ','EQ_M12','M12_common','equal_common','SPY','QUAL','MTUM','quality_momentum']
    source=R/'broad_price_units_20261105_v1/nominal_price_candidates.parquet';inputs[str(source)]=sha(source)
    raw=pd.read_parquet(source)
    source=R/'broad_price_units_20261105_v1/release_subset.parquet';inputs[str(source)]=sha(source)
    published=pd.read_parquet(source)
    events=[]
    for s,entry in dividends['symbols'].items():
        if s in etf['dividends']:continue
        for row in entry['rows']:
            if '2023-01-03'<=row['ex_date']<='2026-09-30':
                events.append({'symbol':s+'.US','date':row['ex_date'],'kind':'dividend','amount':float(row['amount']),
                               'pay_date':row.get('pay_date'),'source':row.get('source_path') or 'dividend_inputs.json'})
    # FMC was completed in the prior sealed phase; replace, never duplicate.
    events=[e for e in events if e['symbol']!='FMC.US']
    for s,rows in {**{s:list(rows.values()) for s,rows in etf['dividends'].items()},'FMC':fmc['rows']}.items():
        for row in rows:
            if '2023-01-03'<=row['ex_date']<='2026-09-30':
                events.append({'symbol':s+'.US','date':row['ex_date'],'kind':'dividend','amount':float(row['amount']),
                               'pay_date':row.get('pay_date'),'source':'factor_etf_combinations_20261105_v1/data.json' if s!='FMC' else 'FMC_dividends_parsed.json'})
    for s,rows in splits['adjustment_histories_as_published'].items():
        for row in rows:
            if '2023-01-03'<=row['date']<='2026-09-30':
                events.append({'symbol':s+'.US','date':row['date'],'priority':0,'kind':'split',
                               'ratio':row['numerator']/row['denominator'],'source':row['source']})
    for e in distributions['events']:
        events.append({'symbol':e.get('parent',e.get('symbol'))+'.US','date':e['date'],'kind':'distribution',
                       'child':e['child']+'.US','ratio':float(e['ratio']),'source':e['source']})
    # Vendor price normalization is not a legal share multiplier. Preserve
    # unresolved actions as unsupported rather than manufacturing shares.
    from backtest.engines.corporate_action_inputs import resolve_vendor_split_events
    events, action_audit = resolve_vendor_split_events(events)
    save(out/'corporate_action_input_audit.json', action_audit)
    supported={'ATVI','JNPR','SEE','CTLT','HES','CMA','WRK'}
    # Exact events already modeled by the frozen prior protocol. Other identity
    # transitions remain explicitly unsupported; no favorable replacement terms.
    for e in lifecycle['events']:
        if e['effective_date']>'2026-09-30':continue
        if e['kind'] in {'EXISTING_SHARE_TICKER_CHANGE','HOLDING_COMPANY_SUCCESSION'}:continue
        effective_session=(e.get('halt') or {}).get('date') or e['effective_date']
        event={'symbol':e['symbol']+'.US','date':effective_session,'legal_date':e['effective_date'],'kind':'unsupported',
               'source':'broad_security_lifecycle_20261105_v1/lifecycle_events.json','reason':e['kind']}
        if e['symbol'] in supported:
            event['kind']='merger';c=e['consideration'];event['amount']=float(c.get('fixed_cash_usd_per_share') or 0)
            if c.get('stock'):
                event.update(child=c['stock']['symbol_at_event']+'.US',ratio=float(c['stock']['shares_per_old_share']))
        events.append(event)
    keys=[(e['symbol'],e['date'],e['kind'],e.get('amount'),e.get('pay_date')) for e in events]
    if len(keys)!=len(set(keys)):raise ValueError('duplicate action input')
    prices={}
    for s,g in raw.groupby('historical_symbol',sort=True):
        g=g[(g.date>='2022-12-30')&(g.date<='2026-09-30')]
        if g.empty:continue
        if g.error.notna().any():raise ValueError('unresolved nominal-price unit '+s)
        df=g.set_index(pd.to_datetime(g.date))[[f'nominal_candidate_{c}' for c in ['open','high','low','close']]].astype(float)
        df.columns=['open','high','low','close'];df['volume']=0.0
        # Volume is not used by this native cash model; do not invent capacity.
        prices[s]=df
    for s,rows in {**children['quotes'],**etf['prices']}.items():
        df=pd.DataFrame.from_dict(rows,orient='index').astype(float);df.index=pd.to_datetime(df.index)
        df=df.sort_index().loc['2022-12-30':'2026-09-30']
        if s not in prices or s in etf['prices']:prices[s]=df
    calendar=xcals.get_calendar('XNYS',start='2022-01-01',end='2027-01-31').schedule
    sessions=calendar.loc['2022-12-30':'2026-09-30'].index
    settle=calendar.loc['2023-01-01':'2026-10-31'].index.difference(USFederalHolidayCalendar().holidays('2023-01-01','2026-10-31'))
    selection={name:sorted({s for d in decisions.values() for s,w in d['allocations'][name]['weights'].items() if float(w)>0}) for name in names}
    needed=set().union(*map(set,selection.values()))|{'SPY'}
    needed|={e['child'][:-3] for e in events if e.get('child') and e['symbol'][:-3] in needed}
    manifest=[]
    for s in sorted(needed):
        if s not in prices:raise ValueError('missing symbol input '+s)
        df=prices[s].copy();assert df.index.is_unique
        for name in names:
            weights=pd.Series({pd.Timestamp(day):float(d['allocations'][name]['weights'].get(s,0)) for day,d in decisions.items()})
            # Frozen decisions become observable on their asof row; native
            # _align applies the one-session execution lag.
            df['weight_'+name]=weights.reindex(sessions).ffill().fillna(0).reindex(df.index).fillna(0)
        df.index.name='date';path=out/'prices'/f'{s}.US.csv';path.parent.mkdir(exist_ok=True);df.to_csv(path)
        manifest.append({'symbol':s+'.US','path':str(path),'sha256':sha(path)})
    # Native registry recomputes both sector ranks from frozen raw PIT scores.
    from src.factors.registry import Registry
    from src.tools.factor_analysis_tool import FactorAnalysisTool
    members=prior['issuer_members'];cols=sorted(members);dates=pd.to_datetime(list(decisions))
    panel={key:pd.DataFrame(index=dates,columns=cols,dtype=float) for key in ['fund:earnings_quality','fund:momentum_12_1']}
    panel['sector']=pd.DataFrame(index=dates,columns=cols,dtype=object)
    for day,d in decisions.items():
        for cik in d['common']:
            row=d['issuer_states'][cik]
            assert pd.Timestamp(row['available_at'])<=pd.Timestamp(d['asof'])
            panel['fund:earnings_quality'].loc[day,cik]=float(row['EQ'])
            panel['fund:momentum_12_1'].loc[day,cik]=float(row['M12'])
            panel['sector'].loc[day,cik]=row['sector']
    reg=Registry();factors={}
    for name,fid in [('EQ','core_earnings_common_rank'),('M12','core_momentum_common_rank')]:
        factors[name]=reg.compute(fid,panel)
        for day,d in decisions.items():
            for cik,value in d['ranks'][name].items():
                assert abs(factors[name].loc[day,cik]-float(Fraction(value)))<1e-12
    factors['EQ_M12']=(factors['EQ']+factors['M12'])/2
    # Gross future labels use publisher adjusted close, not executable account
    # cash. Exclude any issuer-period spanning a material non-dividend action,
    # retaining the missingness inventory instead of imputing a favorable exit.
    label=pd.DataFrame(index=dates,columns=cols,dtype=float);missing=[]
    pub={str(s):g.set_index(pd.to_datetime(g.date)).sort_index() for s,g in published.groupby('ticker')}
    historical_label=raw.groupby('historical_symbol').package_label.first().to_dict()
    date_list=list(decisions)
    for i,day in enumerate(date_list):
        end=date_list[i+1] if i+1<len(date_list) else '2026-09-30'
        for cik in decisions[day]['common']:
            returns=[];reason=None
            for s in members[cik]:
                if any(e['symbol']==s+'.US' and day<e['date']<=end and e['kind'] not in {'dividend','split'} for e in events):
                    reason='material_action_label_unknown';break
                g=pub.get(historical_label.get(s,s))
                if g is None or pd.Timestamp(day) not in g.index or pd.Timestamp(end) not in g.index:
                    reason='missing_endpoint';break
                a,b=float(g.loc[day,'adj_close']),float(g.loc[end,'adj_close'])
                if not np.isfinite(a+b) or min(a,b)<=0:reason='invalid_endpoint';break
                returns.append(b/a-1)
            if reason:missing.append({'asof':day,'issuer':cik,'reason':reason})
            else:label.loc[day,cik]=np.mean(returns)
    fdir=out/'factors';fdir.mkdir();label.to_csv(fdir/'future_returns.csv')
    results={}
    for name,frame in factors.items():
        frame.to_csv(fdir/f'{name}.csv')
        results[name]=json.loads(FactorAnalysisTool().execute(factor_csv=str(fdir/f'{name}.csv'),return_csv=str(fdir/'future_returns.csv'),output_dir=str(HERE/'runs'/'factor'/name),n_groups=5))
        if results[name]['status']!='ok':raise ValueError(results[name])
    save(HERE/'factor_results.json',{'results':results,'native_registry_rank_parity':True,'matched_rank_cells':sum(len(d['common'])*2 for d in decisions.values()),'label_valid_cells':int(label.notna().sum().sum()),'label_missing':missing,'label_contract':'Gross adjusted-close next-month returns; issuer equal share-class average; material-action periods unknown. Diagnostic only, not executable account wealth.','independent_oos':False})
    protocol={'version':'native_factor_migration_v1','start':'2023-01-03','end':'2026-09-30','warmup_start':'2022-12-30','initial_cash':10000,'names':names,'costs':prior['costs'],'claim_assumptions':['gross','zero'],'frozen_decisions_sha256':inputs[str(R/'earnings_factor_rd_20261106_v1/formation/decisions.json')],'inputs':inputs,'price_manifest':manifest,'selection':selection,'events':events,'settlement_dates':[str(d.date()) for d in settle],'rebalance_dates':[d['execution_session'] for d in decisions.values()], 'calendar_version':xcals.__version__,'settlement_rule_source':'https://www.sec.gov/newsroom/press-releases/2024-62','native_contract_differences':['Native opening NAV sizes targets; frozen old simulator used prior-close NAV.','Native terminal liquidation includes cost; old accounts used closing marks.','No capacity participation constraint implemented; nominal source volume not used.','Native compressed-position trade attribution across corporate actions is diagnostic only; NAV plus action journal is authoritative.'],'assumptions':['Date-only payments and settlement release next session after stated day.','Gross dividends before withholding; no cash interest or tax model.','Successor/spinoff delivery assumed by effective session; delivered increment liquidated next opening.','Fractional split cash-in-lieu modeled at effective-day slipped open with per-fill fee.','Fixed cash merger claims never spendable without payment evidence; gross/zero valuation cases.'],'promotion_eligible':False}
    save(HERE/'protocol.json',protocol)
    print(json.dumps({'factor_results':results,'native_inputs':len(manifest),'events':len(events),'selections':{k:len(v) for k,v in selection.items()}},ensure_ascii=False))

if __name__=='__main__':prepare()
