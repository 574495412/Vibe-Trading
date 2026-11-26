"""Input preparation only: download exact public pinned model files once."""
import hashlib
import json
from pathlib import Path
import shutil
import time
import argparse
import requests


ROOT = Path(__file__).resolve().parent
PROTOCOL = json.loads((ROOT / 'protocol.json').read_text())
TREE = json.loads((ROOT.parent / 'us_earnings_8k_native_20261112_v1/runtime/reference/prosus_2022_metadata.json').read_text())
DEST = ROOT / 'runtime/model'
DEST.mkdir(parents=True, exist_ok=True)
FILES = ['config.json', 'vocab.txt', 'tokenizer_config.json', 'special_tokens_map.json', 'README.md', 'pytorch_model.bin']


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--retry-timed-out-weights', action='store_true')
    args = parser.parse_args()
    receipts = []
    if args.retry_timed_out_weights:
        receipts = json.loads((DEST / 'receipts.json').read_text())
        if [r['name'] for r in receipts] != FILES[:-1]:
            raise ValueError('Retry restricted to previously verified completed small files')
        for receipt in receipts:
            if digest(DEST / receipt['name']) != receipt['sha256']:
                raise ValueError('Prior verified model input changed')
        partial = DEST / 'pytorch_model.bin.partial'
        if partial.stat().st_size != 0:
            raise ValueError('This explicit retry only admits the recorded zero-byte timeout')
        partial.rename(DEST / 'pytorch_model.bin.attempt1-timeout.partial')
    for name in FILES:
        if args.retry_timed_out_weights and name != 'pytorch_model.bin':
            continue
        record = next(x for x in TREE if x['path'] == name)
        path = DEST / name
        url = f'https://huggingface.co/ProsusAI/finbert/resolve/{PROTOCOL["model"]["revision"]}/{name}'
        if path.exists():
            raise RuntimeError('No implicit overwrite/resume of model inputs')
        if shutil.disk_usage(DEST).free < PROTOCOL['capture']['minimum_free_bytes'] + record['size']:
            raise RuntimeError('Disk floor reached before model download')
        partial = path.with_name(path.name + '.partial')
        hasher = hashlib.sha256()
        count = 0
        with requests.get(url, stream=True, timeout=(30, 180) if args.retry_timed_out_weights else 60) as response:
            response.raise_for_status()
            with partial.open('xb') as output:
                for chunk in response.iter_content(1024 * 1024):
                    count += len(chunk)
                    if count > record['size']:
                        raise ValueError('Model size exceeds pinned tree')
                    output.write(chunk)
                    hasher.update(chunk)
        if count != record['size']:
            raise ValueError('Incomplete pinned file')
        if 'lfs' in record:
            if hasher.hexdigest() != record['lfs']['oid']:
                raise ValueError('Pinned LFS SHA256 mismatch')
        else:
            blob = partial.read_bytes()
            if hashlib.sha1(f'blob {len(blob)}\0'.encode() + blob).hexdigest() != record['oid']:
                raise ValueError('Pinned git blob identity mismatch')
        partial.rename(path)
        receipts.append(dict(name=name, url=url, bytes=count, sha256=hasher.hexdigest(),
                             pinned_blob=record['oid'], captured_at=time.time()))
        (DEST / 'receipts.json').write_text(json.dumps(receipts, indent=2) + '\n')
        print(json.dumps(receipts[-1]), flush=True)
    labels = json.loads((DEST / 'config.json').read_text())['id2label']
    if labels != PROTOCOL['model']['classes']:
        raise ValueError('Pinned label order differs from frozen protocol')
    (DEST / 'COMPLETE.json').write_text(json.dumps(dict(
        files=receipts, protocol_sha256=digest(ROOT / 'protocol.json'),
        metadata_tree_sha256=digest(ROOT.parent / 'us_earnings_8k_native_20261112_v1/runtime/reference/prosus_2022_metadata.json')),
        indent=2) + '\n')


if __name__ == '__main__':
    main()
