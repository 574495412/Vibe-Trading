"""Paper credential isolation and all-fields-before-write behavior."""
from types import SimpleNamespace
import pytest
from .setup import CONNECTION_ID, PROFILE_ID, configure, scoped_config


class Vault:
    def __init__(self):
        self.entries = {'live-connection': {'app_key': 'live-key', 'app_secret': 'live-secret', 'access_token': 'live-token'}}
        self.writes = []

    def load(self, connection_id, fields):
        return {k: v for k, v in self.entries.get(connection_id, {}).items() if k in fields}

    def save(self, connection_id, values):
        self.writes.append(connection_id); self.entries[connection_id] = dict(values)


def store():
    return SimpleNamespace(credentials=Vault(), ensure=lambda *_: SimpleNamespace(profile_id=PROFILE_ID))


def test_missing_paper_keys_never_fall_back_to_live_environment(monkeypatch):
    for name in ['APP_KEY', 'APP_SECRET', 'ACCESS_TOKEN']:
        monkeypatch.setenv('LONGBRIDGE_' + name, 'existing-live-secret')
    config, missing = scoped_config(store())
    assert config is None and set(missing) == {'app_key', 'app_secret', 'access_token'}


def test_blank_input_writes_nothing():
    target = store(); inputs = iter(['paper-key', 'paper-secret', ''])
    with pytest.raises(ValueError):
        configure(target, lambda _: next(inputs))
    assert not target.credentials.writes and CONNECTION_ID not in target.credentials.entries


def test_paper_credentials_leave_live_vault_entry_unchanged():
    target = store(); before = dict(target.credentials.entries['live-connection'])
    inputs = iter(['paper-key', 'paper-secret', 'paper-token'])
    result = configure(target, lambda _: next(inputs))
    assert target.credentials.entries['live-connection'] == before
    assert target.credentials.writes == [CONNECTION_ID]
    assert all(secret not in str(result) for secret in ['paper-key', 'paper-secret', 'paper-token'])
    config, missing = scoped_config(target)
    assert not missing and config.profile == 'paper' and config.readonly
    assert config.access_token == 'paper-token'
