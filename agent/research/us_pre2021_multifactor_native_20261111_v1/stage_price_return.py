"""Explicit matched price-return account scenario using native configuration."""
from copy import deepcopy
from collections import Counter
from common import HERE,read,save,freeze,sha


def main():
    source=HERE/'runtime/inputs_account'
    prior=read(source/'prepared.json')
    cfg=read(prior['markets']['US']['base_config'])
    reasons={'EARLY_CASH_DISTRIBUTION_AMOUNT_OR_PAYMENT_SOURCE_UNRESOLVED','EARLY_CASH_UNIT_COMPLEX_ADJUSTMENT_REQUIRES_PRIMARY_CONFIRMATION'}
    omitted=[];retained=[]
    for event in cfg['us_corporate_actions']:
        cash=event['kind']=='dividend' or (event['kind']=='unsupported' and event.get('terminal') is False and event.get('reason') in reasons)
        (omitted if cash else retained).append(event)
    freeze(HERE/'price_return_account_plan.json',dict(reason='User directed effort to economically meaningful strategy results rather than exhaustive dividends/actions',
        original_prepared=str(source/'prepared.json'),original_prepared_sha256=sha(source/'prepared.json'),
        metric='Native net account price-return scenario: all cash dividends excluded consistently for strategies andSPY; not total shareholder return',
        no_cash_dividend_reinvestment=True,unknown_cash_not_certified_zero=True,
        original_failed_accounts_retained=True,non_cash_and_terminal_actions_retained=True,
        frozen_before_new_account_results=True,signals_and_costs_unchanged=True,
        excluded_kinds=['dividend'],excluded_nonterminal_cash_reasons=sorted(reasons),
        original_events=len(cfg['us_corporate_actions']),excluded_events=len(omitted),retained_events=len(retained),
        actual_account_cases=8,production_eligible=False))
    out=HERE/'runtime/inputs_price_return';out.mkdir(exist_ok=False)
    save(out/'excluded_cash_events.json',dict(events=omitted,counts=dict(Counter(e['kind'] for e in omitted)),
        exclusions_are_metric_definition_not_data_resolution=True))
    cfg['us_corporate_actions']=retained
    cfg['research_account_return_basis']='net_price_return_excluding_all_cash_dividends'
    save(out/'base_config.json',cfg)
    amended=deepcopy(read(HERE/'protocol.json'))
    amended['account_return_basis']='Native net price-return excluding all cash dividends, sameSPY contract; no total-return claim'
    amended['limitations'].append('Cash dividends intentionally excluded, including all known and unconfirmed dividends; this is a price-return scenario, not full shareholder total return')
    save(out/'protocol.json',amended)
    info=deepcopy(prior['markets']['US'])
    info.update(base_config=str(out/'base_config.json'),base_config_sha256=sha(out/'base_config.json'))
    updated=deepcopy(prior);updated['markets']['US']=info
    for p in [HERE/'price_return_account_plan.json',out/'protocol.json',out/'excluded_cash_events.json']:
        updated['source_and_input_hashes'][str(p)]=sha(p)
    updated['amended_protocol_sha256']=sha(out/'protocol.json')
    save(out/'prepared.json',updated)
    save(out/'factor_receipts.json',read(source/'factor_receipts.json'))
    print('NATIVE_PRICE_RETURN_SCENARIO',len(omitted),'cash events excluded consistently;',len(retained),'noncash/terminal events retained;8 accounts')


if __name__=='__main__':main()
