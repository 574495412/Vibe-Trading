"""Capture current HKEX security attributes for future paper execution only."""
import argparse
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import re
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parent
URL = 'https://www.hkex.com.hk/eng/services/trading/securities/securitieslists/ListOfSecurities.xlsx'


def parse(body, wanted):
    ns={'s':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
    z=zipfile.ZipFile(io.BytesIO(body))
    if sum(i.file_size for i in z.infolist()) > 100_000_000:
        raise ValueError('Unexpected workbook size')
    strings=[''.join(s.itertext()) for s in ET.fromstring(z.read('xl/sharedStrings.xml')).findall('s:si',ns)] if 'xl/sharedStrings.xml' in z.namelist() else []
    rows=[]
    for row in ET.fromstring(z.read('xl/worksheets/sheet1.xml')).findall('.//s:sheetData/s:row',ns):
        values={}
        for cell in row.findall('s:c',ns):
            v=cell.find('s:v',ns);inline=cell.find('s:is',ns)
            value=v.text if v is not None else ''.join(inline.itertext()) if inline is not None else ''
            if cell.get('t')=='s':value=strings[int(value)]
            values[re.sub(r'\d','',cell.get('r'))]=value
        rows.append(values)
    if rows[0].get('A') != 'List of Securities':raise ValueError('Unrecognized workbook')
    label=rows[1]['A'];date=re.search(r'(\d{2}/\d{2}/\d{4})',label)
    if date is None:raise ValueError('Missing published effective date')
    effective=datetime.strptime(date.group(1),'%d/%m/%Y').date().isoformat()
    headers=rows[2];records=[]
    for raw in rows[3:]:
        row={headers[k]:v for k,v in raw.items()};code=row.get('Stock Code')
        if not code or not code.isdigit():continue
        symbol=f'{int(code):04}.HK'
        if symbol not in wanted:continue
        lot=int(row['Board Lot'].replace(',',''))
        if row['Trading Currency']!='HKD' or lot<=0:raise ValueError('Currency or lot mismatch')
        records.append({'symbol':symbol,'name':row['Name of Securities'],'isin':row['ISIN'],
                        'board_lot':lot,'currency':'HKD','stamp_duty':row['Subject to Stamp Duty']=='Y',
                        'ccass':row['Admitted to CCASS']=='Y','category':row['Category']})
    if len(records)!=len(wanted) or {r['symbol'] for r in records}!=set(wanted):
        raise ValueError('Missing or duplicate frozen member in official list')
    return {'schema':'hk-current-venue-rules.v1','source_label':label,
            'effective_date_hk':effective,'first_usable_session':effective,'symbols':records,
            'historical_board_lots_verified':False,'orders_enabled':False,
            'rule_scope':'Current forward reference; not proof of historical lots or future unchanged rules.'}


def main():
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('--output',type=Path,required=True)
    args=a.parse_args();args.output.mkdir(parents=True,exist_ok=False)
    now=datetime.now(timezone.utc).isoformat()
    with urllib.request.urlopen(URL,timeout=30) as response:
        body=response.read(10_000_001)
        if len(body)>10_000_000:raise ValueError('Unexpected source size')
        receipt={'url':response.url,'requested_at':now,'received_at':datetime.now(timezone.utc).isoformat(),
                 'http_status':response.status,'sha256':hashlib.sha256(body).hexdigest(),'bytes':len(body)}
    (args.output/'ListOfSecurities.xlsx').write_bytes(body)
    (args.output/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    policy=json.loads((ROOT/'protocol.json').read_text())
    rules=parse(body,policy['members']+[policy['benchmark']])
    rules.update(source=receipt,observed_at=receipt['received_at'],parser_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    (args.output/'rules.json').write_text(json.dumps(rules,indent=2)+'\n')
    print(json.dumps({'symbols':len(rules['symbols']),'effective_date_hk':rules['effective_date_hk'],
                      'orders_enabled':False,'output':str(args.output)}))


if __name__=='__main__':main()
