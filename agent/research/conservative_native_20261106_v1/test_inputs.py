import importlib.util
from pathlib import Path
import sys

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from build_inputs import unit_admitted  # noqa: E402
from prepare import select_targets  # noqa: E402


def test_share_units_ignore_future_events_but_reject_effective_and_gaps():
    snaps = [{'status': 'AVAILABLE_REPORTED_SHARES', 'observation_date': '2020-01-01'}] * 24
    assert unit_admitted(snaps, '2022-01-31', [{'session': '2022-02-01'}])
    assert not unit_admitted(snaps, '2022-01-31', [{'session': '2022-01-15'}])
    assert not unit_admitted(snaps[:-1], '2022-01-31', [])
    assert not unit_admitted(snaps[:-1] + [{'status': 'UNKNOWN'}], '2022-01-31', [])


def test_native_selection_matches_independent_tied_ranks_and_half_universe():
    spec = importlib.util.spec_from_file_location('cf_test_signal', HERE / 'signal_template.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    pool = [f'{i:010}' for i in range(1, 241)]
    rng = np.random.default_rng(648)
    values = {k: {c: float(v) for c,v in zip(pool, rng.integers(0, 10, len(pool)))} for k in ['LOWVOL','MOM','NPY']}
    expected, half, _ = select_targets(pool, values)
    assert len(expected['CF100']) == 100
    assert len(expected['CF10P']) == 24
    assert set(expected['CF10P']) <= set(half)
    idx = pd.date_range('2023-03-31', periods=3)
    data = {c: pd.DataFrame({'issuer_key': int(c), 'eligible': 1,
                             **{'score_' + k: values[k][c] for k in values}}, index=idx) for c in pool}
    for name, picked in expected.items():
        mod.MODE = name
        weights = mod.SignalEngine().generate(data)
        for c, series in weights.items():
            np.testing.assert_allclose(series, 1 / len(picked) if c in picked else 0)
