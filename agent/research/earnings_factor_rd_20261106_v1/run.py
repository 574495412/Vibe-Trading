"""Offline, frozen10k factor screen using existing action/settlement contracts."""
import argparse
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal as D, localcontext
import gzip
import json
from pathlib import Path
import socket
import sys

ROOT=Path(__file__).resolve().parents[3];sys.path.insert(0,str(ROOT))
from agent.research.earnings_factor_rd_20261106_v1.prepare import HERE, OLD, read, save, sha, NAMES
from agent.research.earnings_factor_rd_20261106_v1 import screen_engine as engine


def inputs():
    p=read(HERE/'protocol.json')
    for f,h in p['inputs'].items():assert sha(f)==h,f
    summary=read(HERE/'formation_summary.json')
    assert sha(HERE/'formation/decisions.json')==summary['decisions_sha256']
    required=summary['required_symbols']
    original=engine.read
    def scoped_read(path):
        obj=original(path)
        if Path(path)==OLD/'execution_requirements.json':obj={**obj,'security_union':required}
        return obj
    engine.read=scoped_read
    try:prices,actions,dividends,gaps=engine.load()
    finally:engine.read=original
    etf=read(HERE.parent/'factor_etf_combinations_20261105_v1/data.json')
    for symbol in ['QUAL','MTUM']:
        prices[symbol]={d:r for d,r in etf['prices'][symbol].items() if '2022-12-30'<=d<='2026-09-30'}
        for d,row in etf['dividends'][symbol].items():
            if '2022-12-30'<d<='2026-09-30':dividends[d].append({'symbol':symbol,**row})
    fmc=read(HERE/'capture/FMC_dividends_parsed.json')
    assert sha(HERE/'capture/FMC_dividend_table.html')==fmc['source_sha256']
    for row in fmc['rows']:dividends[row['ex_date']].append({'symbol':'FMC',**row})
    assert all(prices[s] for s in required),[s for s in required if not prices[s]]
    return p,prices,actions,dividends,gaps


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True);parser.add_argument('--complete-ctlt',action='store_true');args=parser.parse_args()
    def blocked(*a,**k):raise RuntimeError('offline factor screen: network forbidden')
    socket.socket.connect=blocked;socket.create_connection=blocked
    out=args.output;out.mkdir(parents=True,exist_ok=False)
    p,prices,actions,dividends,gaps=inputs();decisions=read(HERE/'formation/decisions.json')
    if args.complete_ctlt:
        amendment=read(HERE/'ctlt_completion_protocol.json')
        assert sha(HERE.parent/'broad_security_lifecycle_20261105_v1/lifecycle_events.json')==amendment['source_sha256']
        matched=0
        for a in actions['2024-12-18']:
            if a['symbol']=='CTLT':
                assert a['consideration']['fixed_cash_usd_per_share']=='63.50'
                a['screen_kind']='FIXED_GROSS_CASH_MERGER_RECEIVABLE';matched+=1
        assert matched==1
    save(out/'pre_run_seal.json',{'at_utc':datetime.now(timezone.utc).isoformat(),'protocol_sha256':sha(HERE/'protocol.json'),
        'code_sha256':sha(__file__),'engine_sha256':sha(HERE/'screen_engine.py'),'formation_sha256':sha(HERE/'formation/decisions.json'),
        'FMC_capture_sha256':sha(HERE/'capture/FMC_dividends_parsed.json'),'orders_enabled':False,
        'new_income_results_seen_before_this_run':args.complete_ctlt,'ctlt_completion':args.complete_ctlt,
        'amendment_sha256':sha(HERE/'ctlt_completion_protocol.json') if args.complete_ctlt else None,
        'adapter':'Expand inherited source loader to the frozen new symbol union;QUAL/MTUM dividends from same ETF source;FMC table补齐;net sale fee before settlement'})
    summaries=[]
    for case in p['assumptions']:
        for cost,spec in p['costs'].items():
            for name in NAMES:
                with localcontext() as ctx:
                    ctx.prec=40
                    result=engine.execute(name,cost,prices,actions,dividends,gaps,decisions,spec,case)
                summary=result['summary'];summary['capital_usd']=10000
                if summary['metrics']:
                    curve=result['curve']; before=[r for r in curve if r['date']<='2025-12-31'][-1]
                    summary['metrics']['seen_2026_holdout_return']=float(D(curve[-1]['equity'])/D(before['equity'])-1)
                key=f'{case}__{cost}__{name}'
                with gzip.open(out/(key+'.json.gz'),'wt') as f:json.dump(result,f,default=str,separators=(',',':'))
                summaries.append(summary)
                print(json.dumps({k:summary[k] for k in ['strategy','cost','assumption_case','status','failure','metrics']}),flush=True)
                save(out/(key+'.summary.json'),summary)
    save(out/'summary.json',{'accounts':summaries,'orders_enabled':False,'paper_admitted':False,'completed_at_utc':datetime.now(timezone.utc).isoformat()})


if __name__=='__main__':main()
