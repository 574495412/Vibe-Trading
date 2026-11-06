"""Freeze a bounded quarterly earnings experiment before new portfolio returns."""
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal as D, ROUND_FLOOR
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
HERE = Path(__file__).resolve().parent
OLD = HERE.parent / 'cash_yield_combinations_20261105_v1'
QUARTER = HERE.parent / 'quarterly_earnings_inputs_20261105_v1'
NAMES = ['EQ', 'EQ_M12', 'M12_common', 'equal_common', 'SPY', 'QQQ', 'QUAL', 'MTUM', 'quality_momentum', 'cash']


def read(p): return json.loads(Path(p).read_text())
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p, value):
    with Path(p).open('x') as f: json.dump(value, f, indent=2, sort_keys=True, allow_nan=False)


def rank(values):
    ordered = sorted(values, key=lambda c: (D(str(values[c])), c))
    out = {}; i = 0
    while i < len(ordered):
        j = i + 1
        while j < len(ordered) and D(str(values[ordered[i]])) == D(str(values[ordered[j]])): j += 1
        for c in ordered[i:j]: out[c] = Fraction(i + 1 + j, 2 * (len(ordered) + 1))
        i = j
    return out


def allocations(rows, members, sectors, symbols):
    usable = {c for c, r in rows.items() if c in members and not r['excluded'] and all(r[k] is not None for k in ['EQ', 'M12'])}
    counts = Counter(sectors[c] for c in usable)
    common = {c for c in usable if counts[sectors[c]] >= 10}
    ranks = {k: {} for k in ['EQ', 'M12']}
    for sector in sorted(set(sectors.values())):
        for k in ranks: ranks[k].update(rank({c: rows[c][k] for c in common if sectors[c] == sector}))
    scores = {'EQ': ranks['EQ'], 'M12_common': ranks['M12'],
              'EQ_M12': {c: (ranks['EQ'][c] + ranks['M12'][c]) / 2 for c in common}}
    out = {}
    for name, score in scores.items():
        selected = sorted(score, key=lambda c: (-score[c], c))[:20]
        weights = dict.fromkeys(symbols, D(0))
        for c in selected:
            for s in members[c]: weights[s] = D('.05') / len(members[c])
        out[name] = {'selected_issuers': selected, 'weights': {s:str(w) for s,w in weights.items()}, 'target_gross': str(sum(weights.values()))}
    weights = dict.fromkeys(symbols, D(0))
    gross = D('.05') * min(20, len(common))
    for c in common:
        for s in members[c]: weights[s] = (gross / len(common) / len(members[c])).quantize(D('1e-18'), rounding=ROUND_FLOOR)
    out['equal_common'] = {'selected_issuers': sorted(common), 'weights': {s:str(w) for s,w in weights.items()}, 'target_gross': str(sum(weights.values()))}
    for name, spec in [(s,{s:D(1)}) for s in ['SPY','QQQ','QUAL','MTUM']] + [('quality_momentum',{'QUAL':D('.5'),'MTUM':D('.5')}),('cash',{})]:
        weights = {s: str(spec.get(s,D(0))) for s in symbols}
        out[name] = {'selected_issuers': [], 'weights': weights, 'target_gross': str(sum(spec.values()))}
    return out, common, ranks


def main():
    prior = read(OLD / 'protocol.json'); quarter = read(QUARTER / 'factor_protocol.json')
    paths = [QUARTER / f for f in ['features.json','factor_protocol.json','input_completion.json','verification.json','factors.py','references/receipts.json']]
    paths += [OLD / f for f in ['formation/decisions.json','protocol.json','screen_distributions_v3.py','screen_policy_v3.json','distribution_screen_amendment_v3.json','dividend_inputs.json','distribution_child_quotes_v3.json']]
    paths += [HERE.parent / 'factor_etf_combinations_20261105_v1/data.json', HERE / 'screen_engine.py', HERE / 'prepare.py']
    dependencies = read(OLD/'screen_policy_v3.json')['sources'] | read(OLD/'distribution_screen_amendment_v3.json')['sources']
    for f,h in dependencies.items(): assert sha(f) == h, f
    inputs = {str(p):sha(p) for p in paths}
    save(HERE/'protocol.json',{'created_at_utc':datetime.now(timezone.utc).isoformat(), 'new_portfolio_returns_seen':False,
        'initial_cash_usd':10000, 'start':'2023-01-03','end':'2026-09-30','candidates':['EQ','EQ_M12'],'accounts':NAMES,
        'costs':{'standard':{'fee_bps':'30','slippage_bps':'10','minimum_fee':'1'},'stress':{'fee_bps':'60','slippage_bps':'20','minimum_fee':'2'}},
        'assumptions':['standard','unresolved_cash_zero'],'planned_accounts':40,
        'rules':{'EQ':'(same_filing_parent_NI_current_quarter-parent_NI_year_ago_quarter)/current_assets',
          'M12':'Existing split-consistent252/21 price momentum;231 daily returns product(g[t-251:t-21])-1; frozen inherited values, no new lookback',
          'ranks':'Both EQ and M12 within fixed2022sector on identical valid common mask;average rank/(n+1),exact fractions,tie CIK ascending',
          'selection':'Top20issuers;5%each;multiple classes split issuer weight equally;unused slots cash',
          'common':'EQ/M12 nonmissing;no contemporaneous lifecycle restriction;minimum10issuers per sector',
          'timing':'Inherited monthend asof;SEC acceptance+1hour;next regular open;stale latest report unknown',
          'cash':'Integer shares;proportional settled-cash buys;no borrowing;fees on sells deducted from proceeds before historical settlement;DAY expiry',
          'equal_control':'All common issuers equally weighted, same target gross;integer rounding may cause material cash drag at10k',
          'dividend':'30% withholding;issuer pay-date close+5min, usable later;0interest;capital gains tax not modeled'},
        'historical_blocks':{'development':['2023-01-03','2024-12-31'],'validation':['2025-01-01','2025-12-31'],'seen_holdout':['2026-01-01','2026-09-30']},
        'admission':'Both costs full netCAGR>sameSPY,maxDD<=.35,2026seen-holdout excess>0;required controls complete;native execution separate;assumption-dependent success unresolved',
        'increment':'Report EQ versus M12_common/equal_common and EQ_M12 versus both components;no combination benefit claim without net return increment',
        'unsupported_events':'Keep all original members;stop incomplete on unresolved material holdings event, preserve prefix;source repairs versioned and cannot change targets',
        'inputs':inputs,'inherited_source_hashes':dependencies,'issuer_members':quarter['issuer_members'],'issuer_sectors':quarter['issuer_sectors'],
        'independent_oos_verified':False,'new_paper_account_authorized_by_this_file':False,'orders_enabled':False})
    p=read(HERE/'protocol.json'); members=p['issuer_members'];sectors=p['issuer_sectors']
    q=read(QUARTER/'features.json'); old=read(OLD/'formation/decisions.json')
    symbols=sorted({s for group in members.values() for s in group}|set(quarter['unlinked_labels_retained'])|{'SPY','QQQ','QUAL','MTUM'})
    formation={}; union=set(); checks=0
    for day, prev in old.items():
        rows={}
        for c in members:
            f=q[day][c]; state=prev['issuer_states'][c]
            value=f['values']['EQ']
            if value is not None:
                assert datetime.fromisoformat(f['available_at']) <= datetime.fromisoformat(prev['asof'])
                assert 0 <= (datetime.fromisoformat(prev['asof']).date()-datetime.fromisoformat(f['period_end']).date()).days <=183
                checks+=1
            rows[c]={'EQ':value,'M12':state['values']['M12'],'excluded':state['eligibility_exclusion'],
                     'accession':f['accession'],'available_at':f.get('available_at'),'sector':sectors[c]}
        result,common,ranks=allocations(rows,members,sectors,symbols)
        formation[day]={'asof':prev['asof'],'execute_at':prev['execute_at'],'execution_session':prev['execution_session'],
                        'issuer_states':rows,'common':sorted(common),'allocations':result,
                        'ranks':{k:{c:str(v) for c,v in vals.items()} for k,vals in ranks.items()}}
        union.update(s for a in result.values() for s,w in a['weights'].items() if D(w)>0)
    out=HERE/'formation';out.mkdir(exist_ok=False);save(out/'decisions.json',formation)
    save(HERE/'formation_summary.json',{'status':'FORMED_BEFORE_RETURNS','periods':len(formation),'known_EQ_clocks_checked':checks,
        'common_range':[min(len(r['common']) for r in formation.values()),max(len(r['common']) for r in formation.values())],
        'common_by_date':{d:len(r['common']) for d,r in formation.items()},'required_symbols':sorted(union),
        'decisions_sha256':sha(out/'decisions.json'),'protocol_sha256':sha(HERE/'protocol.json'),'source_code_sha256':sha(__file__)})
    print({'periods':len(formation),'required_symbols':len(union),'known_EQ_clocks_checked':checks})


if __name__=='__main__': main()
