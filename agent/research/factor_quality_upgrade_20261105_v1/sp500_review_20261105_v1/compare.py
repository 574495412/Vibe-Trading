"""Read-only broad-market benchmark addendum; no strategy or account changes."""
from datetime import datetime, timezone
from decimal import Decimal, ROUND_FLOOR, localcontext
from pathlib import Path
import hashlib
import json

import numpy as np
import pandas as pd
import exchange_calendars as xcals

HERE = Path(__file__).resolve().parent
PARENT = HERE.parent
DATA = Path('/Users/chrise/GitHub/TradingAgents/data/research/equities_hkus_20261024_v006')
D = Decimal


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(name, value):
    with (HERE/name).open('x') as f:
        json.dump(value,f,indent=2,sort_keys=True,allow_nan=False)
        f.write('\n')


def metrics(values):
    high=D(100000); worst=D(0)
    for val in values:
        high=max(high,val); worst=max(worst,1-val/high)
    return {'return':str(values[-1]/D(100000)-1),'max_close_drawdown':str(worst),
            'final_nav':str(values[-1]),'sessions':len(values)}


def annual(values, dates):
    previous=D(100000); result={}
    for year in ('2023','2024','2025','2026'):
        rows=[v for v,t in zip(values,dates) if t.startswith(year)]
        result[year]=str(rows[-1]/previous-1); previous=rows[-1]
    return result


def run():
    path=DATA/'SPY.US.csv'; manifest=json.loads((DATA/'manifest.json').read_text())
    assert sha(path)==manifest['symbols']['SPY.US']['sha256']
    vendor=DATA/manifest['symbols']['SPY.US']['vendor_file']
    assert sha(vendor)==manifest['symbols']['SPY.US']['vendor_sha256']
    source_paths=[path,vendor,DATA/'manifest.json',PARENT/'results/summary.json',
                  PARENT/'results/base__conservative_profitability/daily_curve.json',
                  PARENT/'protocol.json',PARENT/'completion.json',Path(__file__)]
    sources={str(p):sha(p) for p in source_paths}
    save('registration.json',{'registered_at_utc':datetime.now(timezone.utc).isoformat(),
        'purpose':'Add the omitted broad-market hurdle at the user request; not a new factor search.',
        'sources':sources,'window':['2023-01-03','2026-09-30'],'previous_close':'2022-12-30',
        'references':['SPY gross dividend-reinvested close-to-close reference',
                      'SPY gross dividend-reinvested first-open reference',
                      'SPY full-budget buy-and-hold with the original cost scenario, 30% dividend haircut, no reinvestment'],
        'difference':'Full-equity benchmark vs candidate average actual gross near77.4%; not matched risk.',
        'fee_bps':'30','minimum_fee':'1','slippage_bps':'10','capital':'100000',
        'dividend_cash_payment':'Not imputed; net claims included in NAV but never reinvested.',
        'actual_trading':False,'new_candidate_parameters':0})
    frame=pd.read_csv(path,index_col='date',parse_dates=['date']).loc['2022-12-30':'2026-09-30']
    expected=xcals.get_calendar('XNYS',start='2022-12-01',end='2026-10-01').schedule.loc['2022-12-30':'2026-09-30'].index
    assert frame.index.equals(expected) and frame.index.is_unique
    assert (frame['split']==0).all() and (frame['dividend']>=0).all()
    assert np.isfinite(frame.to_numpy()).all()
    assert (frame[['open','high','low','close','volume']]>0).all().all()
    assert (frame.high>=frame[['open','close','low']].max(axis=1)).all()
    assert (frame.low<=frame[['open','close','high']].min(axis=1)).all()
    data=frame.iloc[1:]; dates=[str(d.date()) for d in data.index]
    candidate_rows=json.loads((PARENT/'results/base__conservative_profitability/daily_curve.json').read_text())
    assert dates==[r['date'] for r in candidate_rows]
    candidate=[D(r['nav']) for r in candidate_rows]
    parent=json.loads((PARENT/'results/summary.json').read_text())
    summary=next(x for x in parent['accounts'] if x['strategy']=='conservative_profitability' and x['cost']=='base')
    calc=metrics(candidate)
    assert abs(D(calc['return'])-D(summary['net_nav']['return']))<D('1e-20')
    assert abs(D(calc['max_close_drawdown'])-D(summary['net_nav']['max_close_drawdown']))<D('1e-20')
    previous=D(str(frame.iloc[0].close)); shares=D(100000)/previous; gross=[]
    for day,row in data.iterrows():
        close,dividend=D(str(row.close)),D(str(row.dividend))
        shares*=1+dividend/close  # idealized fractional ex-date reinvestment
        gross.append(shares*close)
    first=data.iloc[0]; assert D(str(first.dividend))==0
    opening_gross=[v*previous/D(str(first.open)) for v in gross]
    vector=((frame.close+frame.dividend)/frame.close.shift()).iloc[1:].cumprod()*100000
    assert max(abs(float(a)-b) for a,b in zip(gross,vector))<1e-7
    requested=(D(100000)/previous).to_integral_value(rounding=ROUND_FLOOR)
    fill_price=D(str(first.open))*D('1.001')
    quantity=min(requested,(D(100000)/(fill_price*D('1.003'))).to_integral_value(rounding=ROUND_FLOOR))
    fee=max(D(1),quantity*fill_price*D('.003'))
    cash=D(100000)-quantity*fill_price-fee
    assert cash>=0 and quantity<=D(str(frame.iloc[0].volume))*D('.001')
    claim=D(0); hold=[]; daily=[]; actual_gross=[]
    for i,(day,row) in enumerate(data.iterrows()):
        claim+=quantity*D(str(row.dividend))*D('.7')
        market=quantity*D(str(row.close)); value=cash+market+claim
        hold.append(value);actual_gross.append(market/value)
        daily.append({'date':dates[i],'candidate_net_nav':str(candidate[i]),'SPY_gross_close_reference':str(gross[i]),
            'SPY_gross_first_open_reference':str(opening_gross[i]),'SPY_costed_hold_nav':str(value),
            'SPY_quantity':str(quantity),'SPY_cash':str(cash),'SPY_market_value':str(market),
            'SPY_nonspendable_net_dividend_claim':str(claim)})
    vector_hold=float(cash)+float(quantity)*data.close+float(quantity)*data.dividend.cumsum()*.7
    assert max(abs(float(a)-b) for a,b in zip(hold,vector_hold))<1e-7
    official={'2023':'0.2629','2024':'0.2502','2025':'0.1788','2026_through_September30':'0.1275'}
    linked=D(1)
    for value in official.values():linked*=1+D(value)
    result={'computed_at_utc':datetime.now(timezone.utc).isoformat(),
        'candidate':calc|{'annual_returns':annual(candidate,dates),'average_actual_gross':summary['average_actual_gross']},
        'SPY_gross_close_reference':metrics(gross)|{'annual_returns':annual(gross,dates),'meaning':'100% gross fractional reinvestment reference, prior close start; not an executable account.'},
        'SPY_gross_first_open_reference':metrics(opening_gross)|{'meaning':'Same first-open boundary as model account; no trading fees or dividend tax.'},
        'SPY_costed_hold':metrics(hold)|{'annual_returns':annual(hold,dates),'requested_shares':str(requested),
            'filled_shares':str(quantity),'cash':str(cash),'entry_fee':str(fee),
            'entry_slippage':str(quantity*D(str(first.open))*D('.001')),'end_dividend_claim':str(claim),
            'average_actual_gross':str(sum(actual_gross)/len(actual_gross)),
            'return_less_hypothetical_exit_fee':str((hold[-1]-max(D(1),quantity*D(str(data.iloc[-1].close))*D('.003')))/D(100000)-1),
            'meaning':'Static one-buy accounting model. No native-engine replay or actual ETF fills claimed. Unfilled initial quantity canceled; no later rebalancing.'},
        'official_SP500_calendar_reference':{'rounded_period_total_returns':official,'linked_approximate_return':str(linked-1),
            'sources':['https://www.spglobal.com/spdji/en/documents/commentary/market-attributes-us-equities-202512.pdf',
                       'https://www.ssga.com/us/en/intermediary/etfs/state-street-spdr-sp-500-etf-trust-spy'],
            'meaning':'Compounded individually published rounded percentages, not exact daily index account or 2023 first-open entry.'},
        'verification':{'calendar_sessions':len(data),'source_hashes_unchanged':all(sha(Path(p))==s for p,s in sources.items()),
            'decimal_vs_vectorized_daily_values':'PASS','candidate_dates_and_metrics':'PASS','negative_cash_or_missing_rows':False},
        'conclusion':'The candidate underperforms the full-equity broad-market references and has a larger close drawdown. No verified broad-market advantage.',
        'matched_risk_analysis_completed':False,'existing_admissions_changed':False,'orders_enabled':False}
    assert result['verification']['source_hashes_unchanged']
    save('daily_values.json',daily);save('result.json',result)
    print(json.dumps(result,indent=2))


if __name__=='__main__':
    with localcontext() as ctx:
        ctx.prec=50
        run()
