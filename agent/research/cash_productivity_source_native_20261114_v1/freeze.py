"""Freeze one source candidate and the original economic contract before inputs."""
from datetime import datetime,timezone
import pandas as pd
from common import HERE,ROOT,read,save,sha

def main():
    assert not(HERE/'protocol.json').exists()
    refs=read(HERE/'source_receipts.json');assert len(refs)==5
    for r in refs:assert sha(r['path'])==r['sha256']
    assert all(r['status']==200 for r in refs if not r['path'].endswith('.pdf'))
    docs=read(HERE/'native_document_receipts.json');assert len(docs)==4
    assert all(r['result']['status']=='ok'and not r['result'].get('truncated',False)for r in docs)
    original=HERE.parent/'equity_factor_learning_20261106_v1/sources/OpenSourceAP__CrossSection/SignalDoc.csv'
    assert sha(original)=='0ceb11020c2138c2477b732948beaac2e67ccaad8428753e3a79af2bb5ea0178'
    t=pd.read_csv(original);record=t[t.Acronym.eq('CashProd')].iloc[0].to_dict()
    clean={k:None if pd.isna(v)else v for k,v in record.items()}
    assert clean['Cat.Signal']=='Predictor'and clean['Sign']==-1
    save(HERE/'source_metadata.json',dict(commit='9f053398c4995651d822e90d81526d0644c6f3e5',selected='CashProd',sign=-1,source_definition=clean,signal_doc_path=str(original),signal_doc_sha256=sha(original),primary_paper_read=False,paper_attempt_status=refs[-1]['status'],source_python_uses='mve_permco',legacy_stata_uses='mve_c',source_code_not_imported_or_executed=True,license='GPL2 source read-only;local formula and native implementation',NOA_source_review='Not selected:requires literal dc/deferred charges and prior calendar-year monthly assets;not interchangeable with short-term debt or current assets. No NOA inputs/scores/return claims.'))
    inputs={k:str(ROOT/v)for k,v in read(HERE.parent/'intangible_source_native_20261113_v1/protocol.json')['inputs'].items()}
    inputs.update(nominal=str(HERE.parent/'intangible_source_native_20261113_v1/runtime/nominal_decision_close.csv'),peer_catalog=str(HERE.parent/'capex_growth_source_native_20261114_v1/runtime/analysis/deduplication.json'))
    dependencies={str(original):sha(original)}
    for p in inputs.values():
        if __import__('pathlib').Path(p).is_file():dependencies[p]=sha(p)
    for path in __import__('pathlib').Path(inputs['financial_source_root']).glob('*.json'):
        dependencies[str(path)]=sha(path)
        for raw,h in read(path)['sources'].items():assert sha(raw)==h,raw;dependencies[raw]=h
    save(HERE/'input_dependencies.json',dependencies)
    save(HERE/'protocol.json',dict(study=HERE.name,frozen_at=datetime.now(timezone.utc).isoformat(),stage='Before new cash/asset admission,stock scores or local economic outcomes',github_commit='9f053398c4995651d822e90d81526d0644c6f3e5',source='https://github.com/OpenSourceAP/CrossSection/blob/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/Predictors/CashProd.py',factor_id='core_cash_productivity_market_proxy',source_sign=-1,formula='-(reported_share_nominal_market_proxy-annual_Assets)/annual_cash_and_shortterm_investments',hypothesis='Lower source-defined cash productivity may predict next-month price returns;new balance-sheet valuation mechanism,not a sign/window rescue of previous failures',inputs=inputs,source_differences=['Exact selected SECannual/USD point fields and acceptance+1h instead of Compustat calendar-availability panel','Literal cash+shortterm investments or sum of both explicit disjoint components;missing investments never zero,invalid combined tag never fallback,reported direct/component conflict UNKNOWN','Existing dated reported-share market proxy rather than contemporaneous CRSPpermco firm equity or legacy mve_c;exact original nominal-price binding and183day shares guards unchanged','Fixed2022US495 and42monthly decisions/price-only labels;not original paper or source long-short portfolio replication','2006conference-paper request503;full2009paper unread;source-code arithmetic alone audited'],native_input_contract='Same selected10-K/A accession/form,current330-400day annualperiod/exact fiscalend;USDnonnegative point Assets/cash/investments;Assets>0,0<CHE<=Assets;max550day disclosureage;no restrictedcash/quarterly/oldfiling/debt/PPE/zero substitution',predictive_gate=dict(IC_gt=.03,IR_gt=.5,positive_IC_fraction_gt=.55,min_dates_all=24,min_dates_half=12,min_stocks_each_original_decision=50),dedup_gate=dict(mean_abs_shared_Pearson_gt=.99,min_dates=20,min_stocks=30),account_contract='Only after input,predictive anddedup admission:originalUSD10k/fixed2022US495/2023Apr3-2026Sep30/whole-share no leverage/monthly42 Top10drop1/adaptive0.5-1/originalsettlement/noncash-event exclusions/allcashdividendsexcluded/commission_rate0.003,minUSD1,slippage0.001;stress all2x. Baseline reproduction,75/25baseline/newpercentile blend and75/25same-mask neutral controls in both costs. UNKNOWNnewfactor may fallbackbaseline only,not fit failure. Actual native hypothesis/config/SignalEngine/backtest/link/bench required.',no_rescue='No sign,field semantics,coverage threshold,window,formula,weights,cost,pool,date changes after new scores;retain failures and UNKNOWNs',storage=dict(minimum_free_bytes=1024**3,maximum_study_bytes=256*1024**2),new_market_requests=0,new_financial_sec_requests=0,new_dividend_action_requests=0,new_accounts=0,new_benches=0,goal_complete=False))
    print('FROZEN_CASH_PRODUCTIVITY_SOURCE',len(dependencies),flush=True)

if __name__=='__main__':main()
