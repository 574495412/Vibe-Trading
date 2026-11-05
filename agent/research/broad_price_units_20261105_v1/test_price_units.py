"""Behavioral checks for financially material price-unit failure modes."""
from datetime import date
from decimal import Decimal
from fractions import Fraction
import pytest
from research.broad_price_units_20261105_v1.price_units import (
    PriceBasis, VendorPriceAdjustment, restore_ohlc_under_supplied_history,
)


def quote(value):
    return {k: Decimal(value) for k in ('open', 'high', 'low', 'close')}


def event(when, ratio):
    return VendorPriceAdjustment(date.fromisoformat(when), Fraction(ratio), 'frozen-provider-record')


def restore(value, when, actions, basis=PriceBasis.ADJUSTED_BY_EVENT_FACTORS):
    return restore_ohlc_under_supplied_history(quote(value), bar_date=date.fromisoformat(when),
        quote_basis_date=date(2026, 11, 4), basis=basis, adjustments=actions)


def test_split_day_is_not_adjusted_twice():
    actions = [event('2024-06-10', '10')]
    before = restore('120.888', '2024-06-07', actions)
    after = restore('121.79', '2024-06-10', actions)
    assert before.prices['close'] == Decimal('1208.880')
    assert after.prices['close'] == Decimal('121.79')
    # A tenfold holding change and a tenfold inverse price change preserve wealth.
    assert Decimal(10) * Decimal(1200) == Decimal(100) * restore('120', '2024-06-10', actions).prices['close']


def test_post_cutoff_factor_restores_old_price_without_creating_entitlements():
    # Historical quotes normalized after an October spin must be restored even
    # when a research account stops September 30. This result has no holdings.
    restored = restore('11.65', '2026-09-30', [event('2026-10-01', '6.665')])
    assert restored.prices['close'] == Decimal('77.64725')
    assert restored.multiplier == Fraction(1333, 200)
    assert not restored.execution_admitted
    assert not restored.action_history_completeness_verified


def test_mixed_spin_and_reverse_split_vendor_factor_is_only_a_price_factor():
    restored = restore('243.5343475341797', '2026-06-26', [event('2026-06-29', '0.9535')])
    assert abs(restored.prices['close'] - Decimal('232.21')) < Decimal('0.00002')
    # Actual legal old-to-new HON quantity is 1/2, and HONA is another asset.
    assert restored.multiplier != Fraction(1, 2)


def test_nominal_source_is_not_adjusted_a_second_time():
    assert restore('232.21', '2026-06-26', [event('2026-06-29', '0.9535')], PriceBasis.NOMINAL).prices['close'] == Decimal('232.21')


def test_multiple_factors_preserve_exact_ratios_and_event_boundary():
    actions = [event('2023-01-04', '1281/1000'), event('2024-04-02', '1253/1000')]
    assert restore('100', '2023-01-03', actions).prices['close'] == Decimal('160.5093')
    assert restore('100', '2023-01-04', actions).prices['close'] == Decimal('125.3')


def test_unknown_total_return_and_wrong_fields_cannot_enter_execution_prices():
    for basis in (PriceBasis.UNKNOWN, PriceBasis.TOTAL_RETURN):
        with pytest.raises(ValueError):
            restore('100', '2024-01-01', [], basis)
    with pytest.raises(ValueError):
        restore_ohlc_under_supplied_history({'adj_close': Decimal('100')}, bar_date=date(2024, 1, 1),
            quote_basis_date=date(2026, 11, 4), basis=PriceBasis.NOMINAL, adjustments=[])


def test_duplicate_inconsistent_vintage_and_invalid_values_are_rejected():
    with pytest.raises(ValueError):
        restore('100', '2024-01-01', [event('2024-06-10', '10'), event('2024-06-10', '10')])
    with pytest.raises(ValueError):
        restore('100', '2024-01-01', [event('2026-11-05', '2')])
    for value in ['0', '-1', 'NaN', 'Infinity']:
        with pytest.raises(ValueError):
            restore(value, '2024-01-01', [])


def test_raw_legal_action_dict_cannot_accidentally_set_price_basis():
    with pytest.raises(TypeError):
        restore('100', '2024-01-01', [{'effective_date': date(2024, 4, 1), 'shares_per_old_share': '0.25'}])
