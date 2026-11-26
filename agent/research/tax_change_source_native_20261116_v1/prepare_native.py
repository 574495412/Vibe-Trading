"""Native SEC tax/assets snapshots and Registry;no independent account engine."""
from collections import Counter
from copy import deepcopy
from datetime import datetime,timezone
import hashlib,json,shutil
from pathlib import Path

import numpy as np
import pandas as pd
import exchange_calendars as xcals

from common import HERE,ROOT,read,save,sha,panel
from backtest.loaders.sec_tax_change import (
    TAG,quarterly_tax_records,select_tax_snapshot,index_annual_asset_facts,
    selected_annual_assets_snapshot,calendar_tax_change_inputs,
)
from research.reported_shares_inputs_20261105_v1.build import filings
from src.factors.registry import Registry


def proof_key(proof):
    return hashlib.sha256(json.dumps(proof,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def main():
    assert not(HERE/'runtime').exists()
    p=read(HERE/'protocol.json')
    assert '45 passed'in(HERE/'tests.log').read_text()
    for record in p['input_hashes'].values():assert sha(record['path'])==record['sha256']
    for path,digest in read(HERE/'implementation_freeze.json')['files'].items():assert sha(path)==digest,path
    prior=HERE.parent/'book_equity_growth_native_20261116_v1'
    verified=0
    for path,digest in read(p['inputs']['annual_manifest'])['files'].items():
        if Path(path).is_relative_to(prior):assert sha(path)==digest,path;verified+=1
    out=HERE/'runtime';(out/'issuers').mkdir(parents=True)
    base=panel(p['inputs']['baseline']);dates=base.index;codes=base.columns
    calendar=xcals.get_calendar('XNYS',start='2022-03-01',end='2026-09-30')
    schedule=calendar.schedule.loc['2022-03-01':'2026-08-31'];ends=schedule.groupby(schedule.index.to_period('M')).tail(1)
    history=ends.index;assert len(history)==54 and len(dates)==42 and len(codes)==495
    taxes=pd.DataFrame(np.nan,index=history,columns=codes);assets=taxes.copy();periods=pd.DataFrame(None,index=history,columns=codes)
    members=read(p['inputs']['issuer_members'])['issuer_members'];sources={};counts=Counter();failures=[];probes=[];total_records=0;issuers=0
    cutoff=calendar.session_close(pd.Timestamp('2024-12-31'))
    for cik,symbols in sorted(members.items()):
        subset=[s+'.US'for s in symbols if s+'.US'in codes]
        if not subset:continue
        assert shutil.disk_usage(HERE).free>=p['storage']['minimum_free_bytes']
        root=HERE.parent/'broad_universe_source_audit_20261105_v1/sec_raw'/cik
        metadata=filings(root,sources)
        path=root/'companyfacts.json';receipt=read(path.with_name(path.name+'.receipt.json'))
        assert receipt['status']=='CAPTURED'and sha(path)==receipt['sha256'];sources[str(path)]=receipt['sha256']
        facts=read(path);assert str(facts['cik']).zfill(10)==cik
        gaap=facts.get('facts',{}).get('us-gaap',{})
        original_path=prior/'runtime/analysis/issuers'/(cik+'.json');annual=read(original_path)
        sources[str(original_path)]=sha(original_path)
        annuals={(r['symbol'],r['decision']):annual['proofs'][r['proof_sha256']]for r in annual['states']}
        try:records=quarterly_tax_records(metadata,gaap)
        except(ValueError,TypeError)as error:
            failures.append(dict(cik=cik,error=type(error).__name__+':'+str(error)));records=[]
        index=index_annual_asset_facts(facts);proofs={};states=[];total_records+=len(records)
        for day in history:
            asof=ends.at[day,'close'];tax=select_tax_snapshot(records,asof);key=proof_key(tax);proofs[key]=tax
            for symbol in subset:
                selected=annuals[(symbol,str(day.date()))]
                value=selected_annual_assets_snapshot(selected,index,asof=asof)
                akey=proof_key(value);proofs[akey]=value
                states.append(dict(symbol=symbol,decision=str(day.date()),asof=asof.isoformat(),tax_proof=key,assets_proof=akey))
                counts['tax:'+tax['status']]+=1;counts['assets:'+value['status']]+=1
                if tax.get('period_end'):periods.at[day,symbol]=tax['period_end']
                if tax.get('value')is not None:
                    number=float(tax['value'])
                    if np.isfinite(number):taxes.at[day,symbol]=number
                    else:counts['unrepresentable_tax']+=1
                if value.get('value')is not None:assets.at[day,symbol]=float(value['value'])
        # Real future facts and future original metadata cannot alter2024year-end.
        ids={m['accessionNumber']for m in metadata if m.get('acceptanceDateTime')and pd.Timestamp(m['acceptanceDateTime']).tzinfo is not None and pd.Timestamp(m['acceptanceDateTime'])>cutoff}
        changed={TAG:deepcopy(gaap.get(TAG,{}))};affected=0
        for rows in changed.get(TAG,{}).get('units',{}).values():
            for fact in rows:
                if fact.get('accn')in ids:fact['val']=10**30;affected+=1
        original_tax=select_tax_snapshot(records,cutoff)
        assert select_tax_snapshot(quarterly_tax_records(metadata,changed),cutoff)==original_tax
        assert select_tax_snapshot(quarterly_tax_records([m for m in metadata if m['accessionNumber']not in ids],gaap),cutoff)==original_tax
        selected=annuals[(subset[0],'2024-12-31')]
        old_assets=selected_annual_assets_snapshot(selected,index,asof=cutoff)
        changed_index=deepcopy(index);short_index={};asset_affected=0
        for identity,rows in changed_index.items():
            for row in rows:
                if row.get('filed')and pd.Timestamp(row['filed']).date()>cutoff.date():row['val']=10**30;asset_affected+=1
            short_index[identity]=[r for r in index[identity]if r.get('filed')and pd.Timestamp(r['filed']).date()<=cutoff.date()]
        assert selected_annual_assets_snapshot(selected,changed_index,asof=cutoff)==old_assets
        assert selected_annual_assets_snapshot(selected,short_index,asof=cutoff)==old_assets
        if affected or asset_affected:probes.append(dict(cik=cik,future_tax_rows=affected,future_assets_rows=asset_affected,prefix_exact=True))
        save(out/'issuers'/(cik+'.json'),dict(cik=cik,symbols=subset,records=records,states=states,proofs=proofs))
        issuers+=1
        if issuers%100==0:print('TAX_ISSUERS',issuers,dict(counts),flush=True)
    taxes.to_csv(out/'monthly_tax.csv');assets.to_csv(out/'monthly_assets.csv');periods.to_csv(out/'monthly_quarter_ends.csv')
    native=calendar_tax_change_inputs(taxes,assets,periods,dates);fields=native['panel']
    for name,data in fields.items():data.to_csv(out/(name.split(':')[1]+'.csv'))
    native['quarter_year_spacing_clear'].to_csv(out/'quarter_identity.csv')
    native['quarter_end_spacing_days'].to_csv(out/'quarter_spacing_days.csv')
    registry=Registry();assert registry.health()['failed']==0
    raw=registry.compute(p['factor_id'],fields).where(base.notna());raw.to_csv(out/'raw.csv')
    save(out/'registry_metadata.json',registry.get(p['factor_id']).meta)
    expected=(fields['fund:quarter_tax_current']-fields['fund:quarter_tax_lag12m'])/fields['fund:annual_assets_lag12m']
    mask=(np.isfinite(expected)&fields['fund:annual_assets_lag12m'].gt(0)&base.notna())
    pd.testing.assert_frame_equal(raw,expected.where(mask),check_exact=True)
    registry_checks=0
    for stop in [10,21,34]:
        upto=dates[:stop+1];cut=upto[-1]
        changed_tax=taxes.copy();changed_tax.loc[changed_tax.index>cut]=1e30
        changed_assets=assets.copy();changed_assets.loc[changed_assets.index>cut]=3e30
        for t,a,e in [(changed_tax,changed_assets,periods),(taxes.loc[:cut],assets.loc[:cut],periods.loc[:cut])]:
            inputs=calendar_tax_change_inputs(t,a,e,upto)['panel'];observed=registry.compute(p['factor_id'],inputs).where(base.loc[upto].notna())
            pd.testing.assert_frame_equal(raw.loc[upto],observed,check_exact=True);registry_checks+=1
    save(out/'prefix_checks.json',dict(real_issuer_probes=probes,registry_recomputations=registry_checks,past_panels_exact=True))
    save(out/'source_dependencies.json',sources)
    save(HERE/'input_verification.json',dict(issuers=issuers,history_months=len(history),decision_months=len(dates),source_tax_records=total_records,
        known_tax_snapshots=int(taxes.notna().sum().sum()),known_annual_asset_snapshots=int(assets.notna().sum().sum()),
        native_status_counts=dict(counts),metadata_error_issuers=len(failures),metadata_errors=failures,
        raw_factor_cells=int(raw.notna().sum().sum()),min_known_stocks=int(raw.notna().sum(axis=1).min()),max_known_stocks=int(raw.notna().sum(axis=1).max()),
        signed_tax_benefit_snapshots=int(taxes.lt(0).sum().sum()),zero_tax_snapshots=int(taxes.eq(0).sum().sum()),
        annual_input_closed_files_verified=verified,registry_primary_calls=1,registry_causal_calls=registry_checks,
        actual_future_probe_issuers=len(probes),future_tax_rows=sum(r['future_tax_rows']for r in probes),future_asset_rows=sum(r['future_assets_rows']for r in probes),
        new_HTTP_requests=0,new_factor_analysis_calls=0,new_accounts=0,goal_complete=False))
    print('PREPARED_TAX',int(raw.notna().sum().sum()),'cells,min',int(raw.notna().sum(axis=1).min()),flush=True)


if __name__=='__main__':main()
