"""Consolidate audited native evidence; no strategy return calculator."""
from pathlib import Path
import sqlite3,importlib.metadata
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from common import HERE,ROOT,read,save,sha

def main():
 main=read(HERE/'results.json');orb=read(HERE/'orb_verification.json');pair=read(HERE/'pair_relationships.json');alpha=read(HERE/'alpha101_results.json');screen=read(HERE/'screen_summary.json')
 assert len(main['accounts'])==16 and all(r['complete'] for r in main['accounts'])
 main_out=Path(main['batch']);parity_out=HERE/'runtime/default_parity_v1';parity=[]
 for row in read(parity_out/'accounts.json'):
  assert row['status']=='ok' and row['bench']['status']=='recorded' and row['bench_rows']==1
  original=next(r for r in main['accounts'] if r['key']==row['key'])
  files=['equity.csv','fills.jsonl','trades.csv','positions.csv','cash_account_journal.json','corporate_action_journal.json']
  for name in files:assert sha(Path(original['run_dir'])/'artifacts'/name)==sha(Path(row['run_dir'])/'artifacts'/name),(row['key'],name)
  parity.append({'key':row['key'],'new_run_dir':row['run_dir'],'baseline_run_dir':original['run_dir'],'identical_financial_files':files})
 save(HERE/'default_parity.json',{'cases':parity,'passed':True,'new_funded_state_hook_default_off':True})
 benches={}
 for batch,count in [('accounts_v2',16),('orb_accounts_v1',2),('default_parity_v1',2)]:
  db=sqlite3.connect((HERE/'runtime'/batch/'strategy_store.db').as_uri()+'?mode=ro',uri=True)
  measured=db.execute('select count(*) from bench_history').fetchone()[0];assert measured==count
  assert db.execute("select count(*) from artifacts where status!='disabled'").fetchone()[0]==0
  benches[batch]=measured
 save(HERE/'data_repair_amendment.json',{'original_protocol_sha256':sha(HERE/'protocol.json'),'frozen_restoration_protocol_sha256':sha(HERE/'runtime/restored_volume_v1/protocol.json'),
  'current_prepared_sha256':sha(HERE/'runtime/inputs_v3/prepared.json'),'frozen_signs_weights_costs_rebalance_unchanged':True,
  'historical_limitation_superseded':'Missing 31 supplemental Yahoo labels was preliminary source coverage; final source is original frozen provider dataset mapped to unchanged 495-name cohort, preserving 6678 absent volume cells.',
  'source_volume_positive_cells':screen['data_quality']['US']['volume_positive_cells'],'corporate_actions_added':['WBA cash plus nontransferable right, locked absent payment proof','AMCR issuer-confirmed 1-for-5 reverse split with existing disclosed fractional cash model'],
  'source_snapshots':'Native daily runs preceded funded-state interface extension; exact original BaseEngine bytes archived by digest, then two default-off native control accounts reproduced six financial files byte-for-byte.'})
 plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10})
 fig,axes=plt.subplots(1,2,figsize=(12,4.5))
 for ax,market,policies in [(axes[0],'US',['price2','full3','momentum','momentum_volume']),(axes[1],'HK',['price2','full3','momentum'])]:
  x=np.arange(len(policies));width=.34
  for delta,cost,color in [(-width/2,'standard','#087e8b'),(width/2,'stress','#c56b29')]:
   values=[100*next(r['calendar_cagr'] for r in main['accounts'] if r['market']==market and r['policy']==p and r['cost']==cost and r['claim']=='zero') for p in policies]
   bars=ax.bar(x+delta,values,width,label=cost.capitalize(),color=color)
   ax.bar_label(bars,labels=[f'{v:.2f}%' for v in values],padding=3,fontsize=8)
  labels={'price2':'Price2','full3':'Full3','momentum':'Momentum','momentum_volume':'Momentum\n(volume mask)'}
  ax.set_xticks(x,[labels[p] for p in policies]);ax.axhline(0,color='#999999',lw=.8);ax.grid(axis='y',alpha=.15);ax.set_axisbelow(True);ax.spines[['top','right']].set_visible(False)
  ax.set_title(market+' | '+('2023-04 to 2026-09' if market=='US' else '2025-08 to 2026-09'));ax.margins(y=.22)
  ax.set_ylabel('Calendar CAGR (%)')
 axes[0].legend(frameon=False,ncol=2,loc='upper left')
 fig.suptitle('Native daily accounts after data repair: fixed Alpha158 blends rejected',fontsize=13)
 fig.text(.5,.02,'Different markets/windows are not ranked together. WBA right marked at zero; source-unit and payment assumptions remain.',ha='center',fontsize=9)
 fig.tight_layout(rect=(0,.05,1,.93));fig.savefig(HERE/'daily_results.png',dpi=160);plt.close(fig)
 fig,ax=plt.subplots(figsize=(10,3.7))
 for row,color in zip(orb['accounts'],['#087e8b','#c56b29']):
  nav=pd.read_csv(Path(row['run_dir'])/'artifacts/equity.csv',index_col=0,parse_dates=True).equity
  ax.plot(nav.index,nav-10000,label=f"{row['cost'].capitalize()}: USD {row['absolute_profit']:.2f}",color=color,lw=1.7)
 ax.axhline(0,color='#999999',lw=.8);ax.set_ylabel('Modeled net P&L (USD)');ax.grid(alpha=.15);ax.spines[['top','right']].set_visible(False);ax.legend(frameon=False)
 ax.set_title('September 2026 minute adaptation | four closed trades | insufficient evidence')
 fig.autofmt_xdate();fig.tight_layout();fig.savefig(HERE/'orb_results.png',dpi=160);plt.close(fig)
 save(HERE/'hft_admission.json',{'status':'BLOCKED_HISTORICAL_QUOTES_TRADES_AND_FILL_CONTRACT',
  'available_sdk':'longbridge '+importlib.metadata.version('longbridge'),'capabilities_checked':['history_candlesticks_by_date','history_candlesticks_by_offset','depth','trades'],
  'gap':'Candle history is available; depth/trades provide current/recent observations, not an admitted dated historical top-of-book/trade stream for the original strategy.',
  'no_quote_history_fabricated_from_OHLC':True,'native_HFT_accounts':0,'next_required_source':'Historical bid/ask price and size plus trades, exchange timestamps and order, feed/session specification, identity and use rights; native queue/latency/partial-fill execution contract',
  'user_provider_question_pending':True,'orders_submitted':0})
 save(HERE/'completion.json',{'daily_primary_native_accounts':16,'daily_completed_and_verified':16,'factor_analysis_calls':{'alpha158':screen['calls'],'alpha101':len(alpha['receipts'])},
  'pairs_predeclared':len(pair['pairs']),'pairs_relationship_admitted':sum(r['relationship_admitted'] for r in pair['pairs']),
  'minute_source_bars':sum(r.get('rows',0) for r in read(HERE/'minute_acquisition.json')['receipts']),
  'minute_adaptation_accounts':2,'minute_accounts_verified':2,'default_off_native_parity_accounts':2,'actual_SQLite_benches_by_primary_batch':benches,
  'previous_attempts_preserved':'accounts_v1: 16 attempts, 12 completed, 4 UNKNOWN AMCR failures; accounts_v2 repairs action/data without changing portfolio rules',
  'tests':(HERE/'final_tests.log').read_text().strip().splitlines()[-1],
  'all_five_directions_fully_validated':False,'full_source_ORB_reproduction':False,'independent_oos':False,'production_eligible':False,'orders_submitted':0,'services_changed':0,
  'remaining_scope':['Long-period original second/limit-order ORB reproduction','Historical quote/trade HFT data and native event fill model','Independent forward validation','Source-vintage, actual payment/custody and market capacity certification'],
  'result_sha256':sha(HERE/'results.json'),'orb_verification_sha256':sha(HERE/'orb_verification.json')})
 save(HERE/'current_source_manifest.json',{str(p):sha(p) for p in [*HERE.glob('*.py'),ROOT/'agent/backtest/loaders/longbridge.py',ROOT/'agent/backtest/engines/base.py',ROOT/'agent/backtest/engines/us_cash_account.py',ROOT/'agent/backtest/engines/contingent_merger.py',ROOT/'agent/src/skills/strategy-dev-manager/SKILL.md']})
 save(HERE/'daily_summary.json',{'source':'native accounts_v2, actual artifacts and bench readback','independent_oos':False,'accounts':[{k:x[k] for k in ['key','market','policy','cost','claim','complete','calendar_cagr','max_drawdown','total_return','sharpe','fees','fill_count','equity_rows','max_nav_error','max_cash_error','remaining_unknown_right_realization']} for x in main['accounts']]})
 save(HERE/'orb_summary.json',{'source_reproduction':False,'period':['2026-09-01','2026-09-30'],'accounts':[{k:x[k] for k in ['key','cost','verified','total_return','absolute_profit','max_drawdown','closed_trades','fill_count','fees','equity_rows','all_sessions_end_flat','native_dropped_invalid_bars','performance_qualified','reason']} for x in orb['accounts']]})
 save(HERE/'alpha101_summary.json',{'calls':len(alpha['receipts']),'independent_oos':False,'max_independent_IC_error':alpha['max_independent_IC_error'],'results':[{k:x[k] for k in ['factor','horizon','split','result','descriptive_gate']} for x in alpha['receipts']]})
 save(HERE/'pair_summary.json',{'pairs':pair['pairs'],'account_returns_computed':False,'independent_oos':False,'gate':'Five fixed pairs, 2020-2022 formation, 2023-2024 and 2025-2026-09 relationship windows; both-direction p<0.01 and predeclared stability/half-life constraints'})
 save(HERE/'validation_summary.json',{**main['verification'],'minute_accounts_verified':2,'minute_fills_verified':sum(x['fill_count'] for x in orb['accounts']),'minute_equity_rows':sum(x['equity_rows'] for x in orb['accounts']),'default_off_native_control_accounts':len(parity),'identical_financial_files_per_control':6,'tests':(HERE/'final_tests.log').read_text().strip().splitlines()[-1],'all_registered_artifacts_disabled':True})
 print('FINAL',benches,'parity checks',len(parity),flush=True)
if __name__=='__main__':main()
