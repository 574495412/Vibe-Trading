"""Account return-basis conversion only; preserve quotes, scores and noncash events."""
from copy import deepcopy


def exclude_cash_dividends(config):
    if config.get('us_cash_account') is not True or config.get('hk_cash_account',False):
        raise ValueError('This experiment requires the existing US cash contract')
    if config.get('research_account_return_basis') not in (None,'legacy_including_cash_dividends'):
        raise ValueError('Require the original legacy dividend accounting input')
    out=deepcopy(config)
    events=out['us_corporate_actions']
    out['us_corporate_actions']=[e for e in events if e['kind']!='dividend']
    out['research_account_return_basis']='net_price_return_excluding_all_cash_dividends'
    return out
