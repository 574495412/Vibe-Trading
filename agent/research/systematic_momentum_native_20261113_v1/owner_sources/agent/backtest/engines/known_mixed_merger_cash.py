"""Opt-in fixed USD cash component of a mixed stock/cash US merger.

Share delivery/liquidation retains the native research model. This contract
keeps separately confirmed cash principal locked without certifying custody,
payment, source vintage, or the acquisition's historical dissemination clock.
"""
import math
from backtest.engines.known_cash_merger import validate_known_cash_merger,entitlement as cash_entitlement


def validate_known_mixed_cash(event, *, us_cash_account):
    if (event.get('us_known_mixed_merger_cash_contract') is not True
            or event.get('us_known_cash_merger_contract')
            or not isinstance(event.get('child'),str) or not event['child'].endswith('.US')
            or event['child']==event.get('symbol')
            or not isinstance(event.get('stock_entitlement_source'),str)
            or not event['stock_entitlement_source'].strip()
            or event.get('stock_delivery_model')!='effective_session_then_native_liquidation'
            or event.get('broker_delivery_certified') is not False):
        raise ValueError('known mixed cash requires distinct US child and sourced modeled stock entitlement')
    ratio=event.get('ratio')
    if isinstance(ratio,bool) or not isinstance(ratio,(int,float)) or not math.isfinite(ratio) or ratio<=0:
        raise ValueError('known mixed merger requires positive finite legal stock ratio')
    # Reuse all original completion/identity/USD/payment/clock guards. The
    # cash-only public interface itself continues rejecting every child leg.
    cash=dict(event,child=None,us_known_cash_merger_contract=True)
    validate_known_cash_merger(cash,us_cash_account=us_cash_account)


def entitlement(event,quantity,session):
    claim=cash_entitlement(event,quantity,session)
    child_quantity=quantity*event['ratio']
    if not math.isfinite(child_quantity) or child_quantity<=0:
        raise ValueError('nonfinite known mixed merger stock entitlement')
    claim.update(component='fixed_cash_of_mixed_merger',child=event['child'],
        stock_ratio=event['ratio'],modeled_child_quantity=child_quantity,
        stock_entitlement_source=event['stock_entitlement_source'],
        stock_delivery_model=event['stock_delivery_model'],broker_delivery_certified=False)
    return claim
