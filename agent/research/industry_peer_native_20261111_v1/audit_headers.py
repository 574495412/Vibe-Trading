"""Independent source-line audit, without importing the native header parser."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import re

from bs4 import BeautifulSoup

from common import HERE,ROOT,read,save,sha


def main():
    capture=read(HERE/'capture_headers_v1.json')
    assert capture['status']=='complete_header_capture_with_explicit_unknown' and len(capture['rows'])==498
    assert not capture['source_drift']
    owners=ROOT/'agent/backtest/loaders/sec_filing_headers.py'
    assert sha(owners)==capture['owner_sha256']==sha(capture['owner_archive'])
    classifications={};hashes={};groups={}
    for row in capture['rows']:
        assert sha(row['path'])==row['sha256'];hashes[row['path']]=row['sha256']
        assert row['http_status']==200 and row['status']=='parsed_known_sic'
        soup=BeautifulSoup(open(row['path']).read(),'html.parser')
        header=soup.find('pre').get_text()
        lines=[line.strip() for line in header.splitlines()]
        acc=next(line.partition(':')[2].strip() for line in lines if line.startswith('ACCESSION NUMBER:'))
        form=next(line.partition(':')[2].strip() for line in lines if line.startswith('CONFORMED SUBMISSION TYPE:'))
        digits=next(line.partition('>')[2][:14] for line in lines if line.startswith('<ACCEPTANCE-DATETIME>'))
        accepted=datetime.strptime(digits,'%Y%m%d%H%M%S').replace(tzinfo=ZoneInfo('America/New_York')).astimezone(timezone.utc)
        filers=[];filer=None
        for line in lines:
            if line=='FILER:':
                filer={};filers.append(filer)
            elif line in {'FILED BY:','SUBJECT COMPANY:','REPORTING-OWNER:'}:filer=None
            elif filer is not None:
                if line.startswith('CENTRAL INDEX KEY:'):filer['cik']=line.partition(':')[2].strip().zfill(10)
                if line.startswith('STANDARD INDUSTRIAL CLASSIFICATION:'):
                    match=re.search(r'\[(\d{4})\]$',line)
                    filer['sic']=match[1] if match else None
        exact=[f for f in filers if f.get('cik')==row['cik']];assert len(exact)==1
        native=row['parsed'];assert exact[0]['sic']==native['sic'] and acc==row['accession']==native['accession']
        assert form==row['form']==native['form'] and accepted.isoformat()==native['acceptance_utc']
        assert (accepted+timedelta(hours=1)).isoformat()==native['available_at']==row['available_at']
        classifications[row['cik']]=native;groups.setdefault(native['sic2'],[]).extend(row['members'])
    save(HERE/'runtime/headers_v1/classifications.json',classifications)
    save(HERE/'header_verification.json',dict(issuers_checked=498,known_sic=498,groups=len(groups),
        members_by_sic2=groups,independent_original_line_clock_identity_checks=True,
        files=hashes,capture_path=str(HERE/'capture_headers_v1.json'),capture_sha256=sha(HERE/'capture_headers_v1.json'),
        classifications_path=str(HERE/'runtime/headers_v1/classifications.json'),
        classifications_sha256=sha(HERE/'runtime/headers_v1/classifications.json'),
        current_sic_not_backfilled=True,fixed_anchor_not_dynamic=True,historical_dissemination_certified=False))
    print('HEADER_AUDIT',len(classifications),'original filer/clock/SIC records;',len(groups),'two-digit groups',flush=True)


if __name__=='__main__':main()
