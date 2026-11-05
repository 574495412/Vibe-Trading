"""Freeze and calculate issuer-only features and contemporaneous redundancy."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from itertools import combinations
from pathlib import Path
import hashlib
import json
import pandas as pd
from .factors import FORMULAS, compute

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent/'broad_universe_source_audit_20261105_v1'
DATES = HERE.parent/'financial_factor_expansion_20261105_v1/formation/decisions.json'


def read(path): return json.loads(Path(path).read_text())
def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def save(path, data):
    with Path(path).open('x') as f: json.dump(data, f, indent=2, sort_keys=True, allow_nan=False); f.write('\n')


def register():
    links = read(SOURCE/'anchor_security_links_v2.json')
    members = defaultdict(list); sectors = defaultdict(set)
    for symbol, row in links['members'].items():
        cik = row['issuer_cik']
        if cik: members[cik].append(symbol); sectors[cik].add(row['anchor_sector'])
    if any(len(s)!=1 for s in sectors.values()): raise ValueError('Share-class sector disagreement')
    files = [SOURCE/n for n in ('anchor_security_links_v2.json','financial_coverage_summary.json',
             'financial_coverage_verification.json','stock_input_coverage.json')]
    files += [SOURCE/'financial_coverage'/(cik+'.json') for cik in members]
    files += [DATES, HERE/'references/receipts.json', HERE/'source_study.md']
    plan = {'created_at_utc':datetime.now(timezone.utc).isoformat(),
        'status':'FROZEN_INPUT_DIAGNOSTIC_NOT_STRATEGY_REGISTRATION',
        'formulas':FORMULAS, 'direction':'higher values hypothesized better; no direction changes',
        'issuer_members':dict(members), 'issuer_sectors':{c:next(iter(v)) for c,v in sectors.items()},
        'unlinked_labels_retained':['FRC','SBNY'], 'historical_security_labels':503,
        'historical_unique_issuers':500, 'linked_unique_issuers':len(members),
        'minimum_pairwise_issuers':30, 'sector_rank_minimum_issuers':10,
        'sector_vintage':'2022-12-30 GitHub snapshot; fixed descriptive group, not current-sector reconstruction',
        'diagnostics':'Per-date pairwise Spearman; median/min/max over 45 decisions; no return labels or significance claim',
        'missing':'None, no zero fill; multi-class issuer counted once; every original label retained',
        'time':'same accepted filing +1h, freshness550d; exact adjacent annual windows, no fallback to older filing',
        'sources':{str(p):sha(p) for p in files},
        'code':{str(HERE/n):sha(HERE/n) for n in ('factors.py','build.py','verify.py','test_factors.py')},
        'returns_loaded':False, 'account_returns_calculated':False, 'strategy_candidates_registered':0,
        'production_eligible':False, 'orders_enabled':False}
    save(HERE/'protocol.json',plan)


def run():
    plan = read(HERE/'protocol.json')
    for path,digest in (plan['sources']|plan['code']).items():
        if sha(path)!=digest: raise ValueError('Frozen input changed: '+path)
    dates = {d:r['asof'] for d,r in read(DATES).items()}
    issuers = {c:read(SOURCE/'financial_coverage'/(c+'.json')) for c in plan['issuer_members']}
    output = {}; counts = Counter(); rows = []
    for day, at in dates.items():
        asof = datetime.fromisoformat(at); output[day] = {}
        for cik, source in issuers.items():
            state = source['states'][day]
            annual = source['annual_records'].get(state.get('accession'))
            scores = compute(annual,asof) if annual and state['status']!='UNKNOWN' else dict.fromkeys(FORMULAS)
            output[day][cik] = {'accession':state.get('accession'), 'values':scores,
                'source_state':state['status'], 'security_tradeability_verified':False}
            for k,v in scores.items(): counts[k] += int(v is not None)
            rows.append({'date':day,'cik':cik,'sector':plan['issuer_sectors'][cik],**scores})
    frame = pd.DataFrame(rows); pairs = {a+'__'+b:[] for a,b in combinations(FORMULAS,2)}
    coverage = {}; sector_ranks = {}
    for day, daily in frame.groupby('date',sort=True):
        coverage[day] = {k:int(daily[k].notna().sum()) for k in FORMULAS}
        sector_ranks[day] = {}
        for sector, group in daily.groupby('sector'):
            sector_ranks[day][sector] = {}
            for k in FORMULAS:
                vals = group.set_index('cik')[k].dropna()
                rank = vals.rank(method='average')/(len(vals)+1) if len(vals)>=plan['sector_rank_minimum_issuers'] else None
                sector_ranks[day][sector][k] = {'count':len(vals),'ranks':rank.to_dict() if rank is not None else None}
        for a,b in combinations(FORMULAS,2):
            common = daily[[a,b]].dropna(); correlation = None
            if len(common)>=plan['minimum_pairwise_issuers'] and all(common[k].nunique()>1 for k in (a,b)):
                correlation = float(common[a].rank().corr(common[b].rank()))
            pairs[a+'__'+b].append({'date':day,'common_issuers':len(common),'spearman':correlation})
    dependence = {}
    for pair, data in pairs.items():
        values = pd.Series([r['spearman'] for r in data if r['spearman'] is not None],dtype=float)
        dependence[pair] = {'dates':data, 'median':float(values.median()) if len(values) else None,
            'minimum':float(values.min()) if len(values) else None,'maximum':float(values.max()) if len(values) else None}
    save(HERE/'features.json',output); save(HERE/'sector_ranks.json',sector_ranks)
    save(HERE/'diagnostics.json',{'created_at_utc':datetime.now(timezone.utc).isoformat(),
        'status':'ACCOUNTING_INPUTS_ONLY_NOT_ALPHA_EVIDENCE',
        'issuer_decision_denominator':plan['historical_unique_issuers']*len(dates),
        'linked_issuer_decisions':len(issuers)*len(dates), 'unlinked_issuer_decisions':2*len(dates),
        'factor_coverage':dict(counts), 'per_date_coverage':coverage, 'dependence':dependence,
        'no_multi_class_double_counting':True, 'returns_loaded':False,
        'original_financial_filing_values_authenticated':False,'full_period_security_lifecycle_verified':False,
        'protocol_sha256':sha(HERE/'protocol.json'),'features_sha256':sha(HERE/'features.json'),
        'sector_ranks_sha256':sha(HERE/'sector_ranks.json'),'orders_enabled':False})
    print({'coverage':dict(counts),'issuer_decision_denominator':500*len(dates)})


if __name__=='__main__':
    import sys
    if sys.argv[1:] == ['register']: register()
    elif sys.argv[1:] == ['run']: run()
    else: raise SystemExit('Use register, then run.')
