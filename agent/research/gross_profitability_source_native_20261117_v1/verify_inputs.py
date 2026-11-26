"""Independent raw SEC identity/field/SIC/decimal audit, no native selectors."""
from collections import defaultdict
from datetime import date
from decimal import Decimal,InvalidOperation
from pathlib import Path
import math,re

from bs4 import BeautifulSoup
import numpy as np
import pandas as pd

from common import HERE,read,save,sha,panel


TAGS={'sales':['Revenues','RevenueFromContractWithCustomerExcludingAssessedTax','SalesRevenueNet'],
    'cogs':['CostOfGoodsAndServicesSold','CostOfRevenue','CostOfGoodsSold'],'assets':['Assets']}
FORMS={'10-K','10-K/A','20-F','20-F/A','40-F','40-F/A'}


def number(value):
    if isinstance(value,bool):return None
    try:value=Decimal(str(value))
    except (InvalidOperation,ValueError):return None
    return value if value.is_finite()else None


def main():
    p=read(HERE/'protocol.json');paths={k:Path(v['path'])for k,v in p['inputs'].items()}
    source=read(HERE/'runtime/source_dependencies.json')
    for path,digest in source.items():assert sha(path)==digest,path
    base=panel(paths['baseline']);raw=panel(HERE/'runtime/raw.csv')
    panels={k:panel(HERE/'runtime'/f'gp_{k}.csv')for k in ['sales','cogs','assets']}
    sic_panel=panel(HERE/'runtime/gp_source_sic.csv');classes=read(paths['classifications'])
    by_issuer=defaultdict(list)
    for path in source:
        f=Path(path)
        if '/sec_raw/'in path and not f.name.endswith('.receipt.json')and f.name!='companyfacts.json':
            by_issuer[f.parent.name].append(f)
    header_paths={Path(path).parent.name:Path(path)for path in read(paths['header_receipt'])['files']}
    snapshots=0;field_cells=0;known_fields=0;max_error=0.;proof_count=0;headers=0
    for state_path in sorted((HERE/'runtime/issuers').glob('*.json')):
        issuer=read(state_path);cik=issuer['issuer_cik'];symbol=issuer['symbol'];metadata={}
        for file in by_issuer[cik]:
            doc=read(file);rows=doc['filings']['recent']if 'filings'in doc else doc
            for i,form in enumerate(rows['form']):
                if form not in FORMS:continue
                value=dict(accession=rows['accessionNumber'][i],form=form,period_end=rows['reportDate'][i],
                    filed=rows['filingDate'][i],available_at=(pd.Timestamp(rows['acceptanceDateTime'][i])+pd.Timedelta(hours=1)).isoformat())
                acc=value['accession']
                if acc in metadata:assert metadata[acc]==value
                metadata[acc]=value
        facts_path=next(Path(x)for x in source if x.endswith('/'+cik+'/companyfacts.json'))
        gaap=read(facts_path)['facts']['us-gaap'];index=defaultdict(list)
        for field,tags in TAGS.items():
            for tag in tags:
                for unit,rows in gaap.get(tag,{}).get('units',{}).items():
                    for row in rows:index[field,row.get('accn'),row.get('end'),row.get('form')].append(dict(row,unit=unit))
        header=classes[cik]
        text=BeautifulSoup(header_paths[cik].read_bytes(),'html.parser').get_text('\n')
        sections=re.findall(r'<SEC-HEADER>(.*?)</SEC-HEADER>',text,re.S);assert len(sections)==1
        accepted=re.findall(r'<ACCEPTANCE-DATETIME>(\d{14})',sections[0]);assert len(accepted)==1
        local=pd.to_datetime(accepted[0],format='%Y%m%d%H%M%S').tz_localize('America/New_York')
        assert local.tz_convert('UTC')+pd.Timedelta(hours=1)==pd.Timestamp(header['available_at'])
        parts=re.split(r'^\s*(FILER|FILED BY|SUBJECT COMPANY|REPORTING-OWNER):\s*$',sections[0],flags=re.M)
        filers=[part for label,part in zip(parts[1::2],parts[2::2])if label=='FILER'
            and re.findall(r'^\s*CENTRAL INDEX KEY:\s*(\d+)\s*$',part,re.M)==[cik]]
        assert len(filers)==1
        raw_cik=re.findall(r'^\s*CENTRAL INDEX KEY:\s*(\d+)\s*$',filers[0],re.M)
        raw_sic=re.findall(r'^\s*STANDARD INDUSTRIAL CLASSIFICATION:[^\r\n]*\[(\d{4})\]',filers[0],re.M)
        assert raw_cik==[cik]and raw_sic==[header['sic']];headers+=1
        for state in issuer['states']:
            now=pd.Timestamp(state['asof']);day=pd.Timestamp(state['decision'])
            snapshot=issuer['proofs'][state['proof_sha256']]
            choices=[r for r in metadata.values()if pd.Timestamp(r['available_at'])<=now
                and r['period_end']<=str(now.date())and r['filed']<=str(now.date())]
            values={k:None for k in TAGS};selected=None
            if choices:
                selected=max(choices,key=lambda r:(r['period_end'],pd.Timestamp(r['available_at']),r['accession']))
                for key in ['accession','form','period_end','filed']:
                    assert snapshot[key]==selected[key]
                assert pd.Timestamp(snapshot['available_at'])==pd.Timestamp(selected['available_at'])
                fresh=now-pd.Timestamp(selected['available_at'])<=pd.Timedelta(days=550)
                if fresh and selected['form']in{'10-K','10-K/A'}:
                    visible={};starts=set()
                    for field in TAGS:
                        relevant=[]
                        for r in index[field,selected['accession'],selected['period_end'],selected['form']]:
                            if r.get('filed')and date.fromisoformat(r['filed'])>now.date():continue
                            if field=='assets':
                                if r.get('start')is not None:continue
                            else:
                                if not r.get('start'):continue
                                days=(date.fromisoformat(r['end'])-date.fromisoformat(r['start'])).days+1
                                if not 330<=days<=400:continue
                                if r['unit']=='USD':starts.add(r['start'])
                            relevant.append(r)
                        visible[field]=relevant
                    if len(starts)==1:
                        start=next(iter(starts));assert snapshot['annual_start']==start
                        for field,rows in visible.items():
                            usd=[r for r in rows if r['unit']=='USD'and r.get('start')==(None if field=='assets'else start)]
                            nums=[number(r.get('val'))for r in usd]
                            if usd and all(r.get('filed')==selected['filed']and n is not None for r,n in zip(usd,nums))and len(set(nums))==1:
                                value=nums[0]
                                try:valid=math.isfinite(float(value))and not(float(value)==0 and value!=0)
                                except (ValueError,OverflowError):valid=False
                                if valid:values[field]=value
            for field,value in values.items():
                if value is None:
                    assert snapshot[field]is None and pd.isna(panels[field].at[day,symbol])
                else:
                    assert Decimal(snapshot[field])==value and panels[field].at[day,symbol]==float(value)
                    known_fields+=1
                field_cells+=1
            sic=int(header['sic'])if pd.Timestamp(header['available_at'])<=now and header.get('unknown_reason')is None else None
            assert state['sic']==sic
            assert pd.isna(sic_panel.at[day,symbol])==(sic is None)
            if sic is not None:assert sic_panel.at[day,symbol]==sic
            valid=(all(x is not None for x in values.values())and values['assets']>0
                and sic is not None and(sic<6000 or sic>=7000)and pd.notna(base.at[day,symbol]))
            assert pd.notna(raw.at[day,symbol])==valid
            if valid:
                expected=(values['sales']-values['cogs'])/values['assets']
                error=abs(raw.at[day,symbol]-float(expected));assert error<1e-12;max_error=max(max_error,error)
            snapshots+=1
        proof_count+=len(issuer['proofs'])
    assert snapshots==20790 and field_cells==62370 and headers==495
    save(HERE/'independent_input_verification.json',dict(issuers=495,raw_original_headers_checked=headers,
        selected_annual_snapshots_checked=snapshots,distinct_snapshot_proofs=proof_count,
        annual_field_cells_checked=field_cells,known_annual_field_cells=known_fields,
        maximum_decimal_factor_error=max_error,native_GP_input_selectors_called=0,
        source_GrossProfit_fallbacks=0,new_account_returns_computed=0,goal_complete=False))
    print('INDEPENDENT_GP',snapshots,'snapshots',field_cells,'fieldcells',headers,'originalheaders;',max_error)


if __name__=='__main__':main()
