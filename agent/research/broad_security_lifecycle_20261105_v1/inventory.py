"""Review missing-price labels against a previously hash-pinned GitHub release.

Only literal alias metadata is read from downloaded source; no external code runs.
Alias mapping is a lead, never an issuer/security admission decision.
"""
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
import ast
import json
import numpy as np
import pandas as pd
import pyarrow.dataset as ds
import exchange_calendars as xcals
from .source_package import HERE,read,save,sha

AUDIT=HERE.parent/'broad_universe_source_audit_20261105_v1'
BASE=HERE.parent/'high_quality_factors'
PRICE=BASE/'data/public_backfill_20261104/johnbrick/prices.parquet'


def alias_literals(path):
    tree=ast.parse(path.read_text())
    values=[node.value for node in tree.body if isinstance(node,ast.Assign)
        and any(isinstance(t,ast.Name) and t.id=='KNOWN_RENAMES' for t in node.targets)]
    if len(values)!=1:raise ValueError('Ambiguous literal aliases')
    aliases=ast.literal_eval(values[0])
    if not all(isinstance(k,str) and isinstance(v,str) for k,v in aliases.items()):raise ValueError('Nonliteral alias')
    return aliases


def run():
    prior=read(AUDIT/'price_coverage.json'); supplements=read(AUDIT/'alias_price_coverage.json')
    admission=read(AUDIT/'price_admission.json'); release=read(BASE/'public_backfill_20261104/JOHNBRICK_DOWNLOAD_RECEIPT.json')
    price_receipt=next(r for r in release['assets'] if r['name']=='prices.parquet')
    if sha(PRICE)!=price_receipt['sha256']:raise ValueError('Previous release changed')
    names={s for s,r in prior['members'].items() if (r['status']!='CANDIDATE_ONLY' or not r['has_full_price_coverage']) and s not in supplements['members']}
    names|={s for s,r in admission['members'].items() if r['identity_class']=='PROVEN_DIFFERENT_ISSUER'}
    aliases=alias_literals(HERE/'github_source/bridge_membership.py.txt')
    mapping={s:aliases.get(s,s) for s in sorted(names)}
    plan={'created_at_utc':datetime.now(timezone.utc).isoformat(),'target_symbols':sorted(names),'package_labels':mapping,
        'label_mapping_is_only_a_source_lead':True,'period':['2020-01-01','2026-09-30'],
        'code_sha256':sha(Path(__file__)),'sources':{str(p):sha(p) for p in [PRICE,
            BASE/'public_backfill_20261104/JOHNBRICK_DOWNLOAD_RECEIPT.json',AUDIT/'price_coverage.json',
            AUDIT/'alias_price_coverage.json',AUDIT/'price_admission.json',HERE/'github_source/bridge_membership.py.txt']},
        'no_trade_days_sha256':sha(BASE/'data/public_backfill_20261104/johnbrick/no_trade_days.csv'),
        'returns_calculated':False,'orders_enabled':False}
    save(HERE/'vendor_inventory_plan.json',plan)
    frame=ds.dataset(PRICE,format='parquet').to_table(filter=ds.field('ticker').isin(list(mapping.values())) &
        (ds.field('date')>=pd.Timestamp('2020-01-01')) & (ds.field('date')<=pd.Timestamp('2026-09-30'))).to_pandas()
    expected={str(d.date()) for d in xcals.get_calendar('XNYS',start='2022-12-01',end='2026-10-02').sessions_in_range('2022-12-30','2026-09-30')}
    folder=HERE/'release_candidates';folder.mkdir(exist_ok=False);rows={}
    for symbol,label in mapping.items():
        g=frame[frame.ticker==label].sort_values('date').copy();days=g.date.dt.strftime('%Y-%m-%d')
        records=[];valid=set();invalid=[];zero_volume=[]
        for row,day in zip(g.to_dict('records'),days):
            record={k:(v if pd.notna(v) else None) for k,v in row.items() if k!='date'};record['date']=day;records.append(record)
            if day not in expected:continue
            vals=[record[k] for k in ('open','high','low','close','volume')]
            ok=all(v is not None and np.isfinite(v) for v in vals) and min(vals[:4])>0 and vals[4]>=0
            if ok and record['low']<=min(record['open'],record['close'])<=max(record['open'],record['close'])<=record['high']:valid.add(day)
            else:invalid.append(day)
            if record['volume']==0:zero_volume.append(day)
        path=folder/(symbol+'.json');save(path,{'historical_label':symbol,'package_label':label,'rows':records,'source_parquet_sha256':price_receipt['sha256'],
            'security_identity_verified':False,'execution_admitted':False})
        rows[symbol]={'package_label':label,'raw_rows':len(records),'first':min(days) if len(g) else None,'last':max(days) if len(g) else None,
            'source_counts':g.source.value_counts().to_dict(),'valid_ohlcv_window_days':len(valid),'missing_or_invalid_window_days':sorted(expected-valid),
            'invalid_window_days':invalid,'zero_volume_window_days':zero_volume,'duplicate_dates':g.date.duplicated().any().item(),
            'candidate_file':str(path),'candidate_sha256':sha(path),'source_lead_only':True,'no_returns_computed':True}
    save(HERE/'vendor_inventory.json',{'created_at_utc':datetime.now(timezone.utc).isoformat(),
        'status':'RELEASE_PRICE_CANDIDATES_NOT_SECURITY_OR_EXECUTION_ADMISSION','members':rows,'expected_window_sessions':len(expected),
        'plan_sha256':sha(HERE/'vendor_inventory_plan.json'),'historical_cohort_size_unchanged':503,'orders_enabled':False})
    print({'targets':len(rows),'with_rows':sum(r['raw_rows']>0 for r in rows.values()),
        'candidate_rows':sum(r['raw_rows'] for r in rows.values()),'window_valid_ohlcv':sum(r['valid_ohlcv_window_days'] for r in rows.values()),
        'empty':[s for s,r in rows.items() if not r['raw_rows']]})


if __name__=='__main__':run()
