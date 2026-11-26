"""Synthetic source-rule goldens, clock boundaries and strict numerical guards."""
import json
import math

import numpy as np
import pandas as pd
import pytest

from src.quantlib import anticor_allocation as module
from src.quantlib.anticor_allocation import anticorrelation_allocation as allocate


def frame(values):
    data = np.asarray(values, dtype=float)
    if data.ndim == 1:
        data = data[:, None]
    return pd.DataFrame(data, index=pd.bdate_range('2024-01-02', periods=len(data)),
                        columns=[f's{i}' for i in range(data.shape[1])])


def centered_pearson(left, right):
    """Independent centered scalar arithmetic, not source population moments."""
    x, y = list(map(float, left)), list(map(float, right))
    mx, my = math.fsum(x) / len(x), math.fsum(y) / len(y)
    a, b = [v - mx for v in x], [v - my for v in y]
    variance = math.fsum(v * v for v in a) * math.fsum(v * v for v in b)
    return math.fsum(u * v for u, v in zip(a, b)) / math.sqrt(variance) if variance else math.nan


def scalar_replay(values, window):
    """Small independent golden oracle; no source imports or wealth accounting."""
    values = np.asarray(values, dtype=float)
    weights = [1. / values.shape[1]] * values.shape[1]
    for t in range(2 * window - 1, len(values)):
        whole = values[t - 2 * window + 1:t + 1]
        if not np.isfinite(whole).all() or not (whole > 0).all():
            continue
        old, current = whole[:window], whole[window:]
        means = [math.fsum(current[:, i]) / window for i in range(values.shape[1])]
        matrix = [[centered_pearson(current[:, i], old[:, j])
                   for j in range(values.shape[1])] for i in range(values.shape[1])]
        claims = [[0.] * len(weights) for _ in weights]
        for i in range(len(weights)):
            for j in range(len(weights)):
                if i != j and means[i] > means[j] and matrix[i][j] > 0:
                    claims[i][j] = (matrix[i][j] + (-matrix[i][i] if matrix[i][i] < 0 else 0.)
                                     + (-matrix[j][j] if matrix[j][j] < 0 else 0.))
        flow = [[weights[i] * c / math.fsum(claims[i]) if math.fsum(claims[i]) else 0.
                 for c in claims[i]] for i in range(len(weights))]
        weights = [weights[i] + math.fsum(row[i] for row in flow) - math.fsum(flow[i])
                   for i in range(len(weights))]
    return weights


def test_hand_golden_both_negative_auto_bonuses_and_final_observation():
    # Current A=[6,4],B=[1,3]; old A=[1,3],B=[4,2].
    # M=[[-1,+1],[+1,-1]], mu=[5,2]: only A->B, claim=3.
    data = frame([[1, 4], [3, 2], [6, 1], [4, 3]])
    weights, diagnostic = allocate(data, window=2)
    np.testing.assert_array_equal(weights, [0., 1.])
    assert diagnostic['final_correlations'] == [[-1., 1.], [1., -1.]]
    assert diagnostic['final_claims'] == [[0., 3.], [0., 0.]]
    assert diagnostic['final_transfers'] == [[0., .5], [0., 0.]]
    assert diagnostic['final_weights_before_update'] == [.5, .5]
    assert diagnostic['terminal_next_day_update_applied']
    assert diagnostic['last_update_date'] == data.index[-1].date().isoformat()
    # B[-1] from the source batch would still be uniform before this update.
    np.testing.assert_array_equal(allocate(data.iloc[:-1], window=2)[0], [.5, .5])


def test_current_i_previous_j_is_not_transposed_or_log_input():
    data = frame([[1, 4], [2, 1], [4, 2], [8, 4], [5, 1], [6, 2]])
    weights, diagnostic = allocate(data, window=3)
    assert diagnostic['final_correlations'][0][1] == pytest.approx(1.)
    assert diagnostic['final_correlations'][1][0] == pytest.approx(-.5)
    assert diagnostic['final_means'] == pytest.approx([19/3, 7/3])
    np.testing.assert_array_equal(weights, [0., 1.])
    np.testing.assert_allclose(weights, scalar_replay(data, 3), atol=1e-14)


def test_nan_diagonals_remove_only_bonuses_not_valid_cross_claim():
    data = frame([[1, 1], [1, 3], [4, 1], [6, 1]])
    weights, diagnostic = allocate(data, window=2)
    assert diagnostic['final_correlations'][0][0] is None
    assert diagnostic['final_correlations'][1][1] is None
    assert diagnostic['final_claims'] == [[0., 1.], [0., 0.]]
    np.testing.assert_array_equal(weights, [0., 1.])
    json.dumps(diagnostic, allow_nan=False)


def test_hand_golden_simultaneous_donors_and_proportional_split():
    before = np.array([.5, .25, .25])
    matrix = np.array([[0., 1., 3.], [0., 0., 0.], [2., 1., 0.]])
    result, claims, transfer = module._claim_transfer(before, matrix, np.array([3., 1., 2.]))
    # mu2 < mu0 suppresses 2->0, but 2->1 is allowed.
    np.testing.assert_array_equal(claims, [[0, 1, 3], [0, 0, 0], [0, 1, 0]])
    np.testing.assert_array_equal(transfer, [[0, .125, .375], [0, 0, 0], [0, .25, 0]])
    np.testing.assert_array_equal(result, [0., .625, .375])
    np.testing.assert_array_equal(before, [.5, .25, .25])


@pytest.mark.parametrize('values', [np.ones((80, 3)), np.tile([2., 1.], (80, 1)), np.full((80, 2), 1.1)])
def test_constant_windows_no_claim_no_drift_and_no_cash(values):
    weights, diagnostic = allocate(frame(values))
    np.testing.assert_array_equal(weights, np.full(values.shape[1], 1 / values.shape[1]))
    assert diagnostic['transfer_steps'] == 0 and diagnostic['positive_claims'] == 0
    assert not diagnostic['price_drift'] and not diagnostic['account_NAV_computed']
    assert diagnostic['nonpositive_variance_pairs'] > 0
    assert diagnostic['sum_weights'] == pytest.approx(1.)
    json.dumps(diagnostic, allow_nan=False)


@pytest.mark.parametrize('rows', [0, 1, 30, 59])
def test_short_core_history_is_explicit_warmup_only(rows):
    weights, diagnostic = allocate(frame(np.ones((rows, 2))))
    np.testing.assert_array_equal(weights, [.5, .5])
    assert diagnostic['warmup'] and diagnostic['status'] == 'warmup_uniform'
    assert not diagnostic['terminal_next_day_update_applied']


def test_exact_sixty_ratios_process_one_mature_update():
    weights, diagnostic = allocate(frame(np.ones((60, 2))))
    assert diagnostic['complete_window_steps'] == 1
    assert not diagnostic['warmup']
    assert diagnostic['terminal_next_day_update_applied']
    np.testing.assert_array_equal(weights, [.5, .5])


@pytest.mark.parametrize('bad', [np.nan, np.inf, -np.inf, 0., -1.])
def test_unknown_final_matrix_never_returns_uniform(bad):
    data = frame(np.ones((80, 2)))
    data.iloc[-60, 0] = bad
    with pytest.raises(ValueError, match='UNKNOWN_ANTICOR_CURRENT_PATTERN'):
        allocate(data)


def test_historical_unknown_skips_whole_date_without_reset_or_compression():
    data = frame([[1, 4], [3, 2], [6, 1], [4, 3], [np.nan, 1]] + [[1, 1]] * 5)
    before = data.copy(deep=True)
    weights, diagnostic = allocate(data, window=2)
    np.testing.assert_array_equal(weights, [0., 1.])
    assert diagnostic['incomplete_window_steps'] == 4  # row4 stays in windows4..7.
    assert diagnostic['complete_window_steps'] == 3  # windows ending3,8,9.
    assert diagnostic['history_rows'] == 10
    pd.testing.assert_frame_equal(data, before)
    np.testing.assert_allclose(weights, scalar_replay(data, 2), atol=1e-14)


def test_leading_unknown_is_not_filled_with_one():
    data = frame(np.ones((80, 2)))
    data.iloc[0] = np.nan
    weights, diagnostic = allocate(data)
    assert diagnostic['incomplete_window_steps'] == 1
    assert diagnostic['complete_window_steps'] == 20
    np.testing.assert_array_equal(weights, [.5, .5])


def test_infinite_correlation_is_unknown_even_without_outgoing_mean_order():
    with pytest.raises(ValueError, match='INFINITE_CORRELATION'):
        module._claim_transfer(np.array([.5, .5]), np.array([[0., np.inf], [0., 0.]]), np.ones(2))


@pytest.mark.parametrize('result', [[-.001, 1.001], [.5, .500001], [math.nan, .5]])
def test_each_raw_step_rejects_bad_feasibility_without_repair(monkeypatch, result):
    monkeypatch.setattr(module, '_claim_transfer', lambda *args: (np.array(result), np.zeros((2, 2)), np.zeros((2, 2))))
    with pytest.raises(ValueError, match='WEIGHT_FEASIBILITY'):
        allocate(frame(np.ones((4, 2))), window=2)


def test_tiny_terminal_negative_is_unknown_not_clipped(monkeypatch):
    raw = np.array([-5e-13, 1 + 5e-13])
    monkeypatch.setattr(module, '_claim_transfer', lambda *args: (raw.copy(), np.zeros((2, 2)), np.zeros((2, 2))))
    with pytest.raises(ValueError, match='NEGATIVE_TERMINAL_WEIGHT'):
        allocate(frame(np.ones((4, 2))), window=2)
    np.testing.assert_array_equal(raw, [-5e-13, 1 + 5e-13])


def test_actual_future_prefix_and_default_window_are_unchanged():
    data = frame(np.tile([2., 1.], (110, 1)))
    cutoff = data.index[79]
    weights, diagnostic = allocate(data.loc[:cutoff])
    changed = data.copy()
    changed.loc[changed.index > cutoff] = np.nan
    actual, report = allocate(changed.loc[:cutoff])
    pd.testing.assert_series_equal(weights, actual, check_exact=True)
    assert diagnostic == report and diagnostic['window'] == 30
    assert diagnostic['last_update_date'] == cutoff.date().isoformat()


def test_ordered_asset_labels_are_preserved_and_one_asset_is_supported():
    data = frame(np.ones((80, 1)))
    data.columns = ['Z.US']
    weights, _ = allocate(data)
    assert weights.to_dict() == {'Z.US': 1.}


@pytest.mark.parametrize('bad', [True, 1, 2., 0, -1, '30', None])
def test_invalid_windows_rejected(bad):
    with pytest.raises(ValueError, match='integer window'):
        allocate(frame(np.ones((80, 2))), window=bad)


@pytest.mark.parametrize('problem', ['not_frame', 'no_assets', 'duplicate_assets', 'duplicate_days', 'reverse', 'tz', 'nonmidnight'])
def test_invalid_ratio_frame_contract(problem):
    data = frame(np.ones((80, 2)))
    if problem == 'not_frame': data = data.to_numpy()
    elif problem == 'no_assets': data = data.iloc[:, :0]
    elif problem == 'duplicate_assets': data.columns = ['s', 's']
    elif problem == 'duplicate_days': data.index = pd.DatetimeIndex([data.index[0]] * len(data))
    elif problem == 'reverse': data = data.iloc[::-1]
    elif problem == 'tz': data.index = data.index.tz_localize('UTC')
    else: data.index = data.index + pd.Timedelta(hours=1)
    with pytest.raises(ValueError):
        allocate(data)
