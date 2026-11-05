import pandas as pd
import pytest

from research.high_quality_factors.sec_form345_identity_snapshot import audit


def fixture():
    membership = pd.DataFrame({'ticker': ['A', 'B', 'C', 'D'],
        'start': pd.to_datetime(['2020-01-01'] * 4),
        'end': pd.to_datetime([None, None, None, '2022-03-31'])})
    filings = pd.DataFrame([
        ['a1', '29-MAR-2022', '1', 'First', 'A'],
        ['a2', '30-MAR-2022', '0000000001', 'First', 'A'],
        ['b1', '29-MAR-2022', '2', 'Second', 'B'],
        ['b2', '30-MAR-2022', '3', 'Third', 'B'],
        ['c1', '31-MAR-2022', '4', 'Too late to prove', 'C'],
        ['d1', '30-MAR-2022', '5', 'Nonmember', 'D'],
    ], columns=['ACCESSION_NUMBER', 'FILING_DATE', 'ISSUERCIK', 'ISSUERNAME', 'ISSUERTRADINGSYMBOL'])
    return membership, filings


def test_strict_date_identity_ambiguity_and_membership_are_preserved():
    result = audit(*fixture())
    assert result['active_labels'] == 3
    assert result['counts'] == {'one_cik': 1, 'multiple_ciks': 1, 'no_exact_filing': 1}
    assert result['labels'][0]['ciks'] == ['0000000001']
    assert result['conflicting_cik_names']['B'] == {'0000000002': ['Second'], '0000000003': ['Third']}
    assert result['labels'][2]['class'] == 'no_exact_filing'


def test_duplicate_filing_or_active_labels_fail_closed():
    m, f = fixture()
    with pytest.raises(ValueError, match='duplicate filing'):
        audit(m, pd.concat([f, f.iloc[[0]]], ignore_index=True))
    with pytest.raises(ValueError, match='duplicate active'):
        audit(pd.concat([m, m.iloc[[0]]], ignore_index=True), f)
