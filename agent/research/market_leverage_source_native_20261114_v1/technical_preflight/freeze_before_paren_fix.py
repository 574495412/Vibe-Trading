"""Freeze source-positive corporate leverage before new inputs or outcomes."""
from datetime import datetime,timezone
from pathlib import Path
import pandas as pd
from common import HERE,ROOT,read,save,sha

def main():
    assert not(HERE/'protocol.json').exists()
    for r in read(HERE/'source_receipts.json'):assert r['status']==200 and sha(r['path'])==r['sha256']
    doc=read(HERE/'native_document_receipts.json');assert len(doc)==4
    assert all(r['result']['status']=='ok'and not r['result'].get('truncated',False)for r in doc)
    prior=HERE.parent/'cash_productivity_source_native_20261114_v1'
    p=read(prior/'protocol.json');deps=read(prior/'input_dependencies.json')
    source=Path(read(prior/'source_metadata.json')['signal_doc_path']);assert sha(source)=='0ceb11020c2138c2477b732948beaac2e67ccaad8428753e3a79af2bb5ea0178'
    table=pd.read_csv(source);r=table[table.Acronym.eq('Leverage')].iloc[0].to_dict();record={k:None if pd.isna(v)else v for k,v in r.items()}
    assert record['Cat.Signal']=='Predictor'and record['Sign']==1
    save(HERE/'source_metadata.json',dict(commit=p['github_commit'],selected='Leverage',source_sign=1,source_definition=record,signal_doc_path=str(source),signal_doc_sha256=sha(source),primary_publisher_url='https://onlinelibrary.wiley.com/doi/abs/10.1111/j.1540-6261.1988.tb03952.x',publisher_abstract_read=True,full_paper_read=False,controlled_beta_size_regression_reproduced=False,source_python_MVE='mve_permco',legacy_stata_MVE='mve_c',license='GPL2read-only;remote code not imported or executed'))
    save(HERE/'source_selection_audit.json',dict(before_new_stock_factor_scores=True,ChEQ=dict(status='NOT_ADMITTED_INPUT_CONTRACT',cached_issuer_files_schema_checked=501,literal_CommonStockholdersEquity_tag_present_issuers=7,known_historical_states_not_inferred=True,minimum_original_decision_coverage=50,reason='Tag presence gives at most7issuer bound before period/clock checks;total StockholdersEquity or cash holdings cannot replace common equity',new_registry_definitions=0,new_factor_analysis_calls=0,new_accounts=0),existing_research_reused_not_renamed=['fund_roe','fund_gross_profitability','simplifiedDonchian55close adaptation'],Turtle=dict(status='NOT_SELECTED_THIS_PASS',primary_rules_catalog_read=True,full_original_PDF_read=False,source='https://tradingblox.com/originalturtles/originalturtlerules.htm',native_contract_gap='buy-stop,pyramiding,correlation unit limits and futures-to-stock specification need separate work;old close-based variant is not full replication',economic_failure_inferred=False)))
    inputs=p['inputs'].copy();inputs['peer_catalog']=str(prior/'runtime/analysis/deduplication.json')
    deps[inputs['peer_catalog']]=sha(inputs['peer_catalog'])
    for path,h in deps.items():assert sha(path)==h,path
    save(HERE/'input_dependencies.json',deps)
    p.update(study=HERE.name,frozen_at=datetime.now(timezone.utc).isoformat(),stage='Before new total-liabilities admission,stock scores or local economic outcomes',source='https://github.com/OpenSourceAP/CrossSection/blob/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/Predictors/Leverage.py',factor_id='core_market_leverage_proxy',source_sign=1,formula='annual_literal_Liabilities/reported_share_nominal_market_proxy',hypothesis='Source-positive total-liabilities to market equity may predict next-month returns;corporate capital-structure mechanism,not cash productivity sign or threshold rescue',inputs=inputs,source_differences=['Exact selected SECannual/USD literal Liabilities point field and acceptance+1h instead of source Compustat monthlyavailability panel','Explicit nonnegative liabilities includingreportedzero;missing neverzero,no Assets-minus-Equity or debt/currentliability subtag substitution','Unchanged dated reported-share nominal-price market proxy instead of contemporaneous CRSPpermco companymarket equity or legacy mve_c;183day share age andexact quote binding retained','Fixed2022US495/original42decisions/price-only labels,not sourceNYSEpanel or Bhandari controlled beta/size regressions;fullpaper unread'],native_input_contract='Same selected10-K/A accession/form/current330-400dayannualperiod/exact fiscalend/available+1h/max550dayage;onlyus-gaap:Liabilities literalUSDpoint withfinite nonnegativevalue;duplicatesconflict UNKNOWN;no priorfiling/quarter/equityidentity/zero/debtsubtag fallback',no_rescue='No sign,liability semantics,coverage,pricebinding,window,weight,cost,pool,date changes after new scores;retain prior failures and UNKNOWNs'))
    save(HERE/'protocol.json',p)
    print('FROZEN_MARKET_LEVERAGE',len(deps),flush=True)

if __name__=='__main__':main()
