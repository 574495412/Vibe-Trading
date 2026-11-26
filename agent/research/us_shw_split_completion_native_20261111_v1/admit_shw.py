"""One proven input admission, using the existing native integer-split schema."""
from copy import deepcopy
import pandas as pd


def admit_shw(config, proof):
    if not (proof['symbol']=='SHW.US' and proof['ratio']==3 and proof['announcement_date']=='2021-02-03'
            and proof['record_date']=='2021-03-23' and proof['distribution_date']=='2021-03-31'
            and proof['trading_basis_date']=='2021-04-01' and proof['source']
            and pd.Timestamp(proof['available_at'])<pd.Timestamp('2021-04-01T09:30:00-04:00')):
        raise ValueError('Exact sourced SHW terms and earlier availability model required')
    events=config['us_corporate_actions']
    indexes=[i for i,e in enumerate(events) if e['symbol']=='SHW.US' and e['date']=='2021-04-01']
    if len(indexes)!=1:raise ValueError('Require exactly one original SHW event')
    original=events[indexes[0]]
    if not (original['kind']=='unsupported' and original.get('vendor_price_factor')==3
            and original.get('reason')=='EARLY_VENDOR_PRICE_ADJUSTMENT_NOT_LEGAL_ENTITLEMENT'):
        raise ValueError('Require the exact original unsupported price-factor event')
    event=dict(proof,symbol='SHW.US',date='2021-04-01',kind='split',ratio=3.,priority=0,
               entitlement_basis='issuer_declared_two_additional_shares_per_share',
               custody_delivery_certified=False,historical_dissemination_certified=False)
    result=deepcopy(config);result['us_corporate_actions'][indexes[0]]=event
    return result
