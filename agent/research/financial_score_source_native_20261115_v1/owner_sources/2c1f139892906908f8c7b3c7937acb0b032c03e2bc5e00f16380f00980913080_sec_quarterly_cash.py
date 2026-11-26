"""Native selected-quarter point cash/investments and assets admission.

Source-inspired input extension, not Compustat, exact RDQ or account math.
"""
import pandas as pd
from backtest.loaders.sec_cash_productivity import TAGS,index_cash_productivity_facts,_point
from backtest.loaders.sec_quarterly_revenue import FORMS

def quarterly_cash_records(metadata,companyfacts):
    index=index_cash_productivity_facts(companyfacts);result=[];seen=set()
    for item in metadata:
        form=item.get('form')
        if form not in FORMS or not item.get('reportDate'):continue
        accession=item['accessionNumber']
        if accession in seen:raise ValueError('Unique original accession required')
        seen.add(accession);end=pd.Timestamp(item['reportDate']);known=pd.Timestamp(item.get('acceptanceDateTime'));filed=item.get('filingDate')
        if pd.isna(end)or end.tzinfo is not None or pd.isna(known)or known.tzinfo is None or not filed:
            raise ValueError('Original report/filing dates and aware acceptance required')
        available=known.tz_convert('UTC')+pd.Timedelta(hours=1)
        if available.date()<end.date():raise ValueError('Fiscal report cannot become known before its endpoint')
        fields={}
        for tag in TAGS:
            rows=index.get((accession,str(end.date()),form,tag),[])
            if any(r.get('filed')!=filed for r in rows):
                fields[tag]=dict(status='filing_date_mismatch',value=None,source_rows=rows,unit='USD')
            else:fields[tag]=_point(rows,available)
        asset,combined,cash,invest=[fields[tag]for tag in TAGS];value=None;reason='unknown_or_nonpositive_assets';method=None
        if asset['status']=='known'and float(asset['value'])>0:
            from decimal import Decimal
            a=Decimal(asset['value']);amount=None;reason='missing_explicit_cash_investments'
            if combined['status']!='missing':
                if combined['status']=='known':amount=Decimal(combined['value']);method='literal_combined'
                else:reason='invalid_literal_combined'
                if amount is not None and cash['status']==invest['status']=='known'and amount!=Decimal(cash['value'])+Decimal(invest['value']):
                    reason='combined_components_disagree';amount=None
            elif cash['status']==invest['status']=='known':
                amount=Decimal(cash['value'])+Decimal(invest['value']);method='two_explicit_components'
            if amount is not None:
                if 0<=amount<=a:value=str(amount);reason=None
                else:reason='cash_investments_exceed_assets'
        result.append(dict(accession=accession,form=form,filed=filed,period_end=str(end.date()),available_at=available.isoformat(),
            status='AVAILABLE'if value is not None else'UNKNOWN',reason=reason,fields=fields,
            cash_investments=value,assets=asset['value']if asset['status']=='known'else None,method=method))
    return sorted(result,key=lambda r:(r['period_end'],r['available_at'],r['accession']))

def select_quarterly_cash(records,asof):
    now=pd.Timestamp(asof)
    if pd.isna(now)or now.tzinfo is None:raise ValueError('Aware decision clock required')
    known=[r for r in records if pd.Timestamp(r['available_at'])<=now and pd.Timestamp(r['period_end']).date()<=now.date()]
    if not known:return dict(status='NO_KNOWN_QUARTER',cash_investments=None,assets=None)
    selected=max(known,key=lambda r:(r['period_end'],r['available_at'],r['accession']))
    output={k:v for k,v in selected.items()if k!='fields'}
    pub=pd.Timestamp(selected['available_at']).tz_convert('America/New_York');local=now.tz_convert('America/New_York')
    publication_month=pub.year*12+pub.month;decision_month=local.year*12+local.month
    if not 0<=decision_month-publication_month<=2:
        output.update(status='EXPIRED_PUBLICATION_MONTH',reason='source_three_calendar_month_support',cash_investments=None,assets=None)
    elif (now.date()-pd.Timestamp(selected['period_end']).date()).days>183:
        output.update(status='STALE_QUARTER',reason='fiscal_endpoint_age183',cash_investments=None,assets=None)
    return output
