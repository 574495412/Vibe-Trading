"""Native literal gross long-term debt proceeds from a selected SEC annual."""
from datetime import date
import math
import pandas as pd
from backtest.loaders.annual_filing_inputs import _clock,_number

TAG='ProceedsFromIssuanceOfLongTermDebt'


def index_debt_issuance_facts(companyfacts):
    index={}
    node=companyfacts.get('facts',{}).get('us-gaap',{}).get(TAG,{})
    for unit,rows in node.get('units',{}).items():
        for row in rows:
            index.setdefault((row.get('accn'),row.get('end'),row.get('form')),[]).append(dict(row,tag=TAG,unit=unit))
    return index


def annual_debt_issuance_snapshot(selected,index,*,asof,max_age_days=550):
    now=_clock(asof);out=dict(status='UNKNOWN',reason='no_selected_annual',value=None,source_rows=[])
    if type(max_age_days)is not int or max_age_days<1:raise ValueError('Positive annual age required')
    if not selected.get('accession'):return out
    out.update({k:selected[k]for k in ['accession','period_end','filed','form','available_at']})
    if (_clock(selected['available_at'])>now or now-_clock(selected['available_at'])>pd.Timedelta(days=max_age_days)
       or selected['form']not in {'10-K','10-K/A'}or selected['period_end']>str(now.date())):
        return dict(out,reason='unsupported_or_unavailable_selected_annual')
    visible=[]
    for row in index.get((selected['accession'],selected['period_end'],selected['form']),[]):
        try:
            if not row.get('filed')or date.fromisoformat(row['filed'])>now.date():continue
            if not row.get('start'):continue
            length=(date.fromisoformat(row['end'])-date.fromisoformat(row['start'])).days+1
            if not 330<=length<=400:continue
        except(TypeError,ValueError):return dict(out,reason='invalid_annual_flow_period')
        visible.append(row)
    if not visible:return dict(out,reason='missing_literal_annual_gross_longterm_proceeds')
    usd=[r for r in visible if r['unit']=='USD'];out['source_rows']=usd
    if not usd:return dict(out,reason='wrong_proceeds_unit')
    if len({r['start']for r in usd})!=1:return dict(out,reason='conflicting_annual_start')
    values=[_number(r.get('val'))for r in usd]
    if any(v is None or r['filed']!=selected['filed']for r,v in zip(usd,values,strict=True)):
        return dict(out,reason='invalid_value_or_filing_date')
    if len(set(values))!=1:return dict(out,reason='conflicting_gross_proceeds')
    value=values[0]
    try:valid=value>=0 and math.isfinite(float(value))and not(float(value)==0 and value!=0)
    except(ValueError,OverflowError):valid=False
    if not valid:return dict(out,reason='negative_or_unrepresentable_gross_proceeds')
    return dict(out,status='KNOWN_GROSS_LONGTERM_DEBT_ISSUANCE',reason='same_selected_annual_literal_gross_proceeds',
        value=str(value),annual_start=usd[0]['start'])
