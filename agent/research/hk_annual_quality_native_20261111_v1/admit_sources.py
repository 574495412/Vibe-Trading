"""Admit reviewed source fields through native contract; no factor/account returns."""
from copy import deepcopy
import argparse
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path
import sys

import exchange_calendars as xcals
import pandas as pd

from common import HERE, ROOT, read, save, sha


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--batch',required=True);parser.add_argument('--draft',required=True);args=parser.parse_args()
    out = HERE / 'runtime'/args.batch
    out.mkdir(parents=True, exist_ok=False)
    sys.path.insert(0, str(ROOT/'agent'))
    from backtest.loaders.hk_annual_inputs import validate_hk_annual_statement, hk_annual_snapshot_panel
    drafts = HERE/'runtime'/args.draft/'draft_statements.json'
    documents = {r['news_id']:r for r in read(HERE/'capture_sources_v1.json')['documents']}
    records=[];hashes={str(drafts):sha(drafts)};page_receipts=0;checked=0
    for original in read(drafts):
        record=deepcopy(original);doc=documents[record['news_id']]
        assert sha(doc['path'])==record['source_sha256']==doc['sha256']
        hashes[doc['path']]=sha(doc['path']);hashes[doc['text_path']]=sha(doc['text_path'])
        pages={r['page']:r['text'] for r in read(doc['text_path'])}
        for receipt in record['native_page_receipts']:
            assert sha(receipt['path'])==receipt['sha256']
            result=read(receipt['path']);assert result['status']=='ok' and not result['truncated']
            hashes[receipt['path']]=receipt['sha256'];page_receipts+=1
        # Source review: annual consolidated profit, fiscal/total columns and
        # currency/scale have been inspected. Keep the unreviewed drafts intact.
        record.update(source_review_status='reviewed',
                      review_scope='Selected annual consolidated profit/assets rows and year/unit/scope evidence only; not full report audit',
                      reviewer='codex_source_table_review_20261111')
        if record['classification']=='nonfinancial':
            # Draft metadata inferred an unneeded year; remove it rather than
            # asserting a fiscal period for an administrative board notice.
            record.update(period_start=None,period_end=None)
        admitted=validate_hk_annual_statement(record,page_texts=pages,observed_sha256=sha(doc['path']))
        if record['classification']=='annual_financial':
            def number(name):
                f=record['fields'][name];return Fraction(f['display_value'].replace(',',''))*f['scale']
            expected={'fund:roa':float(number('consolidated_profit_after_tax')/number('total_assets')),
                      'fund:asset_growth':float(number('total_assets')/number('previous_total_assets')-1)}
            for key,want in expected.items():
                assert abs(admitted['ratios'][key]-want)<1e-14,(record['news_id'],key)
                checked+=1
        records.append(admitted)
    assert len(records)==81 and sum(r['classification']=='annual_financial' for r in records)==78
    financial=[r for r in records if r['classification']=='annual_financial']
    years={(r['symbol'],r['period_end']) for r in financial};assert len(years)==70
    duplicates=[]
    for key in sorted(years):
        group=[r for r in financial if (r['symbol'],r['period_end'])==key]
        if len(group)>1:
            assert len(group)==2 and group[0]['ratios']==group[1]['ratios']
            assert all(group[0]['fields'][k]['display_value']==group[1]['fields'][k]['display_value'] for k in group[0]['fields'])
            duplicates.append(dict(symbol=key[0],period_end=key[1],news_ids=[r['news_id'] for r in group],
                                   release_times=[r['release_utc'] for r in group],same_financial_values=True))
    assert len(duplicates)==8
    source=ROOT/'agent/research/hk_filing_multifactor_native_20261111_v1/runtime/inputs_v4/prepared.json'
    prepared=read(source);calendar=prepared['markets']['HK']['calendars']['monthly']
    dates=pd.DatetimeIndex(calendar['decisions']);assert len(dates)==69
    exchange=xcals.get_calendar('XHKG',start='2020-12-01',end='2026-10-10')
    clocks=pd.Series([exchange.session_close(day)+pd.Timedelta(minutes=15) for day in dates],index=dates)
    panels={key:pd.DataFrame(index=dates) for key in ['fund:roa','fund:asset_growth']};audits={};counts={}
    for symbol in sorted({r['symbol'] for r in financial}):
        statements=[r for r in records if r['symbol']==symbol]
        result,audit=hk_annual_snapshot_panel(statements,decision_clocks=clocks)
        for key in panels:panels[key][symbol]=result[key]
        audits[symbol]=audit
        counts[symbol]=dict(nonmissing_roa=int(result['fund:roa'].notna().sum()),
                            nonmissing_asset_growth=int(result['fund:asset_growth'].notna().sum()))
        # Prefix causality: exclude later financial reports, do not merely
        # perturb already-computed ratios in a prepared score table.
        split=pd.Timestamp('2024-01-01T00:00:00Z')
        past=clocks.loc[clocks<split]
        prefix=[r for r in statements if pd.Timestamp(r['available_at'])<split]
        prior,_=hk_annual_snapshot_panel(prefix,decision_clocks=past)
        pd.testing.assert_frame_equal(result.loc[past.index],prior)
    for key,frame in panels.items():
        file=out/(key.replace(':','_')+'_monthly.csv');frame.to_csv(file);hashes[str(file)]=sha(file)
    save(out/'statements.json',records);save(out/'monthly_selection_audit.json',audits)
    hashes[str(source)]=sha(source)
    save(HERE/'source_admission.json',dict(
        admitted_at=datetime.now(timezone.utc).isoformat(),source_documents=81,
        annual_financial_disclosures=78,administrative_notices=3,unique_issuer_years=70,
        profit_or_asset_fields=234,independent_fraction_ratio_checks=checked,
        matching_duplicate_disclosures=duplicates,native_page_receipts=page_receipts,
        monthly_decisions=69,monthly_counts=counts,
        missing_monthly_values=sum(int(frame.isna().sum().sum()) for frame in panels.values()),
        availability='Exact HKEX timestamp+1h; decision actual XHKG close+15min',
        native_input_owner='agent/backtest/loaders/hk_annual_inputs.py',
        native_input_owner_sha256=sha(ROOT/'agent/backtest/loaders/hk_annual_inputs.py'),
        statements_path=str(out/'statements.json'),statements_sha256=sha(out/'statements.json'),
        source_hashes=hashes,review_scope='Selected source financial tables, no full-report audit or historical-vintage certification',
        administrative_period_metadata_removed=True,calendar_prefix_causality_passed=True,
        factor_analysis_calls=0,native_accounts=0,independent_oos=False,
        production_eligible=False,orders_submitted=0,services_changed=0,broader_goal_complete=False))
    print('SOURCE_ADMITTED',len(records),'documents;',len(years),'issuer-years;',checked,'independent ratios;',
          sum(int(frame.isna().sum().sum()) for frame in panels.values()),'missing monthly values',flush=True)


if __name__=='__main__':main()
