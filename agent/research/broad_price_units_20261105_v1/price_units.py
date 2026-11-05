"""Research-only separation of vendor price basis from shareholder entitlements.

A vendor adjustment factor may describe a spin distribution or merger. It must
never be reused as a share-count multiplier. This module only transforms OHLC
prices under an explicitly supplied adjustment history. It does not establish
that history's completeness, restore volume, value rights, or admit a trade.
"""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext
from enum import Enum
from fractions import Fraction
from typing import Mapping, Sequence


class PriceBasis(str, Enum):
    NOMINAL = 'PROVIDER_DECLARED_NOMINAL'
    ADJUSTED_BY_EVENT_FACTORS = 'PROVIDER_EVENT_NORMALIZED_OHLC'
    TOTAL_RETURN = 'TOTAL_RETURN_ADJUSTED'
    UNKNOWN = 'UNKNOWN'


@dataclass(frozen=True)
class VendorPriceAdjustment:
    effective_date: date
    factor: Fraction
    source_reference: str

    def __post_init__(self):
        if type(self.effective_date) is not date or not isinstance(self.factor, Fraction):
            raise TypeError('Adjustment requires a date and exact rational factor')
        if self.factor <= 0 or not self.source_reference:
            raise ValueError('Adjustment requires a positive factor and source reference')


@dataclass(frozen=True)
class RestoredPriceCandidate:
    prices: dict[str, Decimal]
    multiplier: Fraction
    action_history_completeness_verified: bool = False
    execution_admitted: bool = False


def restore_ohlc_under_supplied_history(
    quoted: Mapping[str, Decimal], *, bar_date: date, quote_basis_date: date,
    basis: PriceBasis, adjustments: Sequence[VendorPriceAdjustment],
) -> RestoredPriceCandidate:
    """Reverse price normalization; never change legal holdings or trade clocks.

    A factor effective on the bar's own date is already reflected in that day's
    quote units, so only strictly later factors are reversed. A later economic
    cutoff does not belong here: post-cutoff actions can alter a vendor's old
    quotes, but they must not grant post-cutoff stock or cash to an old account.
    """
    if type(bar_date) is not date or type(quote_basis_date) is not date:
        raise TypeError('Price dates must be dates without invented intraday precision')
    if bar_date > quote_basis_date:
        raise ValueError('Bar is after the stated quote basis')
    if basis not in {PriceBasis.NOMINAL, PriceBasis.ADJUSTED_BY_EVENT_FACTORS}:
        raise ValueError('Unknown or total-return prices cannot be treated as nominal OHLC')
    if set(quoted) != {'open', 'high', 'low', 'close'}:
        raise ValueError('Require exactly OHLC; adjusted close, dividends and volume have different units')
    if any(not isinstance(v, Decimal) or not v.is_finite() or v <= 0 for v in quoted.values()):
        raise ValueError('OHLC must be finite, positive Decimals')
    if not quoted['low'] <= min(quoted['open'], quoted['close']) <= max(quoted['open'], quoted['close']) <= quoted['high']:
        raise ValueError('Invalid OHLC ordering')
    seen = set()
    multiplier = Fraction(1)
    for event in adjustments:
        if not isinstance(event, VendorPriceAdjustment):
            raise TypeError('A legal action or raw vendor dict is not a price adjustment')
        if event.effective_date in seen:
            raise ValueError('Duplicate date: combine vendor factors explicitly before normalization')
        seen.add(event.effective_date)
        if event.effective_date > quote_basis_date:
            raise ValueError('Adjustment is later than this quote vintage')
        if basis == PriceBasis.ADJUSTED_BY_EVENT_FACTORS and event.effective_date > bar_date:
            multiplier *= event.factor
    with localcontext() as context:
        context.prec = 40
        factor = Decimal(multiplier.numerator) / Decimal(multiplier.denominator)
        values = {k: v * factor for k, v in quoted.items()}
    return RestoredPriceCandidate(values, multiplier)
