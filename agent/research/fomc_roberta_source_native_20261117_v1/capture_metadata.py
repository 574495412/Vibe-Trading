"""Bounded public model provenance discovery, without weights or inference."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import urllib.request
import shutil

HERE = Path(__file__).resolve().parent


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n')


def main():
    assert not (HERE / 'source_capture_plan.json').exists()
    requests = {
        'model_info.json': 'https://huggingface.co/api/models/gtfintechlab/FOMC-RoBERTa?blobs=true',
        'model_commits.json': 'https://huggingface.co/api/models/gtfintechlab/FOMC-RoBERTa/commits/main',
    }
    save(HERE / 'source_capture_plan.json', dict(
        at=datetime.now(timezone.utc).isoformat(), requests=requests,
        retries=0, per_response_max_bytes=2**20, minimum_free_bytes=300*2**20,
        weights_requested=False, source_code_executed=False,
        scope='Discover actual version dates and immutable weight identity before economic hypothesis/inference',
        admission='Do not use model before pinned weights and required inference specification are publicly available; future states unknown, no backdated model',
        old_research_and_original_50_25_goal_preserved=True,
    ))
    receipts = []
    for name, url in requests.items():
        try:
            assert shutil.disk_usage(HERE).free > 300*2**20
            with urllib.request.urlopen(url, timeout=40) as response:
                body = response.read(2**20 + 1)
                assert len(body) <= 2**20
                json.loads(body)
                path = HERE / 'references' / name
                path.write_bytes(body)
                receipts.append(dict(url=url, status=response.status, final_url=response.url,
                    headers=dict(response.headers), bytes=len(body), sha256=hashlib.sha256(body).hexdigest(),
                    path=str(path), at=datetime.now(timezone.utc).isoformat(), retries=0))
        except Exception as exc:
            receipts.append(dict(url=url, error=repr(exc), retries=0))
            save(HERE / 'source_receipts.json', receipts)
            raise
        save(HERE / 'source_receipts.json', receipts)
    print('SOURCE_METADATA', len(receipts))


if __name__ == '__main__':
    main()
