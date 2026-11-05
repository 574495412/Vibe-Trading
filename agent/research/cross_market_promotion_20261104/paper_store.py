"""Single-writer immutable research event files and verified account replay."""
from __future__ import annotations
import fcntl
import hashlib
import json
import os
from pathlib import Path
import uuid

try:
    from .paper_ledger import Ledger, NATIVE, digest
except ImportError:
    from paper_ledger import Ledger, NATIVE, digest

ENGINE = Path(__file__).with_name('paper_ledger.py')


def immutable_json(path, value):
    raw = json.dumps(value, sort_keys=True, indent=2, allow_nan=False).encode() + b'\n'
    temporary = path.with_name('.' + path.name + '.' + uuid.uuid4().hex + '.tmp')
    with temporary.open('xb') as stream:
        stream.write(raw); stream.flush(); os.fsync(stream.fileno())
    try:
        os.link(temporary, path)  # Atomic publication; fails if destination exists.
    finally:
        temporary.unlink()
    descriptor = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


class Store:
    def __init__(self, directory, policy=None):
        self.directory = Path(directory)
        self.initial_policy = policy
        self.lock = None

    def __enter__(self):
        self.directory.mkdir(parents=True, exist_ok=True)
        self.lock = (self.directory / 'writer.lock').open('a+')
        try:
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            engine = {'ledger_sha256': hashlib.sha256(ENGINE.read_bytes()).hexdigest(),
                      'native_sha256': hashlib.sha256(NATIVE.read_bytes()).hexdigest()}
            policy_path = self.directory / 'policy.json'
            if not policy_path.exists():
                if self.initial_policy is None:
                    raise ValueError('New store requires a frozen policy')
                Ledger(self.initial_policy)  # Validate before writing any policy.
                immutable_json(policy_path, self.initial_policy)
                immutable_json(self.directory / 'engine.json', engine)
                (self.directory / 'events').mkdir()
                (self.directory / 'code').mkdir()
                (self.directory / 'code/paper_ledger.py').write_bytes(ENGINE.read_bytes())
                (self.directory / 'code/order_lifecycle.py').write_bytes(NATIVE.read_bytes())
            policy = json.loads(policy_path.read_text())
            if self.initial_policy is not None and policy != self.initial_policy:
                raise ValueError('Existing account policy cannot be replaced')
            if json.loads((self.directory / 'engine.json').read_text()) != engine:
                raise ValueError('Engine changed; explicit version migration is required')
            self.ledger = Ledger(policy)
            self.record_count = 0
            records = sorted((self.directory / 'events').glob('*.json'))
            for sequence, path in enumerate(records):
                if path.name != f'{sequence:08d}.json':
                    raise ValueError('Gap or out-of-order account events')
                row = json.loads(path.read_text())
                if row['previous_head'] != self.ledger.head:
                    raise ValueError('Broken event hash chain')
                for event in row.get('events',[row.get('event')]):
                    snapshot = self.ledger.apply(event)
                if row['head'] != self.ledger.head or row['snapshot_sha256'] != digest(snapshot):
                    raise ValueError('Financial replay differs from frozen event')
                self.record_count += 1
            return self
        except BaseException:
            self.lock.close(); self.lock = None
            raise

    def apply(self, event):
        return self.apply_many([event])

    def apply_many(self, events):
        if not events:return self.ledger.snapshot()
        previous = self.ledger.head
        count = len(self.ledger.events)
        import copy
        candidate = copy.deepcopy(self.ledger)
        for event in events:snapshot = candidate.apply(event)
        if len(candidate.events) == count:
            return snapshot  # Same source event retried, no second trade or file.
        row = {'previous_head': previous, 'head': candidate.head,
               'snapshot_sha256': digest(snapshot)}
        row.update({'event':events[0]} if len(events)==1 else {'events':events})
        immutable_json(self.directory / 'events' / f'{self.record_count:08d}.json', row)
        self.ledger = candidate
        self.record_count += 1
        return snapshot

    def __exit__(self, *_):
        if self.lock:
            self.lock.close(); self.lock = None
