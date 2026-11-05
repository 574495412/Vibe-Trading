from datetime import datetime, timezone
from decimal import Decimal
from .formation import allocations, restricted


def fixture():
    members = {str(i): ['S' + str(i)] for i in range(12)}
    sectors = {c: 'sector' for c in members}
    issuers = {c: {'values': {'OCFY': str(int(c) - 6), 'Q': str(12 - int(c)),
                            'M12': str(int(c) - 5)}, 'market_value_proxy': str(100 + int(c)),
                   'eligibility_exclusion': None} for c in members}
    return issuers, members, sectors, [s[0] for s in members.values()] + ['SPY', 'QQQ']


def test_strict_positive_trend_retains_cash_slots():
    args = fixture(); result, common, positive, ranks, _ = allocations(*args)
    assert len(common) == 12 and positive == {str(i) for i in range(6, 12)}
    assert Decimal(result['cash_yield_trend_confirmation']['target_gross']) == Decimal('.12')
    assert result['cash_yield_trend_confirmation']['selected_issuers'] == ['11', '10', '9', '8', '7', '6']
    assert Decimal(result['SPY_gross_cash_yield_trend_confirmation']['weights']['SPY']) == Decimal('.12')


def test_signed_yields_are_known_and_missing_is_not_zero():
    args = fixture(); result, common, _, _, _ = allocations(*args)
    assert '0' in common
    args[0]['0']['values']['OCFY'] = None
    _, common, _, _, own = allocations(*args)
    assert '0' not in common and '0' not in own['OCFY'] and '0' in own['Q']


def test_disclosed_restriction_requires_both_clocks():
    r = [{'symbol': 'A', 'effective_date': '2023-03-10', 'research_available_at': '2023-03-17T18:46:56+00:00'}]
    assert not restricted(['A'], datetime(2023, 3, 16, tzinfo=timezone.utc), r)
    assert restricted(['A'], datetime(2023, 3, 31, tzinfo=timezone.utc), r)
    assert not restricted(['B'], datetime(2023, 3, 31, tzinfo=timezone.utc), r)


def test_capitalization_weights_and_equal_weights_use_same_gross():
    args = fixture(); result, _, _, _, _ = allocations(*args)
    cap = result['market_proxy_weight_common']; equal = result['equal_weight_common']
    assert Decimal(cap['weights']['S11']) > Decimal(cap['weights']['S0'])
    assert Decimal(equal['weights']['S11']) == Decimal(equal['weights']['S0'])
    assert Decimal('0') <= Decimal(equal['target_gross']) - Decimal(cap['target_gross']) < Decimal('1e-15')


def test_common_mask_below_sector_minimum_does_not_fill_missing_slots():
    args = fixture()
    for i in range(3): args[0][str(i)]['values']['OCFY'] = None
    result, common, positive, _, _ = allocations(*args)
    assert not common and not positive
    assert Decimal(result['cash_yield_quality_blend']['target_gross']) == 0
    assert Decimal(result['market_proxy_weight_common']['target_gross']) == 0
