"""Freeze source admission and one existing ratio's quarterly input study."""
from datetime import datetime,timezone
from pathlib import Path
import pandas as pd
from common import HERE,ROOT,read,save,sha
def main():
    assert not(HERE/'protocol.json').exists()and not(HERE/'runtime').exists()
    assert '55 passed'in(HERE/'tests.log').read_text()
    old=read(HERE.parent/'share_issuance_source_native_20261115_v1/protocol.json')
    inputs={k:old['inputs'][k]for k in ['baseline','labels','label_basis_receipt','peer_catalog','base_config']}
    parent=HERE.parent/'earnings_and_debt_source_native_20261115_v1';raw=read(parent/'runtime_v2/source_dependencies.json')
    for name,h in raw.items():assert sha(name)==h,name
    source=read(parent/'research_protocol.json')['inputs']['issuer_members'];inputs['issuer_members']=source
    for name in ['runtime_v2/monthly_parent_income.csv','research_protocol.json','runtime_v2/source_dependencies.json']:
        path=parent/name;inputs['readiness_'+Path(name).stem]=dict(path=str(path),sha256=sha(path))
    for value in inputs.values():assert sha(value['path'])==value['sha256']
    b=pd.read_csv(inputs['baseline']['path'],index_col=0,parse_dates=True);income=pd.read_csv(inputs['readiness_monthly_parent_income']['path'],index_col=0,parse_dates=True)
    count=(income.reindex(b.index).notna()&b.notna()).sum(axis=1)
    save(HERE/'source_admission.json',dict(
        PS=dict(admitted=False,new_factors=0,new_FA=0,accounts=0,reason='Requires highestBMquintile/currentcommonbookequity and contemporaneousmve_permco/shrout;current source lacks certified series. Kernel missing=>+inf flags and p7 currentEBIT/sale-currentEBIT/lag12sale differ from common score/paper;no silent correction/proxy.'),
        MS=dict(admitted=False,new_factors=0,new_FA=0,accounts=0,reason='LowestBMquintile must precede sparse quarterly/industrymedian/rollingwindows;requires original current equity/SIC2D/quarterly flows and source annual timing. No replacement with broad quality score.'),
        roaq=dict(admitted=False,new_factors=0,new_FA=0,accounts=0,reason='Native parent continuing-income is a local IBQ adaptation and even current numerator upper bound falls below50stocks. No need to construct lagged assets or relax income identity.',minimum_current_income_stocks=int(count.min()),maximum_current_income_stocks=int(count.max()),current_income_stocks_by_month={str(d.date()):int(v)for d,v in count.items()}),
        Cash=dict(admitted_for_input_preparation=True,new_Registry_definitions=0,existing_ratio='fund_cash_to_assets',reason='Distinct quarterly cash+shortterm investment input;existing numerical ratio/zscore reused,not claimed as independent formula. No marketcap required. Actual predictive/account admission remains conditional.')))
    p=dict(frozen_at=datetime.now(timezone.utc).isoformat(),head='915f2713e2d5476a26663c69f32c5a9a1d4bea64',factor_id='fund_cash_to_assets',source_url='https://github.com/OpenSourceAP/CrossSection/blob/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/Predictors/Cash.py',
        hypothesis='Quarterly reported cash+shortterminvestments relative to assets may improve liquidity/precautionary-risk stock ranking;unproven source-inspired local study',
        source_differences=['SEC original acceptance+1h replaces CompustatRDQ','Select latest fiscalreport/amendment including10Kbalancepoints;source monthlyduplicates/rdqsingletondrop not emulated with fake copies','Sourcepublicationmonth+2expiry retained;additional strict fiscalage183 and unknown latest-report binding','Existingfund_cash_to_assets numerical zscore/safe_div transform reusespositive ratio ordering;broadercash+shortterm input explicit versus genericcash-onlynotes','Fixed2022US495/same original baselineeligible pool rather than full CRSP sample;currentcompanyfacts not historicalvintages','SourcepaperPalazzo2012fulltextunread;complete pinned Python/Stata kernels read'],
        fields='Samecurrentquarter/accession/form/fileddate/USDpoint Assets and literalcombinedcashinvestments or twoexplicitdisjointcomponents;zero cash valid,no missingSTI=0;combinedconflict nofallback',
        inputs=inputs,raw_source_hashes=raw,baseline_runs=old['baseline_runs'],gate=old['gate'],target=old['target'],
        conditional_strategy='Only if all gates pass:fixed75%baseline percentile+25%cashratio percentile,same-availabilitybaseline control,missingcash retains baselinepercentile;native original42monthlyTop10drop1/adaptivebudget/std and2xcost accounts',
        predictive_calls='Rawexistingratio andsame-maskbaseline,all42/first21/last21 =6actualFA if coverage anddedup pass',
        financial_contract='USD10000/fixed2022US495/2023Apr3-2026Sep30/unleveredwhole shares/native settlement/originalcosts/allcashdividendsexcluded',
        no_rescue='No sign,dataidentity,publicationexpiry,183age,weights,coverage/predictive/dedupgates,window,holding,stockpool orfees retuned after results',
        new_Registry_definitions=0,new_market_or_SEC_requests=0,new_dividend_or_action_requests=0,independent_OOS=False,goal_complete=False)
    save(HERE/'protocol.json',p)
    owners=[ROOT/n for n in ['agent/backtest/loaders/sec_quarterly_cash.py','agent/backtest/loaders/sec_quarterly_cash.md','agent/backtest/loaders/sec_cash_productivity.py','agent/backtest/loaders/sec_quarterly_income.py','agent/backtest/loaders/sec_quarterly_revenue.py','agent/tests/test_sec_quarterly_cash.py','agent/tests/test_sec_cash_productivity.py','agent/tests/test_sec_quarterly_income.py','agent/src/factors/zoo/fundamental/cash_to_assets.py','agent/src/factors/registry.py','agent/src/factors/base.py','agent/src/factors/factor_analysis_core.py','agent/src/tools/factor_analysis_tool.py','agent/src/skills/factor-research/SKILL.md','agent/src/skills/strategy-dev-manager/SKILL.md','agent/research/reported_shares_inputs_20261105_v1/build.py']]
    catalog=read(inputs['peer_catalog']['path']);names={r['peer']for group in ['compared','skipped']for r in catalog[group]};owners += [Path(n)for n in names if Path(n).is_file()]
    owners += [HERE.parent/n for n in ['qlib_xgboost_source_native_20261113_v1/runtime/features/features.npz','qlib_xgboost_source_native_20261113_v1/runtime/features/baseline.csv','us_connors_vix_native_20261112_v1/runtime/inputs_full_history/price.csv']]
    owners += list(HERE.glob('*.py'))+[HERE/n for n in ['protocol.json','source_admission.json','source_receipts.json','cash_source_receipts.json','tests.log','paper_receipt.json']]+list((HERE/'references').glob('*'))
    save(HERE/'implementation_freeze.json',dict(frozen_at=p['frozen_at'],before_quarterly_cash_exposures_and_economic_results=True,owner_hashes={str(p):sha(p)for p in owners if p.is_file()},input_hashes={v['path']:v['sha256']for v in inputs.values()},raw_source_hashes=raw))
    print('FROZEN_FINANCIAL_CASH',len(raw),sha(HERE/'protocol.json'),flush=True)
if __name__=='__main__':main()
