"""Freeze two transparent universe adaptations and matched components before returns."""
from datetime import datetime, timezone
import os
import sys

from common import HERE, ROOT, RESEARCH as R, read, save, sha

if (HERE / 'protocol.json').exists():
    raise SystemExit('Protocol already frozen')
old = read(R / 'native_factor_migration_20261106_v1/protocol.json')
issuer = read(R / 'earnings_factor_rd_20261106_v1/protocol.json')
ipg = read(HERE / 'sources/ipg_receipt.json')
assert ipg['status'] == 200 and sha(HERE / 'sources/ipg_completion.html') == ipg['sha256']
assert '0.344' in (HERE / 'sources/ipg_completion.txt').read_text()
events = [dict(e) for e in old['events']]
for e in events:
    if e['symbol'] == 'IPG.US' and e['kind'] == 'unsupported':
        e.update(kind='merger', child='OMC.US', ratio=.344, amount=0.,
                 source=ipg['url'], source_sha256=ipg['sha256'],
                 model='Date-only completion Nov26 modeled at next session Nov28; '
                 'delivery then, sell incremental OMC including fraction next open. '
                 'This is not authenticated custody or actual fractional cash-in-lieu.')
        e.pop('reason')
sources = [R / 'native_factor_migration_20261106_v1/protocol.json',
           R / 'earnings_factor_rd_20261106_v1/protocol.json',
           R / 'earnings_factor_rd_20261106_v1/formation/decisions.json',
           R / 'broad_price_units_20261105_v1/nominal_price_candidates.parquet',
           R / 'broad_price_units_20261105_v1/release_subset.parquet',
           R / 'reported_shares_inputs_20261105_v1/price_events.json',
           R / 'quarterly_earnings_inputs_20261105_v1/features.json',
           R / 'factor_etf_combinations_20261105_v1/data.json',
           HERE / 'sources/method_card.txt', HERE / 'sources/ipg_receipt.json',
           R / 'sue_native_20261106_v1/prepared.json']
factor_files = [ROOT / ('agent/src/factors/zoo/core/equity_' + name + '.py')
                for name in ['lowvol36m', 'mom12m', 'npy24m']]
save(HERE / 'protocol.json', {
    'frozen_at_utc': datetime.now(timezone.utc).isoformat(),
    'source_url': 'https://papers.ssrn.com/sol3/papers.cfm?abstract_id=3145152',
    'scope': 'SEC fixed2022-cohort adaptation of Conservative Formula, not CRSP/original1000 replication',
    'start': '2023-04-03', 'end': old['end'], 'warmup_start': '2023-03-31',
    'initial_cash': 10000, 'costs': old['costs'], 'claim_cases': ['gross', 'zero'],
    'issuer_members': issuer['issuer_members'],
    'unlinked_labels_retained': issuer.get('unlinked_labels_retained', []),
    'names': ['CF100', 'CF10P', 'LOWVOL10P', 'MOM10P', 'NPY10P', 'COMMON_EQ', 'SPY', 'MTUM', 'QQQ', 'INCUMBENT'],
    'factor_ids': {'LOWVOL': 'core_equity_lowvol36m', 'MOM': 'core_equity_mom12m', 'NPY': 'core_equity_npy24m'},
    'selection': 'Quarterly Mar/Jun/Sep/Dec lastsession, close+5min, nextsessionopen. '
    'Common pool requires all3 finite components, singlelistedclass, nonexpired positive quote and no known lifecycle exclusion. '
    'Select ceil(half pool) lowest36monthvol; withinhalf average descending NPY/MOM ranks. '
    'CF100 top100 (require at least100 available); CF10P ceil(10% of fullcommonpool) fromsamehalf. '
    'LOWVOL10P/MOM10P/NPY10P choose same10% count by singlecomponent fromfullcommonpool. '
    'COMMON_EQ holds wholecommonpool. Equal issuerweights, CIK ties, no sector neutrality or positive momentum cutoff.',
    'formulas': {'LOWVOL': '-std0(last36monthly adjustedprice returns capped at+500%)',
                 'MOM': 'adjustedprice[t-1month]/adjustedprice[t-12months]-1; complete13prices',
                 'NPY': 'trailing12calendar-month publisherdividends/currentpublisherclose +1 - currentSECshares/mean(last24monthlySECshares,includingcurrent)'},
    'shares': 'Reuse native researched DEI selector: latest reportDate then accepted+1hour; '
    'point entitywide shares, observe date reportDate..fileddate, <=183days old; no latest-report fallback or weightedaverage shares. '
    'All24monthly snapshots required. Any alreadyeffective publisher unit event since earliest share observation ->unknown; no guessed normalization. '
    'Current captured companyfacts with accession clocks, not historical API snapshots or exhaustive original filing authentication.',
    'dividends': 'Publisheradjusted dividends and publisherclose use samecurrentbasis; no unit event in admitted24monthwindow. '
    'Require complete daily rows within last12calendar-monthends. Published explicit zero is assumed no distribution for this research; '
    'not independently issuer-certified zero or historical API data. No future dividend used. Actual account cash uses prior admitted event records.',
    'events': events, 'settlement_dates': old['settlement_dates'],
    'rebalance_dates': [d for d in old['rebalance_dates'] if d >= '2023-04-03'],
    'quarterly_rebalance_dates': [d for d in old['rebalance_dates'] if d >= '2023-04-03' and int(d[5:7]) in [1,4,7,10]],
    'account': 'Same native US10000 cash whole-share sell-first settledcash account as prior batch; '
    'completebuyallocation; final liquidation; grossdividends before withholding; nointerest/tax/capacity. '
    'Stock strategies quarterly; ETF/currentstrategy controls retain monthly schedule. '
    'Existing source-defined corporateaction assumptions retained plus pre-frozen IPG exchange adaptation.',
    'assumptions': old['assumptions'],
    'comparison': 'Samewindow netcalendarCAGR and maxDD<=35%; no forward or OOS prerequisite. '
    'Report underinvestment of100positions at10000capital. No retuning after results.',
    'history_seen': 'Prior SUE/EQ/FIP/momentum failures and ETF outcomes known; no newCF signals or returns computed before freeze.',
    'input_sha256': {str(p): sha(p) for p in sources},
    'factor_code_sha256': {str(p): sha(p) for p in factor_files},
    'orders_enabled': False,
})
sys.path.insert(0, str(ROOT / 'agent'))
os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS'] = str(HERE)
from src.tools.doc_reader_tool import DocReaderTool  # noqa: E402
import json  # noqa: E402
save(HERE / 'source_ingestion.json', {
    'method_card': json.loads(DocReaderTool().execute(file_path=str(HERE / 'sources/method_card.txt'))),
    'source_scope': 'Native reader ingested paraphrased source card; original method section read via web-index extraction. PDF inaccessible; shell HTML is not fulltext.',
})
print('Frozen10account definitions, two costs, two receivable cases; no signal returns seen')
