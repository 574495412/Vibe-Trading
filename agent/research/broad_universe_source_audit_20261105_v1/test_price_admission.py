from .price_admission import classify


def candidate(**extra):
    return dict(status='CANDIDATE_ONLY', has_full_price_coverage=True,
                nominal_execution_units_verified=False, actions={}, **extra)


def test_complete_reused_ticker_is_quarantined():
    result = classify(candidate(), {'issuer_cik':'0000813828'}, True)
    assert not result['admitted']
    assert result['identity_class']=='PROVEN_DIFFERENT_ISSUER'
    assert 'PROVEN_DIFFERENT_ISSUER_FOR_REUSED_TICKER' in result['reasons']


def test_cik_change_is_not_automatically_called_ticker_reuse():
    result = classify(candidate(), {'issuer_cik':'0001364742','current_cik_differs':True})
    assert result['identity_class']=='NOT_FULLY_VERIFIED'
    assert 'ISSUER_CIK_CHANGE_REQUIRES_SUCCESSION_EVIDENCE' in result['reasons']


def test_vendor_split_does_not_establish_legal_share_conversion():
    row = candidate(); row['actions']={'splits':[{'splitRatio':'1281:1000'}]}
    result = classify(row, {'issuer_cik':'0000040545'})
    assert not result['admitted']
    assert 'VENDOR_SPLIT_EVENTS_REQUIRE_LEGAL_ACTION_CLASSIFICATION' in result['reasons']


def test_source_failure_is_retained_even_without_action_events():
    result = classify({'status':'SOURCE_UNAVAILABLE'}, {'issuer_cik':None})
    assert not result['admitted']
    assert 'PRICE_SOURCE_UNAVAILABLE' in result['reasons']
    assert 'ANCHOR_SECURITY_IDENTITY_UNKNOWN' in result['reasons']
