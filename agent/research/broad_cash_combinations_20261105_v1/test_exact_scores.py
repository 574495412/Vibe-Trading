from decimal import Decimal as D
from fractions import Fraction as F
import pytest
from research.broad_cash_combinations_20261105_v1.formation_v2 import rank_exact, blend_exact
from research.broad_cash_combinations_20261105_v1.formation import selection


def test_blended_mathematical_ties_follow_cik_not_rounding_noise():
    ranks = {'F': {'001': F(5, 11), '002': F(1, 11)}, 'I': {'001': F(6, 11), '002': F(10, 11)}}
    scores = blend_exact(ranks, {'F': '0.5', 'I': '0.5'})
    assert scores == {'001': F(1, 2), '002': F(1, 2)}
    allocation = selection(scores, {'001': ['A'], '002': ['B']}, ['A', 'B'], top=1)
    assert allocation['selected_issuers'] == ['001']
    # Demonstrate the prior numeric failure; no economic observations are used.
    assert D('.5') * (D(1) / D(11)) + D('.5') * (D(10) / D(11)) > D('.5')


def test_exact_ranks_are_scale_invariant_and_preserve_negative_ties():
    x = {'a': -2, 'b': -2, 'c': 7}
    assert rank_exact(x) == {'a': F(3, 8), 'b': F(3, 8), 'c': F(3, 4)}
    assert rank_exact({k: v * 1000 for k, v in x.items()}) == rank_exact(x)


def test_blend_rejects_mismatched_masks_and_weight_budget():
    with pytest.raises(ValueError):
        blend_exact({'F': {'a': F(1, 2)}, 'I': {}}, {'F': '.5', 'I': '.5'})
    with pytest.raises(ValueError):
        blend_exact({'F': {'a': F(1, 2)}}, {'F': '.6'})
