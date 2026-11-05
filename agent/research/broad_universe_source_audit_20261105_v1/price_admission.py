"""Conservative price admission. Completeness cannot establish security identity."""
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from .identity_leads import HERE, read, save, sha


def classify(price, anchor, confirmed_wrong_issuer=False):
    reasons = []
    if confirmed_wrong_issuer:
        reasons.append('PROVEN_DIFFERENT_ISSUER_FOR_REUSED_TICKER')
    if price['status'] != 'CANDIDATE_ONLY':
        reasons.append('PRICE_SOURCE_UNAVAILABLE')
    elif not price['has_full_price_coverage']:
        reasons.append('MISSING_OR_INVALID_PRICE_SESSIONS')
    if not anchor.get('issuer_cik'):
        reasons.append('ANCHOR_SECURITY_IDENTITY_UNKNOWN')
    if anchor.get('current_cik_differs') and not confirmed_wrong_issuer:
        reasons.append('ISSUER_CIK_CHANGE_REQUIRES_SUCCESSION_EVIDENCE')
    if not anchor.get('full_research_period_identity_verified'):
        reasons.append('FULL_PERIOD_SECURITY_LIFECYCLE_UNKNOWN')
    if not price.get('nominal_execution_units_verified'):
        reasons.append('NOMINAL_PRICE_AND_SHARE_UNITS_UNKNOWN')
    if price.get('actions', {}).get('splits'):
        reasons.append('VENDOR_SPLIT_EVENTS_REQUIRE_LEGAL_ACTION_CLASSIFICATION')
    if price.get('actions', {}).get('dividends') and not price.get('dividend_payment_dates_available'):
        reasons.append('DIVIDEND_PAYMENT_AVAILABILITY_UNKNOWN')
    return {'admitted': not reasons, 'reasons': reasons,
        'identity_class': 'PROVEN_DIFFERENT_ISSUER' if confirmed_wrong_issuer else 'NOT_FULLY_VERIFIED'}


def run():
    price = read(HERE/'price_coverage.json'); anchors = read(HERE/'anchor_security_links_v2.json')
    evidence = read(HERE/'identity_exception_capture.json')
    for name, receipt in evidence['sources'].items():
        if receipt['http_status'] != 200 or sha(HERE/'identity_exception_sources'/(name+'.html')) != receipt['sha256']:
            raise ValueError('Primary exception evidence is unavailable or changed')
    # Confirmed from filed cover identity and provider metadata, not a name similarity threshold.
    if anchors['members']['PARA']['issuer_cik'] != '0000813828': raise ValueError('Unexpected historical issuer')
    if price['members']['PARA']['provider_name'] != 'Parabolic Technologies, Inc.': raise ValueError('Provider response changed')
    current = read(HERE/'official_capture/company_tickers.json')
    if {str(r['cik_str']).zfill(10) for r in current.values() if r['ticker']=='PARA'} != {'0001826011'}:
        raise ValueError('Current ticker cross-check changed')
    rows = {s: classify(p, anchors['members'][s], s=='PARA') for s,p in price['members'].items()}
    counts = Counter(reason for row in rows.values() for reason in row['reasons'])
    result = {'created_at_utc': datetime.now(timezone.utc).isoformat(),
        'status': 'NOT_ADMITTED_FOR_BROAD_UNIVERSE_ACCOUNT_REPLAY', 'members': rows,
        'counts': dict(counts), 'admitted_securities': sum(r['admitted'] for r in rows.values()),
        'complete_vendor_price_sequences': price['counts']['full_ohlcv_window'],
        'complete_sequences_after_known_wrong_issuer_quarantine': price['counts']['full_ohlcv_window']-1,
        'confirmed_exception': {'symbol':'PARA','historical_issuer_cik':'0000813828',
            'historical_issuer':'Paramount Global','current_issuer_cik':'0001826011',
            'current_issuer':'Parabolic Technologies, Inc.',
            'meaning':'Ticker reuse, not a documented succession of the historical issuer.'},
        'known_vendor_action_counterexample': {'symbol':'GE','vendor_date':'2023-01-04',
            'vendor_split_ratio':'1281:1000','legal_action':'Distribution of GEHC shares, not a 1.281-for-1 GE share split',
            'evidence':'GE_GEHC_spin_announcement and GEHC_spin_information',
            'no_holdings_conversion_inferred':True},
        'sources': {str(HERE/n):sha(HERE/n) for n in ('price_coverage.json','anchor_security_links_v2.json',
            'identity_exception_capture.json','official_capture/company_tickers.json')},
        'code_sha256':sha(Path(__file__)), 'missing_members_dropped':False,
        'factor_returns_calculated':False,'orders_enabled':False}
    save(HERE/'price_admission.json', result)
    print({'admitted_securities':result['admitted_securities'], 'counts':dict(counts)})


if __name__=='__main__': run()
