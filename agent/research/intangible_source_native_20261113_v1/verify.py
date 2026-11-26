"""Independent original-fact,share-unit,ratio,IC and group-NAV readback."""
from datetime import date
from decimal import Decimal
import math
from pathlib import Path
import sqlite3
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from common import HERE,ROOT,read,save,sha,payload_sha


def panel(path):return pd.read_csv(path,index_col=0,parse_dates=True,float_precision='round_trip')


def expected_rd(annual,facts,asof):
    now=pd.Timestamp(asof)
    if not annual or not annual.get('available_at'):return None
    known=pd.Timestamp(annual['available_at']);a=annual.get('annual_start');b=annual.get('period_end')
    if (known>now or now-known>pd.Timedelta(days=550) or annual.get('annual_start_conflict',True)
            or not a or not b or not 330<=(date.fromisoformat(b)-date.fromisoformat(a)).days+1<=400
            or b>str(now.date()) or annual.get('form') not in ['10-K','10-K/A']):return None
    rows=facts.get('facts',{}).get('us-gaap',{}).get('ResearchAndDevelopmentExpense',{}).get('units',{}).get('USD',[])
    values=[Decimal(str(r['val'])) for r in rows if r.get('accn')==annual['accession'] and r.get('form')==annual['form']
            and r.get('start')==a and r.get('end')==b and r.get('filed','9999')<=str(now.date())]
    if not values or len(set(values))!=1 or not all(v.is_finite() for v in values):return None
    if not math.isfinite(float(values[0])) or float(values[0])==0 and values[0]!=0:return None
    return values[0]


def expected_cap(row,symbol,now,quote):
    if (not row or row.get('lifecycle_exclusion') or row.get('market_proxy_unknown_reason')
            or row.get('symbols')!=[symbol] or pd.Timestamp(row['asof'])>now
            or pd.Timestamp(row['asof']).date()!=now.date()):return None
    s=row['reported_shares'];r=row['rolled_shares']
    if s.get('status')!='AVAILABLE_REPORTED_SHARES' or r.get('status')!='AVAILABLE_SPLIT_ROLLED_REPORTED_SHARES':return None
    if pd.Timestamp(s['available_at'])>pd.Timestamp(row['asof']) or not 0<=(now.date()-date.fromisoformat(s['observation_date'])).days<=183:return None
    if s.get('unit')!='shares' or s.get('tag')!='dei:EntityCommonStockSharesOutstanding':return None
    n=Decimal(s['value']);quantity=n;old=s['observation_date']
    if n<=0 or n!=int(n) or not s['report_date']<=old<=s['filed_date']:return None
    for event in r['events']:
        ratio=Decimal(event['ratio'])
        if event['symbol']!=symbol or event['kind']!='INTEGER_FORWARD_SPLIT_MODEL' or not old<event['session']<=str(now.date()) or ratio<2 or ratio!=int(ratio):return None
        quantity*=ratio;old=event['session']
    if quantity!=Decimal(r['value']) or not np.isfinite(quote) or Decimal(str(quote))!=Decimal(row['nominal_quote']):return None
    cap=quantity*Decimal(row['nominal_quote']);assert cap==Decimal(row['market_value_proxy'])
    for item in s['source_rows']:
        if (item.get('accn')!=s['accession'] or item.get('form')!=s['form'] or item.get('start') is not None
                or item.get('end')!=s['observation_date'] or Decimal(str(item['val']))!=n
                or item['filed']!=s['filed_date'] or item['filed']>str(now.date())):return None
    return cap if cap>0 and s['source_rows'] else None


def main():
    assert not (HERE/'evidence_manifest.json').exists()
    out=HERE/'runtime';assert read(out/'completion.json')['status']=='complete'
    frozen=read(HERE/'implementation_freeze.json');deps=read(out/'source_dependencies.json')
    for p,d in {**deps,**frozen['owner_hashes']}.items():assert sha(p)==d,p
    protocol=read(HERE/'protocol.json');paths={k:ROOT/v for k,v in protocol['inputs'].items()}
    baseline=panel(paths['baseline']);raw=panel(out/'raw_rd_market_proxy.csv');rd=panel(out/'annual_rd.csv');caps=panel(out/'reported_market_proxy.csv')
    nominal=panel(out/'nominal_decision_close.csv');legacy=read(paths['reported_proxy']);clocks=read(paths['snapshot_clocks'])
    states=ratio_checks=rd_source_rows=share_source_rows=0;known_rd=known_cap=0
    for file in sorted((out/'snapshots').glob('*.json')):
        issuer=read(file);cik=issuer['cik'];source=read(paths['financial_source_root']/(cik+'.json'))
        facts=read(next(p for p in source['sources'] if p.endswith('/companyfacts.json')))
        share_facts=facts.get('facts',{}).get('dei',{}).get('EntityCommonStockSharesOutstanding',{}).get('units',{}).get('shares',[])
        share_hashes={payload_sha(r) for r in share_facts}
        for record in issuer['states']:
            day=pd.Timestamp(record['decision']);symbol=record['symbol'];now=pd.Timestamp(clocks[record['decision']]['asof'])
            selected=source['states'].get(record['decision'],{})
            assert selected==record['selected_state']
            annual=source['annual_records'].get(selected.get('accession')) if selected.get('status')=='DISCLOSURE_CHECKED_NOT_SECURITY_ADMITTED' else None
            value=expected_rd(annual,facts,now);proof=issuer['rd_proofs'][record['rd_proof_sha256']]
            assert payload_sha(proof)==record['rd_proof_sha256']
            assert (value is None)==(proof['status']!='KNOWN_REPORTED_RND')
            if value is None:assert pd.isna(rd.at[day,symbol])
            else:
                assert value==Decimal(proof['value']) and rd.at[day,symbol]==float(value)
                originals=facts['facts']['us-gaap']['ResearchAndDevelopmentExpense']['units']['USD']
                for r in proof['source_rows']:
                    original={k:v for k,v in r.items() if k not in ['unit','tag']}
                    assert original in originals and r['accn']==annual['accession'] and r['start']==annual['annual_start'] and r['end']==annual['period_end']
                    assert r['filed']<=str(now.date());rd_source_rows+=1
                known_rd+=1
            row=legacy.get(record['decision'],{}).get(cik)
            assert payload_sha(row)==record['market_proxy_source_sha256']
            cap=expected_cap(row,symbol[:-3],now,nominal.at[day,symbol])
            stored=record['market_proxy']
            assert (cap is None)==(stored['status']!='KNOWN_REPORTED_MARKET_PROXY')
            if cap is None:assert pd.isna(caps.at[day,symbol])
            else:
                assert Decimal(stored['value'])==cap and caps.at[day,symbol]==float(cap)
                for r in row['reported_shares']['source_rows']:
                    assert payload_sha(r) in share_hashes and r['filed']<=str(now.date());share_source_rows+=1
                known_cap+=1
            expected=float(value/cap) if value is not None and cap is not None and pd.notna(baseline.at[day,symbol]) else None
            actual=raw.at[day,symbol]
            if expected is None:assert pd.isna(actual)
            else:assert abs(actual-expected)<=max(1e-18,abs(expected)*1e-12);ratio_checks+=1
            states+=1
    ic_rows=nav_cells=0;max_ic=max_nav=0.
    for split in ['all','first_half','second_half']:
        folder=out/'diagnostics'/split
        f=pd.read_csv(folder/'factor.csv',index_col=0,parse_dates=True);r=pd.read_csv(folder/'returns.csv',index_col=0,parse_dates=True)
        observed=pd.read_csv(folder/'analysis/ic_series.csv',index_col=0,parse_dates=True)
        nav=pd.read_csv(folder/'analysis/group_equity.csv',index_col=0,parse_dates=True);levels=np.ones(5)
        for day in f.index:
            shared=[s for s in f if np.isfinite(f.at[day,s]) and np.isfinite(r.at[day,s])]
            corr=spearmanr([f.at[day,s] for s in shared],[r.at[day,s] for s in shared]).statistic
            error=abs(corr-float(observed.loc[day].iloc[0]));assert error<1e-12;max_ic=max(max_ic,error);ic_rows+=1
            ordered=sorted(shared,key=lambda s:f.at[day,s]);groups=[[] for _ in range(5)]
            for rank,symbol in enumerate(ordered,1):groups[min(4,max(0,(5*(rank-1)-1)//(len(shared)-1)))].append(symbol)
            returns=np.array([sum(float(r.at[day,s]) for s in g)/len(g) for g in groups]);levels*=1+returns
            error=float(np.max(np.abs(levels-nav.loc[day].to_numpy())));assert error<1e-12;max_nav=max(max_nav,error);nav_cells+=5
    artifact=read(out/'sdm_registration.json')['artifact']['id']
    with sqlite3.connect((out/'sdm/strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
        assert db.execute('SELECT status FROM artifacts WHERE id=?',(artifact,)).fetchone()[0]=='disabled'
        assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==0
    assert states==20790 and ratio_checks==read(HERE/'input_verification.json')['eligible_finite_factor_cells']
    for p,d in {**deps,**frozen['owner_hashes']}.items():assert sha(p)==d,p
    save(HERE/'independent_verification.json',dict(issuer_security_month_states_checked=states,known_rd_fields_checked=known_rd,
        known_market_proxy_fields_checked=known_cap,exact_original_RD_fact_rows=rd_source_rows,
        exact_original_DEI_share_fact_rows=share_source_rows,eligible_factor_ratios_checked=ratio_checks,
        native_ic_rows_checked=ic_rows,group_nav_points_checked=nav_cells,max_IC_error=max_ic,max_group_NAV_error=max_nav,
        strict_quote_binding_unknowns_preserved=True,native_SDM_record_disabled=True,actual_account_benches=0,
        exact_current_market_equity_certified=False,independent_OOS=False,goal_complete=False))
    print('VERIFIED',states,'states;',ratio_checks,'ratios;',rd_source_rows,'RDfacts;',share_source_rows,'sharefacts;',ic_rows,'IC;',nav_cells,'groupNAV;0benches')


if __name__=='__main__':main()
