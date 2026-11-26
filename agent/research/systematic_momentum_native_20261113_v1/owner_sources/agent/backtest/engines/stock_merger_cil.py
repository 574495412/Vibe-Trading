"""Opt-in stock merger with whole delivery and an unpaid agent-sale cash right.

The fractional right is not a position or an order. Its actual proceeds and
payment are unknown; gross is an opening-price proxy, zero is a scenario, and
neither can fund purchases. Whole stock delivery remains a research assumption.
"""
from datetime import date, datetime, time, timedelta
from fractions import Fraction
import math
import re
from zoneinfo import ZoneInfo


def _stamp(value):
    try:
        stamp=datetime.fromisoformat(value.replace('Z','+00:00'))
    except (ValueError,AttributeError) as exc:
        raise ValueError('Stock merger requires a timezone-aware completion clock') from exc
    if stamp.tzinfo is None:
        raise ValueError('Stock merger requires a timezone-aware completion clock')
    return stamp


def validate_stock_merger_cil(event, *, us_cash_account, whole_shares):
    if not us_cash_account or not whole_shares or event.get('us_stock_merger_cil_contract') is not True:
        raise ValueError('Stock merger CIL requires a native US whole-share cash account')
    if (event.get('kind')!='merger' or not isinstance(event.get('symbol'),str) or not event['symbol'].endswith('.US')
            or not isinstance(event.get('child'),str) or not event['child'].endswith('.US') or event['child']==event['symbol']):
        raise ValueError('Stock merger CIL requires distinct US parent and successor')
    if any(event.get(key) for key in ('us_known_cash_merger_contract','us_known_mixed_merger_cash_contract','us_contingent_merger_contract','contingent_right')):
        raise ValueError('Stock merger CIL cannot be mixed with fixed cash or contingent rights')
    if (type(event.get('amount')) not in {float,int} or event['amount']!=0 or event.get('cash_currency')!='USD'
            or event.get('payment_status')!='unconfirmed' or event.get('pay_date','missing') is not None
            or event.get('fractional_proceeds_known') is not False or event.get('actual_cash_amount','missing') is not None
            or event.get('cash_fraction_policy')!='agent_sale_unknown_unpaid'):
        raise ValueError('Stock merger CIL requires unknown agent-sale proceeds, USD and explicitly unconfirmed payment')
    n,d=event.get('stock_ratio_numerator'),event.get('stock_ratio_denominator')
    if type(n) is not int or type(d) is not int or min(n,d)<=0 or type(event.get('ratio')) not in {int,float} or event['ratio']!=float(Fraction(n,d)):
        raise ValueError('Exact positive rational stock ratio required')
    for key in ('date','legal_date','last_trade_date'):
        value=event.get(key)
        if not isinstance(value,str) or date.fromisoformat(value).isoformat()!=value:
            raise ValueError('ISO stock merger dates required')
    if not event['last_trade_date']<event['date'] or not event['last_trade_date']<=event['legal_date']<=event['date']:
        raise ValueError('Stock merger legal/trading/processing dates conflict')
    for key in ('source','completion_source','stock_entitlement_source','cash_fraction_source','cash_entitlement_id','availability_source','availability_model'):
        if not isinstance(event.get(key),str) or not event[key].strip():
            raise ValueError('Stock merger needs exact identity, completion, ratio and agent-sale source evidence')
    if (event.get('completion_confirmed') is not True or event.get('broker_delivery_certified') is not False
            or event.get('stock_delivery_model')!='effective_session_then_native_liquidation'):
        raise ValueError('Require completed merger and explicitly modeled whole-share delivery')
    known=_stamp(event.get('completion_available_at'))
    published=_stamp(event.get('completion_published_at'))
    basis=event.get('completion_availability_basis','publication_plus_one_hour')
    if basis=='publication_plus_one_hour':
        if known!=published+timedelta(hours=1):
            raise ValueError('Stock merger availability must include the declared one-hour publication buffer')
    elif basis=='sec_acceptance_exact':
        # Explicit research admission from the completed filing's SEC clock;
        # no historical feed receipt or additional processing delay is claimed.
        accepted=_stamp(event.get('completion_sec_accepted_at'))
        accession=event.get('completion_sec_accession')
        match=re.fullmatch(r'https://www\.sec\.gov/Archives/edgar/data/(\d+)/(\d{18})/[^/]+',event['completion_source'])
        if not isinstance(accession,str) or not re.fullmatch(r'\d{10}-\d{2}-\d{6}',accession) or not match or match[2]!=accession.replace('-',''):
            raise ValueError('Exact SEC clock requires the completed filing accession and original SEC document')
        expected_index=f'https://www.sec.gov/Archives/edgar/data/{match[1]}/{match[2]}/{accession}-index.html'
        digest=event.get('completion_clock_sha256')
        if event['availability_source']!=expected_index or not isinstance(digest,str) or not re.fullmatch(r'[0-9a-f]{64}',digest):
            raise ValueError('Exact SEC clock requires matching SEC index source and frozen evidence hash')
        if known!=accepted or published!=accepted:
            raise ValueError('Exact SEC availability must equal its admitted acceptance timestamp')
    else:
        raise ValueError('Unknown stock merger completion availability basis')
    local=known.astimezone(ZoneInfo('America/New_York'))
    opening=datetime.combine(date.fromisoformat(event['date']),time(9,30),ZoneInfo('America/New_York'))
    if local>opening or local.date()<date.fromisoformat(event['legal_date']):
        raise ValueError('Stock merger completion is not available by the processing open')


def stock_merger_entitlement(event, quantity, session, quote, scenario):
    if session!=event['date'] or scenario not in {'gross','zero'}:
        raise ValueError('Stock merger CIL requires exact processing session and gross/zero scenario')
    if isinstance(quantity,bool) or not math.isfinite(quantity) or quantity<=0 or quantity!=int(quantity):
        raise ValueError('Stock merger CIL requires positive whole parent shares')
    values=[quote.get(name) for name in ('open','high','low','close')]
    if any(type(value) not in {int,float} or not math.isfinite(value) or value<=0 for value in values):
        raise ValueError('Invalid stock merger successor quote')
    op,hi,lo,cl=values
    if hi<max(op,lo,cl) or lo>min(op,hi,cl):raise ValueError('Invalid stock merger successor quote')
    exact=Fraction(int(quantity)*event['stock_ratio_numerator'],event['stock_ratio_denominator'])
    whole=exact.numerator//exact.denominator;frac=exact-whole
    mark=float(frac)*op if scenario=='gross' else 0.
    return dict(cash_entitlement_id=event['cash_entitlement_id'],symbol=event['symbol'],child=event['child'],
                processing_date=session,legal_date=event['legal_date'],parent_quantity=int(quantity),
                whole_child_quantity=whole,fractional_share_equivalent=float(frac),
                fractional_numerator=frac.numerator,fractional_denominator=frac.denominator,
                whole_basis_fraction=float(Fraction(whole)/exact),
                cash_fraction_policy=event['cash_fraction_policy'],cash_currency='USD',
                scenario=scenario,proxy_open_price=op,scenario_mark=mark,
                actual_cash_amount=None,payment_date=None,payment_status='unconfirmed' if frac else 'no_fraction',
                payment_verified=False,spendable_cash=0.,interest_accrued=0.,
                cash_fraction_source=event['cash_fraction_source'],stock_entitlement_source=event['stock_entitlement_source'],
                completion_source=event['completion_source'],availability_source=event['availability_source'],
                completion_available_at=event['completion_available_at'],availability_model=event['availability_model'],
                completion_availability_basis=event.get('completion_availability_basis','publication_plus_one_hour'),
                completion_sec_accepted_at=event.get('completion_sec_accepted_at'),
                completion_sec_accession=event.get('completion_sec_accession'),
                completion_clock_sha256=event.get('completion_clock_sha256'),
                historical_source_vintage_certified=False,broker_delivery_certified=False)
