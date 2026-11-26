"""Evidence helpers for the frozen 50/25 study; no account simulator."""
from pathlib import Path
import hashlib
import json

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def read(path):
    return json.loads(Path(path).read_text())

def save(path, value):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)+'\n')

def verify_freeze():
    protocol = read(HERE/'protocol.json')
    assert sha(HERE/'protocol.json') == read(HERE/'freeze_receipt.json')['protocol_sha256']
    for path, expected in protocol['inputs'].items():
        assert sha(path) == expected, path
    return protocol
