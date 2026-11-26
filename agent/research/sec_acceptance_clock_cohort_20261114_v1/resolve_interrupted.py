"""One explicit recovery checkpoint for a killed request with no response.

The prior no-retry batch remains interrupted. This separately frozen source
checkpoint records a new ordinary GET; it does not infer the prior outcome.
"""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os

from backtest.loaders.sec_earnings_text import capture_text
from backtest.loaders.sec_filing_headers import filing_header_url
from backtest.loaders.sec_policy_documents import policy_source_acceptance_clock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    Path(path).write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')


def main():
    directory = HERE / 'interrupted_request_resolution'
    directory.mkdir(exist_ok=False)
    audit = read(HERE / 'interruption_audit.json')
    assert read(HERE / 'continuation_1/process_receipt.json')['actual_exit_code'] == 0
    try:
        os.kill(audit['last_pid'], 0)
    except ProcessLookupError:
        pass
    else:
        raise AssertionError('Prior process may still be alive')
    sid, = audit['request_without_observed_response']
    prior = HERE / 'runtime' / sid
    assert sorted(p.name for p in prior.iterdir()) == ['request.json']
    event, = [e for e in read(HERE / 'protocol.json')['events']
              if e['cik']+'__'+e['accession'] == sid]
    url = filing_header_url(event['cik'], event['accession'])
    assert url == read(prior / 'request.json')['url']
    owners = [Path(__file__).resolve(), HERE / 'interruption_audit.json',
              HERE / 'protocol.json', prior / 'request.json',
              ROOT / 'agent/backtest/loaders/sec_policy_documents.py',
              ROOT / 'agent/backtest/loaders/sec_earnings_text.py']
    save(directory / 'protocol.json', dict(frozen_at=datetime.now(timezone.utc).isoformat(),
         role='Explicit new single-request recovery after verified process loss; prior outcome remains unknown',
         event=event, new_HTTP_maximum=1, maximum_response_bytes=2*1024**2,
         provider_denials_observed_in_previous_cohort=0, automatic_retries=0,
         original_batch_no_retry_contract_preserved=True,
         old_request_outcome='unknown; no response, status or exit code is inferred',
         hashes={str(p): sha(p) for p in owners}, new_accounts=0, goal_complete=False))
    response = capture_text(url, maximum_bytes=2*1024**2)
    (directory / 'header.raw').write_bytes(response.body)
    receipt = dict(url=url, returned_url=response.returned_url, status=response.status_code,
                   complete=response.complete, bytes=len(response.body),
                   raw_sha256=sha(directory / 'header.raw'), new_HTTP=True)
    save(directory / 'receipt.json', receipt)
    result = dict(status='unknown', prior_outcome='unknown', new_accounts=0, goal_complete=False)
    if response.status_code == 200 and response.complete and response.returned_url == url:
        try:
            proof = policy_source_acceptance_clock(response.body, event=event,
                                                    allow_exact_coregistrant=True)
            result.update(status='new_source_clock_verified', source_id=sid, proof=proof)
        except Exception as error:
            result['reason'] = type(error).__name__ + ': ' + str(error)
    else:
        result['reason'] = 'unsuccessful_incomplete_or_redirected_source; no further request'
    save(directory / 'result.json', result)
    print(result['status'], response.status_code, result.get('reason'), flush=True)


if __name__ == '__main__':
    main()
