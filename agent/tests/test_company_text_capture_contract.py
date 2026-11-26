"""Source acquisition must stop globally on denial, never turn absence into zero."""
import hashlib
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from backtest.loaders.sec_earnings_text import TextCapture


SCRIPT = Path(__file__).resolve().parents[1] / 'research/company_finbert_text_native_20261112_v1/capture_corpus.py'


def test_first_denial_is_terminal_and_later_events_stay_unattempted(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location('test_capture_owner', SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    root = tmp_path / 'agent/research/study'
    root.mkdir(parents=True)
    # The lock fingerprints its actual owning module, without importing a new
    # input or invoking a real SEC request in this failure-path test.
    native = root.parents[1] / 'backtest/loaders/sec_earnings_text.py'
    native.parent.mkdir(parents=True)
    native.write_text('test-native-owner')
    events = [dict(key=str(i), cik='1', accession=f'0000000001-23-{i:06d}',
                   known_at='2023-01-01T00:00:00Z') for i in (1, 2)]
    manifest = root / 'capture_manifest.json'
    manifest.write_text(json.dumps(dict(events=events)))
    (root / 'protocol.json').write_text(json.dumps(dict(
        capture_manifest_sha256=hashlib.sha256(manifest.read_bytes()).hexdigest(),
        capture=dict(header_maximum_bytes=100, exhibit_maximum_bytes=100, minimum_free_bytes=10))))
    monkeypatch.setattr(module, 'ROOT', root)
    monkeypatch.setattr(module, 'RUNTIME', root / 'runtime')
    monkeypatch.setattr(module, 'CORPUS', root / 'runtime/corpus')
    monkeypatch.setattr(module.shutil, 'disk_usage', lambda _: SimpleNamespace(free=10000))
    calls = []

    def denied(url, **_):
        calls.append(url)
        return TextCapture(url, url, 403, 'text/html', b'denied', True)

    monkeypatch.setattr(module, 'capture_text', denied)
    module.main()
    terminal = json.loads((root / 'runtime/capture_terminal.json').read_text())
    assert len(calls) == 1
    assert terminal['status'] == 'provider_denied_403'
    assert terminal['attempted'] == 1 and terminal['unattempted'] == 1
    assert terminal['counts'] == {'unknown': 1}
    assert terminal['sentiment_outputs'] == terminal['native_accounts'] == 0


@pytest.mark.parametrize('reason,allowed', [('provider_denied_403', False), ('disk_floor', True)])
def test_only_empty_resource_stop_can_make_its_first_network_capture(tmp_path, monkeypatch, reason, allowed):
    spec = importlib.util.spec_from_file_location('test_resume_capture_owner', SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    event = dict(key='test', cik='1', accession='0000000001-23-000001', known_at='2023-01-01T00:00:00Z')
    directory = tmp_path / 'test'
    directory.mkdir()
    (directory / 'result.json').write_text(json.dumps(dict(event=event, status='unknown',
                                                        reason=reason, stopped_globally=True)))
    monkeypatch.setattr(module, 'CORPUS', tmp_path)
    capture = dict(header_maximum_bytes=100, exhibit_maximum_bytes=100, minimum_free_bytes=10)
    fetch = Mock(return_value=b'body')
    monkeypatch.setattr(module, 'fetch_stage', fetch)
    monkeypatch.setattr(module, 'discover_exhibit', lambda *a, **k: dict(exhibit_url='https://www.sec.gov/frozen.htm'))
    monkeypatch.setattr(module, 'extract_narrative', lambda *a, **k: dict(sentences=['Valid original company news sentence here.'], unknown_reason=None))
    if allowed:
        result = module.process_event(event, capture)
        assert result['status'] == 'text_ready' and fetch.call_count == 2
        assert json.loads((directory / 'result.disk_floor_attempt1.json').read_text())['reason'] == 'disk_floor'
    else:
        with pytest.raises(RuntimeError, match='not an empty resource stop'):
            module.process_event(event, capture)
        fetch.assert_not_called()
