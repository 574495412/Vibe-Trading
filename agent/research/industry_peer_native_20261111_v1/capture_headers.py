"""Capture frozen official headers once; retain source errors without substitution."""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import sys

from common import HERE,ROOT,read,save,sha


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--batch',required=True);args=parser.parse_args()
    protocol=read(HERE/'protocol.json');assert sha(HERE/'protocol.json')==read(HERE/'freeze_receipt.json')['protocol_sha256']
    sys.path.insert(0,str(ROOT/'agent'))
    from backtest.loaders.sec_filing_headers import capture_filing_header,parse_filing_header
    owner=ROOT/'agent/backtest/loaders/sec_filing_headers.py';digest=sha(owner)
    out=HERE/'runtime'/args.batch;out.mkdir(parents=True,exist_ok=False);(out/'sec_filing_headers.py').write_bytes(owner.read_bytes())
    manifest=dict(started_at=datetime.now(timezone.utc).isoformat(),protocol_sha256=sha(HERE/'protocol.json'),
                  owner_sha256=digest,owner_archive=str(out/'sec_filing_headers.py'),
                  native_sec_throttle=True,minimum_interval_seconds=1,retries=0,identity_or_route_rotation=False,
                  rows=[],http_requests=0,reused_pilot=0,status='running')
    pilot=HERE/'runtime/header_pilot_v1';pilot_receipt=read(pilot/'receipt.json')
    try:
        for item in protocol['identity_and_classification']['header_plan']:
            target=out/item['cik'];target.mkdir(exist_ok=False)
            row={**item,'captured_at':datetime.now(timezone.utc).isoformat()}
            if not item['accession']:
                row.update(status='unknown_no_preanchor_filing');manifest['rows'].append(row);save(out/'manifest.json',manifest);continue
            if item['cik']=='0000320193' and item['accession']=='0000320193-22-000108':
                body=(pilot/'response.bin').read_bytes();assert sha(pilot/'response.bin')==pilot_receipt['sha256']
                row.update(url=pilot_receipt['url'],http_status=200,request_reused_from_pilot=True);manifest['reused_pilot']+=1
            else:
                result=capture_filing_header(item['cik'],item['accession']);body=result.body
                manifest['http_requests']+=1
                row.update(url=result.url,returned_url=result.returned_url,http_status=result.status_code,
                           content_type=result.content_type,request_reused_from_pilot=False)
            file=target/'original_header.html';file.write_bytes(body)
            row.update(path=str(file),sha256=sha(file),bytes=len(body))
            try:
                if row['http_status']!=200:raise RuntimeError('SEC non-200; stop without retries or alternate route')
                parsed=parse_filing_header(body,cik=item['cik'],accession=item['accession'])
                assert parsed['available_at']==item['available_at'],'Original acceptance clock disagrees with frozen filing index'
                assert parsed['available_at']<=protocol['identity_and_classification']['cutoff']
                row.update(status='parsed_known_sic' if parsed['sic'] else 'parsed_unknown_sic',parsed=parsed)
            except Exception as error:
                row.update(status='unknown_header_or_clock',error_type=type(error).__name__,reason=str(error))
                if row['http_status']!=200:raise
            finally:
                save(target/'receipt.json',row);manifest['rows'].append(row);save(out/'manifest.json',manifest)
            print(len(manifest['rows']),item['cik'],row['status'],row.get('parsed',{}).get('sic'),flush=True)
        manifest['status']='complete_header_capture_with_explicit_unknown'
    except Exception as error:
        manifest.update(status='incomplete_stopped',error_type=type(error).__name__,reason=str(error))
        raise
    finally:
        manifest['finished_at']=datetime.now(timezone.utc).isoformat();manifest['source_drift']=sha(owner)!=digest
        save(out/'manifest.json',manifest);save(HERE/('capture_'+args.batch+'.json'),manifest)
    assert not manifest['source_drift']
    print('CAPTURE_COMPLETE',len(manifest['rows']),manifest['http_requests'],'HTTP requests',flush=True)


if __name__=='__main__':main()
