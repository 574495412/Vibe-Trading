"""Explicit historical research quote grid,not a venue/broker tick certificate."""
from datetime import date
from decimal import Decimal, ROUND_FLOOR, ROUND_CEILING, InvalidOperation
import math

PROFILE='US_COMMON_MIN_QUOTE_REFERENCE_2011_20260930'

class USQuoteReference:
    """Common displayed-price reference for a frozen historical research window.

    Regulatory permission is not proof any venue accepted a particular order.
    Execution/slippage prices are not forced to this quotation-reference grid.
    """
    def __init__(self,session):
        try:day=session if type(session)is date else date.fromisoformat(session)
        except(TypeError,ValueError):raise ValueError('Exact quote-reference session date required')from None
        if not date(2011,2,11)<=day<=date(2026,9,30):raise ValueError('UNKNOWN_US_QUOTE_REFERENCE_DATE')
        self.session=day

    def boundary(self,value,side):
        if side not in ('above','below'):raise ValueError('Explicit above/below quote direction required')
        if isinstance(value,bool)or not isinstance(value,(int,float,Decimal)):raise ValueError('Numeric quote boundary required')
        try:n=Decimal(str(value))
        except InvalidOperation:return math.nan
        if not n.is_finite()or n<=0:return math.nan
        # An order immediately below $1 belongs to the sub-dollar grid,even if
        # the previous boundary is exactly $1. The order price governs the tier.
        quantum=Decimal('.01')if n>1 or (side=='above'and n==1)else Decimal('.0001')
        rounding=ROUND_FLOOR if side=='above'else ROUND_CEILING
        units=(n/quantum).to_integral_value(rounding=rounding)+(1 if side=='above'else-1)
        level=units*quantum
        return float(level)if level>0 else math.nan
