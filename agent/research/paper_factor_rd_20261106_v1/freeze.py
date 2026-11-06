from pathlib import Path
import json,hashlib
from datetime import datetime,timezone
H=Path(__file__).resolve().parent;R=H.parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
prior=json.loads((R/'native_factor_migration_20261106_v1/protocol.json').read_text())
manifest=json.loads((H/'source_manifest.json').read_text())
for s in manifest:
 s.update(full_text_sha256=sha(H/'sources'/f"{s['id']}_full.txt"),all_pages_read_without_truncation=True)
(H/'source_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
p={'created_at_utc':datetime.now(timezone.utc).isoformat(),'new_factor_or_account_results_seen':False,'candidates':['MAX_LOW','FIP_CONT'],
'names':['MAX_LOW','FIP_CONT','FIP_PRET','COMMON_EQ','SPY','MTUM'],'source_papers':[{'id':'max','doi':'10.1016/j.jfineco.2010.08.014','formula':'negative calendar-month maximum arithmetic daily total return','original':'US CRSP stocks; monthly deciles; low-minus-high spread; 1962-2005 analysis'}, {'id':'frog','doi':'10.1093/rfs/hhu003','formula':'ID=sign(PRET)*(fraction negative days-fraction positive days)','original':'12 calendar months preceding skipped month; condition PRET quintile then ID; six-month long-short outcomes, 1927-2007'}],
'deduplication_inventory':{'High52':'already researched in trend_structure_combinations_20261105_v1; excluded','gross_profitability':'already researched in broad_factor_inputs_20261105_v1; excluded','crypto_neg_max_return_7':'existing crypto 7-day log-return factor; equity arithmetic calendar-month MAX is a documented different market/window specification','path_efficiency_63':'existing adjacent trend-continuity hypothesis; measure correlation, do not claim independent mechanism'},
'selection':'Inherit prior 2022 issuer common mask; additionally require MAX,ID,PRET all present and every share class nominal month-end close >=5 USD. Global ranks, no new sector neutralization. MAX_LOW chooses 20 largest -MAX; FIP_CONT chooses 20 lowest ID within top ceil(N/5) PRET issuers. FIP_PRET chooses 20 highest PRET within identical winner pool. Each selected issuer 5%, split equally across fixed share classes, unused slots cash. COMMON_EQ holds all common issuers equally. Issuer CIK ascending resolves exact ties.',
'factor_inputs':'Publisher adjusted-close arithmetic daily return on full XNYS grid; nonordinary corporate-action return dates unknown, propagate through required windows. This approximates total-return input, not CRSP/delisting replication. Nominal OHLC only for account execution.',
'factor_tests':'Native registry and factor_analysis. MAX_LOW on common mask; -ID only within PRET winner pool; PRET control on common mask. Five groups, forward next-month labels from prior frozen source. IC>0.03, IR>0.5, positive ratio>0.55; preserve signed failures. No data-driven sign flip.',
'deduplication_rule':'Report pooled cross-sectional rank correlation vs prior EQ/M12 and native low-volatility63/path-efficiency63; abs correlation >.99 flags duplicate, .90-.99 variant. No return-based parameter selection.',
'portfolio_gate':'Both standard/stress costs and gross/zero claims: full net CAGR > same SPY, maximum drawdown <=35%, seen-2026 excess>0. FIP additionally must beat FIP_PRET. Factor gates required. No live/paper adoption from this seen sample.',
'adaptations':['Prior frozen cohort/common mask, not CRSP full market','Long-only 20-issuer USD cash account, not paper long-short/value-weight decile','FIP monthly rebalance and one-month factor labels, not original six-month overlapping portfolios','Month-end known USD5 price filter, not future opening price; no Compustat negative-book filter available','Publisher total-return approximation and conservative unknown actions; not exact original data'],
'no_rescue':'Two candidates fixed before factor returns. No extra lookbacks, weights, reverse signs or combinations after failure.',
'input_sha256':{str(R/'native_factor_migration_20261106_v1/protocol.json'):sha(R/'native_factor_migration_20261106_v1/protocol.json'),str(R/'earnings_factor_rd_20261106_v1/formation/decisions.json'):sha(R/'earnings_factor_rd_20261106_v1/formation/decisions.json'),str(R/'broad_price_units_20261105_v1/release_subset.parquet'):sha(R/'broad_price_units_20261105_v1/release_subset.parquet'),str(H/'source_manifest.json'):sha(H/'source_manifest.json')},
'independent_oos_verified':False,'paper_admission':False,'real_orders_enabled':False}
for k in ['start','end','warmup_start','initial_cash','costs','claim_assumptions','settlement_dates','rebalance_dates','events','native_contract_differences','assumptions']:p[k]=prior[k]
with (H/'protocol.json').open('x') as f:json.dump(p,f,indent=2,ensure_ascii=False)
print('Frozen before new economic results: MAX_LOW and FIP_CONT')
