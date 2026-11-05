"""Reject replay inputs that could introduce lookahead or nonsensical costs."""

import importlib.util
import json
from pathlib import Path

import pytest


path = Path(__file__).resolve().parents[2] / 'research/core_factor_evidence_20261104/spot_replay.py'
spec = importlib.util.spec_from_file_location('spot_replay_guard_test', path)
spot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(spot)


@pytest.mark.parametrize('overrides', [
    {'delay': -1}, {'delay': True}, {'delay': 0.5},
    {'weekday': -1}, {'weekday': 7}, {'weekday': True},
    {'fee': -0.01}, {'fee': float('nan')}, {'fee': 1.0},
    {'slip': -0.01}, {'slip': float('inf')}, {'slip': 1.0},
])
def test_invalid_replay_inputs_are_rejected_before_data_use(overrides):
    params = {'fee': 0.001, 'slip': 0.0003, 'delay': 0, 'weekday': 0} | overrides
    with pytest.raises(ValueError):
        spot.replay({}, '2025-01-01', **params)


def test_single_day_rejected_before_sample_volatility_division():
    data = {symbol: {'2025-01-01': {'open': 100, 'close': 100}}
            for symbol in spot.SYMBOLS}
    with pytest.raises(ValueError, match='at least two'):
        spot.replay(data, '2025-01-01', fee=0.001, slip=0.0003, delay=0, weekday=0)


def test_loader_rejects_shifted_candle_labels(tmp_path, monkeypatch):
    raw = tmp_path / 'raw'
    raw.mkdir()
    shifted = 1_735_689_600_000 + 60_000  # 2025-01-01 00:01 UTC
    bar = [shifted, '1', '1', '1', '1', '1', shifted + spot.DAY - 1]
    for symbol in spot.SYMBOLS:
        (raw / f'{symbol}_fixture.json').write_text(json.dumps({'data': [bar]}))
    monkeypatch.setattr(spot, 'ROOT', tmp_path)
    with pytest.raises(ValueError, match='non-UTC-midnight'):
        spot.load()
