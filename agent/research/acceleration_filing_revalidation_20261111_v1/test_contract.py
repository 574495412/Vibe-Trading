import importlib.util
import json
from pathlib import Path

import numpy as np
import pandas as pd

from target_audit import expected_panel


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_selector_reproduces_original_on_actual_holding_sets():
    here = Path(__file__).resolve().parent
    original = load(here.parent / 'topk_dropout_native_20261106_v1/signal_engine.py', 'original_selector')
    current = load(here / 'signal_engine.py', 'current_selector')
    rng = np.random.default_rng(51011)
    symbols = [f'S{i:02}' for i in range(30)]
    for _ in range(200):
        values = dict(zip(symbols, rng.integers(-1, 20, len(symbols)) / 20))
        held = set(rng.choice(symbols, size=int(rng.integers(0, 14)), replace=False))
        assert current.SignalEngine().select_rebalance_targets(values, held) == original.SignalEngine().select_rebalance_targets(values, held)


def test_target_audit_uses_only_actually_filled_holdings(tmp_path):
    days = pd.to_datetime(['2023-01-03', '2023-02-01'])
    prior = ['2023-01-02', '2023-01-31']
    data = {s: pd.DataFrame({'score_monthly_test': values}, index=pd.to_datetime(prior))
            for s, values in {'A': [4, 1], 'B': [3, 2], 'C': [2, 4], 'D': [1, 3]}.items()}
    # Day1 targets A/B but only B funds. Assuming A also filled would protect B
    # at day2; actual B-only holdings permit vacancy C and elective replacement D.
    fill = {'timestamp': '2023-01-03T09:30:00', 'symbol': 'B', 'signed_quantity': 7, 'reason': 'rebalance'}
    (tmp_path / 'fills.jsonl').write_text(json.dumps(fill) + '\n')
    (tmp_path / 'corporate_action_journal.json').write_text('[]')
    prepared = {'calendars': {'monthly': {'decisions': prior, 'executions': [str(d.date()) for d in days]}}}
    protocol = {'markets': {'US': {'top_k': 2, 'budget': 1}}, 'replacement_limit': 1}
    targets = pd.DataFrame(0., index=days, columns=list(data))
    expected, records = expected_panel({'market': 'US', 'horizon': 'monthly', 'policy': 'test'}, prepared, protocol, data, targets, tmp_path)
    assert expected.iloc[0].to_dict() == {'A': .5, 'B': .5, 'C': 0., 'D': 0.}
    assert expected.iloc[1].to_dict() == {'A': 0., 'B': 0., 'C': .5, 'D': .5}
    assert records[1]['held_before'] == ['B'] and records[1]['elective_replacements'] == 1


def test_corporate_action_clears_parent_before_target_audit(tmp_path):
    dates = pd.to_datetime(['2023-01-03', '2023-02-01'])
    decisions = ['2023-01-02', '2023-01-31']
    data = {s: pd.DataFrame({'score_monthly_test': v}, index=pd.to_datetime(decisions)) for s, v in {'A': [2, 2], 'B': [1, 1]}.items()}
    (tmp_path / 'fills.jsonl').write_text(json.dumps({'timestamp': '2023-01-03T09:30:00', 'symbol': 'A', 'signed_quantity': 3, 'reason': 'rebalance'}) + '\n')
    (tmp_path / 'corporate_action_journal.json').write_text(json.dumps([{'symbol': 'A', 'kind': 'merger', 'processed_session': '2023-02-01', 'held_size': 3}]))
    _, records = expected_panel({'market': 'US', 'horizon': 'monthly', 'policy': 'test'}, {'calendars': {'monthly': {'decisions': decisions, 'executions': ['2023-01-03', '2023-02-01']}}}, {'markets': {'US': {'top_k': 1, 'budget': 1}}, 'replacement_limit': 1}, data, pd.DataFrame(0., index=dates, columns=list(data)), tmp_path)
    assert records[1]['held_before'] == []
