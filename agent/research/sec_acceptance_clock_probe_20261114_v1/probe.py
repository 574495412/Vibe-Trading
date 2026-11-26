"""Bounded source-only probe, using existing native SEC capture and header parser."""
from pathlib import Path
from datetime import datetime, timezone
from collections import Counter
import hashlib
import json
import re
import shutil

import pandas as pd
from bs4 import BeautifulSoup
from backtest.loaders.sec_earnings_text import capture_text
from backtest.loaders.sec_filing_headers import filing_header_url, parse_filing_header

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PARENT = ROOT / 'agent/research/policy_full_corpus_native_20261113_v1'


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat()


def save(path, value):
    Path(path).write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')


def main():
    assert not (HERE / 'protocol.json').exists(), 'No implicit restart/retry'
    assert shutil.disk_usage(HERE).free > 1024**3 + 16 * 1024**2
    manifest = read(PARENT / 'manifest.json')
    unplaced = [e for e in manifest['events'] if e['published_at'] is None]
    eligible = [e for e in unplaced if e['reasons'] == ['acceptance_date_conflict']]
    selected = eligible[:3]
    assert len(unplaced) == 274 and len(eligible) == 268
    for event in selected:
        directory = PARENT / 'runtime/corpus' / (event['cik'] + '__' + event['accession'])
        assert sorted(p.name for p in directory.iterdir()) == ['result.json']
        url = filing_header_url(event['cik'], event['accession'])
        assert url not in manifest['sources'], 'No retry of previously catalogued source'
    owners = [ROOT / p for p in [
        'agent/backtest/loaders/sec_filing_headers.py',
        'agent/backtest/loaders/sec_earnings_text.py',
        'agent/backtest/loaders/_http.py',
        'agent/backtest/loaders/sec_edgar_client.py',
        'agent/backtest/loaders/sec_policy_documents.py',
        'agent/backtest/loaders/issuer_policy_corpus.py',
    ]] + [Path(__file__).resolve(), PARENT / 'manifest.json']
    save(HERE / 'protocol.json', dict(frozen_at=now(), stage='Before any new HTTP',
         role='Source timestamp diagnostics only; no original record admission or financial engine',
         parent_manifest_sha256=sha(PARENT / 'manifest.json'),
         full_unplaced=274, eligible_single_reason=268, excluded_amendment_cases=6,
         selection='First three in original manifest order with acceptance_date_conflict as sole reason',
         selected=selected, maximum_HTTP_attempts=3, maximum_response_bytes=2*1024**2,
         retries=0, stop_globally_on=[403, 429], minimum_free_bytes=1024**3,
         source_reference='https://www.sec.gov/files/info/edgar/besttips.htm',
         reference_scope='Official help distinguishes acceptance date and filing date; does not certify dissemination clock.',
         no_rescue='No change to sealed failed accounts, old admission defaults, source clocks or allocation rules.',
         hashes={str(p): sha(p) for p in owners},
         new_factor_analysis_calls=0, new_accounts=0, orders=0, goal_complete=False))
    results = []
    stop = None
    for index, event in enumerate(selected):
        assert shutil.disk_usage(HERE).free > 1024**3 + 4*1024**2
        url = filing_header_url(event['cik'], event['accession'])
        directory = HERE / f'case_{index+1}'
        directory.mkdir()
        save(directory / 'request.json', dict(url=url, requested_at=now(), maximum_attempts=1))
        row = dict(cik=event['cik'], accession=event['accession'], status='unknown')
        try:
            response = capture_text(url, maximum_bytes=2*1024**2)
            raw = directory / 'header.raw'
            raw.write_bytes(response.body)
            receipt = dict(url=url, returned_url=response.returned_url,
                           status=response.status_code, complete=response.complete,
                           captured_at=now(), bytes=len(response.body), raw_sha256=sha(raw),
                           path=str(raw), new_HTTP=True)
            save(directory / 'receipt.json', receipt)
            row['HTTP_status'] = response.status_code
            if response.status_code in [403, 429]:
                stop = 'provider_denied_' + str(response.status_code)
                raise ValueError(stop)
            if not (response.status_code == 200 and response.complete and response.returned_url == url):
                raise ValueError('Incomplete/unsuccessful/redirected original source')
            proof = parse_filing_header(response.body, cik=event['cik'], accession=event['accession'])
            visible = BeautifulSoup(response.body.decode('utf-8'), 'html.parser').get_text('\n')
            header = re.findall(r'<SEC-HEADER>(.*?)</SEC-HEADER>', visible, re.S)
            assert len(header) == 1
            dates = re.findall(r'^\s*FILED AS OF DATE:\s*(\d{8})', header[0], re.M)
            assert len(dates) == 1
            filed = pd.Timestamp(dates[0]).date().isoformat()
            assert filed == event['filing_date']
            raw_clock = pd.Timestamp(event['accepted_source'])
            accepted = pd.Timestamp(proof['acceptance_utc'])
            assert accepted == raw_clock, 'Original header and submissions raw instant disagree'
            row.update(status='original_header_clock_agrees_filing_date_independently_verified',
                       source_proof=proof, header_filing_date=filed,
                       original_raw_accepted_source=event['accepted_source'],
                       local_acceptance_date=pd.Timestamp(proof['acceptance_local']).date().isoformat(),
                       dates_differ=pd.Timestamp(proof['acceptance_local']).date().isoformat() != filed,
                       original_metadata_still_unadmitted=True,
                       historical_first_seen_certified=False)
        except Exception as error:
            row['reason'] = type(error).__name__ + ': ' + str(error)[:800]
        save(directory / 'result.json', row)
        results.append(row)
        print(index+1, row['status'], row.get('HTTP_status'), row.get('reason'), flush=True)
        if stop:
            break
    save(HERE / 'terminal.json', dict(status='stopped' if stop else 'probe_complete',
         stop_reason=stop, attempted=len(results), planned=3,
         counts=dict(Counter(r['status'] for r in results)),
         results=results, new_factor_analysis_calls=0, new_accounts=0, new_benches=0,
         original_records_modified=0, native_admission_contract_changed=False,
         historical_dissemination_certified=False, goal_complete=False))


if __name__ == '__main__':
    main()
