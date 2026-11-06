"""Freeze new independent sleeves and portfolio rules before account results."""
from datetime import datetime, timezone
from common import HERE, ROOT, R, read, save, sha

assert not (HERE/'protocol.json').exists()
prior=read(R/'multi_strategy_native_20261106_v1/protocol.json')
markets={}
for market,c in prior['markets'].items():
 original='MOM' if market=='US' else 'HIGH'
 markets[market]={**c,'warmup_start':'2023-01-03' if market=='US' else '2023-12-19',
  'names':['REV','GOLD','BOND','ACM','EQ5','REGIME',original,'INCUMBENT','QQQ' if market=='US' else '2800']}
rules={
 'REV':'Native academic_strev registry: negative trailing21session adjusted total return, crosssection zscore. Monthly top10 US at100% / top3HK at80%. Long-only adaptation of QC longshort reversal; inherited frozen495/10stock cohort replaces source liquidity/cap top20 universe. No short leg, no original-source return claim.',
 'GOLD':'Faber10 completed monthend totalreturn SMA; gold ETF invested100% above SMA, cash below, equality retains priorstate. GLD.US or2840.HK. Monthlynextopen.',
 'BOND':'Same10month Faber gate applied to AGG.US or2819.HK. Cash0interest. No dividend price doublecount.',
 'ACM':'QC assetclass12month return rotation adaptation: top2 of3 (equitybenchmark,gold,bond) equalweighted. Original uses top3 of5. Exact12calendar monthly intervals, no absolute gate.',
 'EQ5':'Five independent sleeves INCUMBENT, previousMOM/HIGH, REV,GOLD,BOND each20%; net overlapping underlying stocktargets before native rounding.',
 'REGIME':'Declared local combination: benchmark10month trend on -> INCUMBENT,previousMOM/HIGH,REV each1/3; off ->GOLD,BOND each1/2 withtheir own trendgates. No ex-poststate labelling, no uninvestedslot redistribution.'}
catalog=[{'family':'shorttermreversal','url':'https://www.quantconnect.com/research/15367/short-term-reversal/p1','decision':'ADAPT_LONG_ONLY','rules':rules['REV']},
 {'family':'gold_and_bond_trend','url':'https://mebfaber.com/timing-model/','decision':'ADAPT_SEPARATE_SLEEVES','rules':rules['GOLD']+' '+rules['BOND']},
 {'family':'crossasset_relative_momentum','url':'https://github.com/QuantConnect/Tutorials/tree/4a341890296f7e79e095508f06170c72ccaa629c/04%20Strategy%20Library/13%20Asset%20Class%20Momentum','decision':'ADAPT_UNIVERSE','rules':rules['ACM'],'license':'QuantConnect Tutorials pinned LICENSE; own rule implementation, no copied/executed external code'},
 {'family':'RSI2','url':'https://tradingmarkets.com/recent/how-to-trade-with-the-2-period-rsi-u-part-2-increasing-your-returns-1581047','decision':'DEFERRED','reason':'primary article describes entry but refers exact exit to another installment; do not invent a complete source rule'},
 {'family':'intraday_reversal','url':'https://www.quantconnect.com/league/19249/overnight-mean-reversion/','decision':'DEFERRED','reason':'shorting and intraday quotes/borrow unavailable in current cash daily contract'},
 {'family':'HMM','url':'https://www.quantconnect.com/docs/v2/research-environment/applying-research/hidden-markov-models','decision':'DEFERRED','reason':'causal rolling training/state identification not reproduced; no full-sample smoothed labels'}]
save(HERE/'source_catalog.json',catalog)
p={'frozen_at_utc':datetime.now(timezone.utc).isoformat(),'economic_results_seen':0,'markets':markets,'rules':rules,'candidates':list(rules),
 'source_url':catalog[0]['url'],'gate':prior['gate'],'gates':prior['gates'],
 'execution':'Same native monthly open cash account as previous: USwhole shares,HKboardlots,T1/T2settlement, costs andgross/zero claims,0interest, noleverage. HKpreviousbar participation0.1% remains strict failclosed. No removingfailedsleeve fromcomposites.',
 'scope':'Source-first expanded strategy pool; long-only/universe adaptations explicitly labelled. No original publisher performance claimed. Common windows inherited US2023-11-01/HK2025-08-01 through2026-09-30; comparisons restarted atsamecapital. No newOOS/forwardgate. Historicalcurrent-fixedcohort andknown source limitations persist. Noorders/deployment.',
 'data_admission':'GLD rawYahoo nominalOHLC no splits/dividends confirmedissuer. HK2840/2819 Tencent unadjusted OHLC primary, Yahoo overlap diagnostic; neverforwardfill missingprices. 2819 dividendcoverage starts2024-04-24: precoverage TRI unavailable; >=13complete months beforefirstJul2025decision. 2840 boardlot1through evaluation afterJune30,2025sourceeffectivechange; no usecurrentlot inprechange trading. AGG issuer grossdividends restored from earlier30%tax input; paydates preserved.',
 'limitations':'HK existingstockboardlots conditionalhistoricalmodel; HKbond100lot2018issuerKFS notcontinuoushistory. HKbroker-orderfillnotverified. USstockvolume unavailable means no capacityclaim; HKstrict guardmay yieldUNKNOWN evenwhen economic signal available. Source availability/lowstatisticalcorrelation notguaranteed.',
 'new_profit_results_used_to_choose_rules':False,'orders_enabled':False}
paths=[HERE/'source_manifest.json',HERE/'source_catalog.json',ROOT/'agent/src/quantlib/multi_asset_strategies.py',HERE/'signal_template.py',ROOT/'agent/src/factors/zoo/academic/strev.py']
paths+=list((HERE/'sources').glob('*'))
for batch in ['high52_momentum_native_20261106_v1','multi_strategy_native_20261106_v1','source_strategy_rd_20261106_v1']:
 for f in ['prepared.json','protocol.json','verification.json']:
  path=R/batch/f
  if path.exists():paths.append(path)
paths += [__import__('pathlib').Path(x['path']) for x in read(HERE/'source_manifest.json')]
p['source_hashes']={str(f):sha(f) for f in paths if f.is_file()}
save(HERE/'protocol.json',p)
print('FROZEN',sha(HERE/'protocol.json'),'72 native account scenarios')
