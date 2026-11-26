"""Reconcile actual native books and benches;never construct alternative returns."""
from pathlib import Path
import hashlib,json,sqlite3
import numpy as np
import pandas as pd

HERE=Path(__file__).resolve().parent
PARENT=HERE.with_name('repurchase_calendar_native_20261114_v2')
def read(path):return json.loads(Path(path).read_text())
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def save(name,value):(HERE/name).write_text(json.dumps(value,indent=2,allow_nan=False)+'\n')
def frame(path):return pd.read_csv(path,float_precision='round_trip')
def main():
 assert not (HERE/'verification.json').exists()
 assert read(HERE/'native_process_receipt.json')['actual_exit_code']==0
 assert read(HERE/'prepare_v2_process_receipt.json')['actual_exit_code']==0
 for path,digest in read(HERE/'account_implementation_freeze.json')['files'].items():assert sha(path)==digest,path
 context=read(HERE/'context.json');assert context['notices']==read(PARENT/'context.json')['notices']
 assert sum(map(len,context['uncertainty'].values()))==5941 and not context['unplaced_uncertainty']
 previous={r['key']:r for r in read(PARENT/'runtime/accounts.json')}
 accounts=read(HERE/'runtime/accounts.json');assert len(accounts)==2
 checks=[];quote_sets=[]
 for row in accounts:
  assert row['status']=='ok'and row['bench_record']['status']=='recorded'and row['actual_bench_rows']==1
  run=Path(row['run_dir']);art=run/'artifacts';old=Path(previous[row['key']]['run_dir'])
  cfg=read(run/'config.json');before=read(old/'config.json')
  assert {k:v for k,v in cfg.items()if k!='artifact_id'}=={k:v for k,v in before.items()if k!='artifact_id'}
  assert sha(run/'data_bridge.yaml')==sha(old/'data_bridge.yaml')
  assert (run/'code/signal_engine.py').read_text()==(old/'code/signal_engine.py').read_text().replace(str(PARENT/'context.json'),str(HERE/'context.json'))
  receipt=read(run/'backtest_tool_receipt.json');assert receipt['status']=='ok'
  bench,=read(run/'bench_readback.json');assert bench['artifact_id']==row['artifact_id']and bench['bench_type']=='initial'
  assert bench['test_start']=='2023-04-03'and bench['test_end']=='2026-09-30'
  equity=frame(art/'equity.csv');positions=frame(art/'positions.csv').set_index('timestamp')
  dates=equity.timestamp.astype(str);nav=equity.equity.to_numpy()
  assert len(nav)==877 and dates.iloc[0]=='2023-04-03'and dates.iloc[-1]=='2026-09-30'
  assert positions.index.tolist()==dates.tolist()
  weights=positions.to_numpy();assert np.isfinite(weights).all()and(weights>=0).all()
  assert not weights[-1].any()
  # Native positions.csv contains post-fill account weights, not share units.
  # Reconcile only observed fills; there are no held corporate-action transfers.
  assert not read(art/'corporate_action_journal.json')
  fills=[json.loads(line)for line in(art/'fills.jsonl').read_text().splitlines()]
  changes=pd.DataFrame(0.,index=positions.index,columns=positions.columns)
  for fill in fills:changes.loc[fill['timestamp'][:10],fill['symbol']]+=fill['signed_quantity']
  shares=changes.cumsum();qty=shares.to_numpy()
  assert np.isfinite(qty).all()and(qty>=0).all()and np.equal(qty,np.floor(qty)).all()
  assert not qty[-1].any()
  cash=pd.DataFrame(read(art/'cash_account_journal.json')).set_index('date')
  assert cash.index.tolist()==dates.tolist()
  cash_residual=float(np.abs(cash.capital_including_claims-cash.available_cash-cash.unavailable_claims).max())
  assert cash_residual<1e-8 and cash.available_cash.min()>=-1e-8
  marked=np.zeros(len(nav));held_quote_cells=0;weight_residual=0.
  for symbol in shares:
   held=shares[symbol].ne(0)
   if not held.any():continue
   quote=frame(art/f'ohlcv_{symbol}.csv').set_index('trade_date')['close'].reindex(positions.index)
   assert np.isfinite(quote[held]).all()
   value=shares[symbol].to_numpy()*quote.where(held,0).to_numpy()
   marked+=value;held_quote_cells+=int(held.sum())
   weight_residual=max(weight_residual,float(np.max(np.abs(value/nav-positions[symbol].to_numpy()))))
  assert weight_residual<1e-10
  nav_residual=float(np.max(np.abs(nav-cash.capital_including_claims.to_numpy()-marked)))
  assert nav_residual<1e-7
  cagr=float((nav[-1]/10000)**(365.25/(pd.Timestamp(cfg['end_date'])-pd.Timestamp(cfg['evaluation_start_date'])).days)-1)
  dd=float((nav/np.maximum.accumulate(np.r_[10000,nav])[1:]-1).min())
  assert abs(cagr-row['calendar_cagr'])<1e-12 and abs(dd-row['max_drawdown'])<1e-12
  assert abs(dd-bench['max_drawdown'])<1e-12
  assert not (cagr>=.5 and dd>=-.25)
  campaigns=read(art/'campaigns.json');metrics=campaigns['metrics']
  assert metrics['campaign_evidence_complete']==1 and metrics['open_campaign_count']==0
  assert metrics['campaign_unclassified_trade_count']==metrics['campaign_terminal_count']==0
  expected_count=124 if row['key']=='source_standard' else 123
  assert metrics['closed_campaign_count']==expected_count and len(fills)==expected_count*2
  fees=float(sum(f['fee']for f in fills))
  for fill in fills:
   quantity=abs(fill['signed_quantity']);assert quantity>0 and quantity==int(quantity)
   assert abs(fill['fee']-max(fill['notional']*cfg['us_commission'],cfg['us_minimum_fee']))<1e-8
  price_leg=float(sum(c['gross_pnl']for c in campaigns['campaigns']))
  net=float(sum(c['net_realized_trading_pnl']for c in campaigns['campaigns']))
  assert abs(price_leg-fees-net)<1e-7 and abs(net-(nav[-1]-10000))<1e-7
  assert not read(art/'corporate_action_journal.json')
  journal=read(art/'cash_day_orders.json');plans=[r for r in journal if r['event']=='plan']
  resolves=[r for r in journal if r['event']=='resolve'];filled=[r for r in resolves if r['status']=='filled']
  assert len(filled)==len(fills)
  seen=set();slippage_cost=0.;causal_entries=0
  for result in filled:
   index=result['first_fill_index'];assert result['fill_count']==1 and index not in seen;seen.add(index)
   fill=fills[index];order=result['order'];assert result['date']>order['observed_at'][:10]
   assert result['date']==fill['timestamp'][:10]and order['symbol']==fill['symbol']
   assert abs(result['execution_price']-fill['execution_price'])<1e-10
   slippage_cost+=abs(result['execution_price']-result['raw_fill_price'])*abs(fill['signed_quantity'])
   if order['kind']=='buy_open':
    meta=order['metadata'];day=order['observed_at'][:10]
    assert pd.Timestamp(meta['notice_observed_at'])==pd.Timestamp(context['decision_closes'][day])
    assert pd.Timestamp(meta['source_available_at'])<=pd.Timestamp(meta['notice_observed_at'])
    assert any(n['notification_id']==meta['notice_id']and n['symbol']==fill['symbol']for n in context['notices'][day])
    causal_entries+=1
  assert causal_entries==expected_count and len(seen)==len(fills)
  quote_sets.append({f.name:sha(f)for f in art.glob('ohlcv_*.csv')})
  checks.append(dict(key=row['key'],status='complete_native_account',actual_bench_rows=1,
    calendar_CAGR=cagr,max_drawdown=dd,final_equity=float(nav[-1]),net_pnl=net,
    closed_campaigns=expected_count,fills=len(fills),all_entry_sources_available_before_observed_close=causal_entries,
    commission_paid=fees,price_leg_pnl_including_execution_slippage=price_leg,
    observed_execution_slippage_cost=slippage_cost,
    fee_attribution_is_not_a_zero_fee_counterfactual=True,
    cash_journal_max_residual=cash_residual,nav_marking_max_residual=nav_residual,
    positions_csv_unit='post_fill_account_weight',executed_shares_are_whole=True,
    actual_position_weight_max_residual=weight_residual,
    held_actual_quote_cells=held_quote_cells,config_equal_except_artifact_id=True,
    input_bridge_exact=True,signal_equal_except_context_path=True,
    target_met=False,promotable=False))
 assert quote_sets[0]==quote_sets[1]
 snapshot=HERE/'runtime/strategy_store_snapshot.db';assert not snapshot.exists()
 with sqlite3.connect(str(HERE/'runtime/strategy_store.db'))as db:
  assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
  assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==2
  assert db.execute("SELECT COUNT(*) FROM artifacts WHERE status='disabled'").fetchone()[0]==2
  with sqlite3.connect(str(snapshot))as out:db.backup(out)
 with sqlite3.connect(snapshot.as_uri()+'?mode=ro&immutable=1',uri=True)as db:
  assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
  assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==2
 save('verification.json',dict(status='REJECT_FROZEN_SEC_INTENTIONS_ONLY_THREE_CALENDAR_DAY_ADAPTATION',
  cases=checks,actual_new_accounts=2,actual_new_benches=2,disabled_clones=2,
  matched_quote_artifacts_per_account=len(quote_sets[0]),calendar_start='2023-04-03',calendar_end='2026-09-30',
  baseline_calendar_CAGR=.343956956520882,baseline_max_drawdown=-.19977213086955625,
  new_source_notifications=0,positive_notices_unchanged=250,scoped_source_reviews=10,
  uncertainty_remaining=5941,actual_historical_review_admissions=0,counterfactual_review_clock=True,
  complete_news_coverage=False,source_vendor_or_LEAN_replication=False,
  independent_OOS=False,new_Registry_definitions=0,new_factor_analysis_calls=0,
  immutable_sqlite_snapshot=dict(path=str(snapshot),sha256=sha(snapshot)),
  orders=0,services_changed=False,goal_complete=False))
 print('VERIFIED_REJECT',[(r['key'],r['calendar_CAGR'],r['max_drawdown'],r['commission_paid'])for r in checks])
if __name__=='__main__':main()
