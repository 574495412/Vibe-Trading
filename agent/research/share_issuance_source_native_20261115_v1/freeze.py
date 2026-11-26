"""Freeze source-defined direction and lags before new exposures/diagnostics."""
import ast
from datetime import datetime,timezone
from pathlib import Path
import subprocess

from common import HERE,ROOT,PARENT,read,save,sha


def main():
    assert not(HERE/'protocol.json').exists()
    assert '25 passed'in(HERE/'tests_final.log').read_text()
    parent=read(PARENT/'input_receipt.json')
    for name,digest in parent['sources'].items():assert sha(name)==digest,name
    for name,digest in parent['issuer_file_hashes'].items():assert sha(name)==digest,name
    old=read(HERE.parent/'cs_spread_source_native_20261115_v1/protocol.json')
    paths={k:old['inputs'][k]for k in ['baseline','labels','label_basis_receipt','peer_catalog','base_config']}
    paths.update(parent_input_receipt=dict(path=str(PARENT/'input_receipt.json'),sha256=sha(PARENT/'input_receipt.json')),
        issuer_members=dict(path=str(PARENT/'protocol.json'),sha256=sha(PARENT/'protocol.json')),
        issuer_shares_csv=dict(path=str(PARENT/'inputs/shares.csv'),sha256=sha(PARENT/'inputs/shares.csv')),
        old_NPY=dict(path=str(PARENT/'inputs/NPY.csv'),sha256=sha(PARENT/'inputs/NPY.csv')))
    for r in paths.values():assert sha(r['path'])==r['sha256']
    save(HERE/'related_source_admission.json',dict(
        NetEquityFinance=dict(admitted=False,reason='Kernel subtractsDV in addition toSSTK-PRSTKC,unlike metadata;do not silently zero it or recollect dividends this batch',new_factors=0,accounts=0),
        ShareRepurchase=dict(admitted=False,reason='Read for distinction:actual annual cash-flow indicator is not prior repurchase-intention news event rule;not implemented in this bounded batch',new_factors=0,accounts=0)))
    save(HERE/'source_review.json',dict(commit='9f053398c4995651d822e90d81526d0644c6f3e5',
        three_complete_python_kernels_read=True, reference_code_execution=False, license='GPL2 reference/read-only;no sourcecode copied/imported',
        ShareIss1Y='temp=shrout*cfacshr;calendar lags6/18;percentage difference,not log;source Sign=-1',
        metadata_discrepancy='SignalDoc says SHRout/CFACSHR but kernel multiplies',
        source12monthholding_vs_local_next_month_labels=True, original_paper_fulltext_read=False,
        SEC_adaptation='Latest original known DEI point shares;no CRSP/CFACSHR equivalence;known crossing unit events invalidate pair',
        relation_to_previous='NPY24m already uses disclosed shares;source formula distinct but related;no independence claim'))
    protocol=dict(frozen_at=datetime.now(timezone.utc).isoformat(),before_real_exposures=True,
        head=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
        factor_id='core_neg_share_issuance_1y',source_url='https://github.com/OpenSourceAP/CrossSection/blob/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/Predictors/ShareIss1Y.py',
        source_definition='Negative percentage growth of split-consistent shares at6and18 calendar-month lags;no log/lag tuning',
        inputs=paths,baseline_runs=old['baseline_runs'],gate=old['gate'],
        conditional_strategy=old['conditional_strategy'],target=old['target'],no_rescue=old['no_rescue'],
        source_inputs=dict(raw_companyfacts_and_filings=parent['sources'],old_snapshots=parent['issuer_file_hashes']),
        native_contract='Fresh native latest-report selection,acceptance+1h,DEIwhole-entity point shares,positive integers,exact filed_date/form/accession binding,<=183day age;original endpoint closes+5min;crossing unit eventsUNKNOWN;no multi-listed-class substitute',
        deviations=['SECdisclosed/asof stale shares rather than actualCRSPmonthlyshrout*cfacshr',
                    'Known unit-event veto rather than estimated adjustment factor;event completeness/currentvintage not certified',
                    'Fixed2022US495 and monthly next-month price-onlydiagnostics,not original12monthlongshort source portfolio',
                    'Same share-information class as oldNPY;dedup and common-mask control required'],
        financial_contract='Original USD10000/2023Apr3-2026Sep30/unlevered whole shares/native settlement/monthly42Top10drop1/adaptive budget/original std and2xcosts/allcashdividendsexcluded',
        predictive_calls='3raw+3same-maskbaseline if coverage and dedup pass;no source code or independent account engine',
        new_market_or_SEC_requests=0,new_dividend_or_action_requests=0,goal_complete=False,independent_OOS=False)
    save(HERE/'protocol.json',protocol)
    owners=[ROOT/n for n in ['agent/backtest/loaders/sec_share_issuance.py','agent/backtest/loaders/sec_share_issuance.md',
        'agent/src/factors/zoo/core/neg_share_issuance_1y.py','agent/tests/test_sec_share_issuance.py',
        'agent/tests/factors/test_core_registry.py','agent/src/factors/registry.py','agent/src/factors/factor_analysis_core.py',
        'agent/src/tools/factor_analysis_tool.py','agent/src/tools/sdm_register_tool.py',
        'agent/src/skills/factor-research/SKILL.md','agent/src/skills/strategy-dev-manager/SKILL.md',
        'agent/research/reported_shares_inputs_20261105_v1/build.py','agent/research/reported_shares_inputs_20261105_v1/shares.py',
        'agent/research/broad_universe_source_audit_20261105_v1/financial_coverage.py']]
    catalog=read(paths['peer_catalog']['path']);names={r['peer']for group in ['compared','skipped']for r in catalog[group]}
    owners += [Path(n)for n in names if Path(n).is_file()]
    owners += [HERE.parent/n for n in ['qlib_xgboost_source_native_20261113_v1/runtime/features/features.npz',
        'qlib_xgboost_source_native_20261113_v1/runtime/features/baseline.csv','us_connors_vix_native_20261112_v1/runtime/inputs_full_history/price.csv']]
    owners+=list(HERE.glob('*.py'))+[HERE/'protocol.json',HERE/'source_receipts.json',HERE/'tests_final.log',HERE/'source_review.json']
    owners+=[p for p in(HERE/'references').iterdir()if p.is_file()]
    save(HERE/'implementation_freeze.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),before_real_exposures=True,
        owner_hashes={str(p):sha(p)for p in owners},input_hashes={r['path']:r['sha256']for r in paths.values()}))
    print('FROZEN_SHARE_ISSUANCE',sha(HERE/'protocol.json'),'raw_sourcefiles',len(parent['sources']),flush=True)


if __name__=='__main__':main()
