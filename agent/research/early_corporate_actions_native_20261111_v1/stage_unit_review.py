"""Withhold split-adjusted cash when a later complex unit event is unresolved."""
from decimal import Decimal
from common import HERE, read, save, sha

def main():
    old=HERE/'runtime/inputs_v3';new=HERE/'runtime/inputs_v4';new.mkdir(exist_ok=False)
    meta=read(old/'prepared.json');cfg=read(meta['markets']['US']['base_config'])
    path=HERE.parent/'broad_price_units_20261105_v1/normalization_plan.json'
    histories=read(path)['adjustment_histories_as_published']
    replacements=[];events=[]
    for event in cfg['us_corporate_actions']:
        if event['kind']!='dividend' or not event.get('early_publisher_cash_contract','').startswith('STOCKANALYSIS'):
            events.append(event);continue
        complex_units=[]
        for lead in histories.get(event['symbol'][:-3],[]):
            ratio=Decimal(lead['numerator'])/Decimal(lead['denominator'])
            if event['date']<lead['date']<='2026-11-04' and not (ratio>=2 and ratio==int(ratio)):
                complex_units.append(lead)
        if not complex_units:
            events.append(event);continue
        replacement={'symbol':event['symbol'],'date':event['date'],'kind':'unsupported','terminal':False,'source':event['source'],'reason':'EARLY_CASH_UNIT_COMPLEX_ADJUSTMENT_REQUIRES_PRIMARY_CONFIRMATION','candidate_publisher_cash_amount_not_admitted':event['amount'],'unit_leads_not_share_entitlements':complex_units}
        events.append(replacement);replacements.append({'original':event,'withheld':replacement})
    cfg['us_corporate_actions']=events
    target=new/'base_config.json';save(target,cfg)
    review={'source_prepared_sha256':sha(old/'prepared.json'),'replacements':replacements,'cash_candidate_rows_withheld':len(replacements),'reason':'Inherited integer-forward cash-unit model cannot resolve reverse/compound or fractional future adjustments. Do not knowingly admit AMCR 0.600 as original face cash; old native strategies remained incomplete and prior failures are not rewritten.','native_accounts_run_on_this_stage':0,'all_scores_quotes_universe_costs_and_calendar_unchanged':True}
    save(HERE/'unit_review.json',review)
    meta['markets']['US'].update(base_config=str(target),base_config_sha256=sha(target))
    for p in [path,HERE/'unit_review.json',HERE/'stage_unit_review.py']:
        meta['source_and_input_hashes'][str(p)]=sha(p)
    save(new/'prepared.json',meta);save(new/'protocol.json',read(old/'protocol.json'));save(new/'factor_receipts.json',read(old/'factor_receipts.json'))
    print('UNIT_REVIEW_WITHHELD',len(replacements),'cash candidates; staged inputs_v4, no account result claimed',flush=True)

if __name__=='__main__':main()
