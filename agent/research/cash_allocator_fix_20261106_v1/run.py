"""Frozen offline paired experiment; output directory must be new."""
import argparse
from datetime import datetime, timezone
from decimal import Decimal as D, localcontext
import gzip
import hashlib
import json
from pathlib import Path
import socket
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from agent.research.earnings_factor_rd_20261106_v1.run import inputs
from agent.research.cash_allocator_fix_20261106_v1 import engine

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / 'earnings_factor_rd_20261106_v1'
MODES = ['baseline', 'tracking_rounding']


def read(p): return json.loads(Path(p).read_text())
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p, value):
    with Path(p).open('x') as f:
        json.dump(value, f, indent=2, sort_keys=True, default=str, allow_nan=False)


def freeze():
    old = read(PRIOR/'protocol.json')
    completion = read(PRIOR/'completion.json')
    for path, digest in completion['files_sha256'].items():
        assert sha(PRIOR/path) == digest, path
    sources = {str(PRIOR/f):sha(PRIOR/f) for f in completion['files_sha256']}
    for f in ['completion.json', 'formation/decisions.json', 'runs/v2_ctlt/summary.json', 'capture/FMC_dividends_parsed.json']:
        sources[str(PRIOR/f)] = sha(PRIOR/f)
    sources.update(old['inputs']); sources.update(old['inherited_source_hashes'])
    predecessor=HERE.parent/'funding_execution_rd_20261106_v1'
    for f in ['completion.json','results_summary.json','engine.py','runs/v1/baseline/summary.json','runs/v1/tracking_rounding/summary.json']:
        sources[str(predecessor/f)]=sha(predecessor/f)
    for f in ['engine.py', 'allocator.py', 'rounding.py', 'run.py', 'test_allocator.py', 'RESEARCH_GOAL.md']:
        sources[str(HERE/f)] = sha(HERE/f)
    for path, digest in sources.items(): assert sha(path) == digest, path
    save(HERE/'protocol.json', {
        'at_utc':datetime.now(timezone.utc).isoformat(), 'new_funding_returns_seen':False,
        'capital_usd':10000, 'start':old['start'], 'end':old['end'], 'modes':MODES,
        'names':old['accounts'], 'costs':old['costs'], 'assumptions':old['assumptions'],
        'planned_accounts':80, 'deployable_rule_candidates':1, 'fix':'After proportional whole-share floor,add affordable shares to existing capped buy intents by greatest squared-dollar deficit reduction;fees recomputed incrementally;no settled cash borrowing', 'sources':sources,
        'signal_formation_sha256':sha(PRIOR/'formation/decisions.json'),
        'rounding_rule':'floor;strict-positive squared-dollar-error reduction;descending gain then lexical symbol;at most one extra share per original positive-weight symbol;unchanged total gross budget',
        'comparison':'Each mode versus baseline under identical cost and receivable assumptions;compare same strategy, then same-mode SPY/M12/ETF;never add mode deltas',
        'fix_acceptance':'No excess intent/capacity/cash;exact incremental fees;no affordable remaining share at allocator return;independent ledger/order replay;paired economic outcomes disclosed even if negative',
        'candidate_admission':'Full-period netCAGR>SPY;max daily-close DD<=35%;both costs and both claim assumptions;required controls, timing and native execution pass separately',
        'counterfactuals':{'instant_sales_cf':'Sale net proceeds usable at same opening;not a broker feature claim',
            'reissue_day_cf':'Unfilled DAY quantities reissued daily until next monthly target;no dynamic target recompute;diagnostic only',
            'zero_cost_cf':'All commission,minimum fee and slippage zero;not executable fee claim',
            'instant_distributions_cf':'Cash dividend/fixed merger/fraction/distribution-sale receivables immediately usable after entitlement/liquidation;invents funding time only for sensitivity;not deployable'},
        'unknown_actions':'Stop at unsupported material holding event;do not remove security or invent consideration',
        'new_factor':'At most one, only after repeatable funding improvement and separate source-grounded registration;zero allowed if remaining economic/evidence gates fail',
        'past_history_seen':True, 'independent_oos':False, 'orders_enabled':False,
        'new_accounts_authorized':False, 'prior_rejected_results_unchanged':True})


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--freeze', action='store_true')
    ap.add_argument('--output',type=Path);ap.add_argument('--mode',choices=MODES)
    args=ap.parse_args()
    if args.freeze:
        freeze();print('PROTOCOL_FROZEN_BEFORE_NEW_RETURNS');return
    assert args.output is not None
    def blocked(*a,**k):raise RuntimeError('Offline research; network forbidden')
    socket.socket.connect=blocked;socket.create_connection=blocked
    p=read(HERE/'protocol.json')
    for path,digest in p['sources'].items():assert sha(path)==digest,path
    _,prices,actions,dividends,gaps=inputs()
    amendment=read(PRIOR/'ctlt_completion_protocol.json')
    assert sha(HERE.parent/'broad_security_lifecycle_20261105_v1/lifecycle_events.json')==amendment['source_sha256']
    for a in actions['2024-12-18']:
        if a['symbol']=='CTLT':a['screen_kind']='FIXED_GROSS_CASH_MERGER_RECEIVABLE'
    decisions=read(PRIOR/'formation/decisions.json')
    args.output.mkdir(parents=True,exist_ok=False)
    for mode in ([args.mode] if args.mode else MODES):
        folder=args.output/mode;folder.mkdir()
        save(folder/'pre_run_seal.json',{'at_utc':datetime.now(timezone.utc).isoformat(),
            'protocol_sha256':sha(HERE/'protocol.json'), 'engine_sha256':sha(HERE/'engine.py'),
            'rounding_sha256':sha(HERE/'rounding.py'),'code_sha256':sha(__file__),
            'mode':mode,'orders_enabled':False})
        summaries=[]
        for case in p['assumptions']:
            for cost,spec in p['costs'].items():
                for name in p['names']:
                    with localcontext() as context:
                        context.prec=40
                        result=engine.execute(name,cost,prices,actions,dividends,gaps,decisions,spec,case,mode)
                    summary=result['summary']
                    if summary['metrics']:
                        before=[r for r in result['curve'] if r['date']<='2025-12-31'][-1]
                        summary['metrics']['seen_2026_holdout_return']=float(D(result['curve'][-1]['equity'])/D(before['equity'])-1)
                    key=f'{case}__{cost}__{name}'
                    with gzip.open(folder/(key+'.json.gz'),'wt') as f:json.dump(result,f,default=str,separators=(',',':'))
                    summaries.append(summary)
        save(folder/'summary.json',{'mode':mode,'accounts':summaries,'orders_enabled':False})
        print(json.dumps({'mode':mode,'accounts':len(summaries),'complete':sum(r['full_window'] for r in summaries)}),flush=True)


if __name__=='__main__':main()
