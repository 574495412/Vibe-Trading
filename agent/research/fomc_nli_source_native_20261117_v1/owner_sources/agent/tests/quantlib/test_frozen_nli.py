import math
import pytest
from src.quantlib.frozen_nli import entailment_scores, aggregate_blocks, LegacySentencePiece


def test_entailment_across_hypotheses_not_nli_classes():
    logits = [[1000, 99999, -99], [1001, -9999, 42], [1002, 8, 9]]
    actual = entailment_scores(logits)
    assert actual == pytest.approx([math.exp(-2)/(1+math.exp(-1)+math.exp(-2)),
                                   math.exp(-1)/(1+math.exp(-1)+math.exp(-2)),
                                   1/(1+math.exp(-1)+math.exp(-2))])


def test_full_content_weighting_and_fixed_ties():
    actual = aggregate_blocks([dict(start=0,end=192,scores=[1,0,0]),dict(start=192,end=193,scores=[0,1,0])])
    assert actual['scores']['hawkish'] == pytest.approx(192/193)
    assert actual['tokens'] == 193
    assert aggregate_blocks([dict(start=0,end=1,scores=[.5,.5,0])])['stance'] == 'hawkish'


@pytest.mark.parametrize('blocks', [[],[dict(start=1,end=2,scores=[1,0,0])],
    [dict(start=0,end=193,scores=[1,0,0])],[dict(start=0,end=1,scores=[float('nan'),0,1])],
    [dict(start=0,end=1,scores=[0,0,0])]])
def test_invalid_partition_or_probabilities(blocks):
    with pytest.raises(ValueError): aggregate_blocks(blocks)


@pytest.mark.parametrize('logits', [[],[[0,0,0]],[[0,0,0],[0,0,0],[float('inf'),0,0]]])
def test_invalid_logits(logits):
    with pytest.raises(ValueError): entailment_scores(logits)


def test_paired_input_and_no_truncation():
    assert LegacySentencePiece.pair([7,8],[9]) == [1,7,8,2,9,2]
    with pytest.raises(ValueError): LegacySentencePiece.pair(list(range(250)),list(range(10)))
