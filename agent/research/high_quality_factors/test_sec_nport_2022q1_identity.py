"""Small invented fixtures for exact labels, timing and ambiguous IDs."""
from pathlib import Path
from zipfile import ZipFile
import pandas as pd
import pytest
from research.high_quality_factors import sec_nport_2022q1_identity as m
from research.high_quality_factors.sec_nport_2022q1_ec_sensitivity import classify


def fixture(tmp_path, monkeypatch, *, duplicate_member=False, duplicate_holding=False):
    membership = pd.DataFrame({'ticker': ['A', 'B', 'C'] + (['A'] if duplicate_member else []),
                               'start': pd.to_datetime(['2020-01-01'] * (4 if duplicate_member else 3)),
                               'end': pd.to_datetime([None] * (4 if duplicate_member else 3))})
    members = tmp_path / 'members.parquet'
    membership.to_parquet(members)
    protocol = tmp_path / 'protocol.md'
    protocol.write_text('invented fixture')
    archive = tmp_path / 'source.zip'
    submissions = ('ACCESSION_NUMBER\tFILING_DATE\tREPORT_DATE\tSUB_TYPE\n'
                   'old\t30-MAR-2022\t28-FEB-2022\tNPORT-P\n'
                   'same\t31-MAR-2022\t28-FEB-2022\tNPORT-P\n'
                   'bad\t01-MAR-2022\t28-FEB-2022\tNPORT-NP\n')
    identifiers = ('HOLDING_ID\tIDENTIFIER_TICKER\n'
                   '1\tA\n2\tA\n3\tB\n4\tC\n5\t\n')
    holdings = ('ACCESSION_NUMBER\tHOLDING_ID\tISSUER_CUSIP\n'
                'old\t1\t123456789\nold\t2\t000000000\n'
                'old\t3\t987654321\nsame\t4\t111111111\n')
    if duplicate_holding:
        holdings += 'old\t1\t123456789\n'
    with ZipFile(archive, 'w') as z:
        z.writestr('SUBMISSION.tsv', submissions)
        z.writestr('IDENTIFIERS.tsv', identifiers)
        z.writestr('FUND_REPORTED_HOLDING.tsv', holdings)
    monkeypatch.setattr(m, 'ARCHIVE', archive)
    monkeypatch.setattr(m, 'MEMBERS', members)
    monkeypatch.setattr(m, 'PROTOCOL', protocol)
    monkeypatch.setattr(m, 'EXPECTED', {p: m.digest(p) for p in (archive, members, protocol)})


def test_exact_timing_open_end_conflict_and_zero_placeholder(tmp_path, monkeypatch):
    fixture(tmp_path, monkeypatch)
    result = m.run()
    assert result['status'] == 'POST_HOC_NOT_ADMITTED'
    assert result['counts']['target_labels'] == 3
    assert result['counts']['eligible_filings'] == 1
    assert result['counts']['eligible_matched_holding_rows'] == 3
    assert result['counts']['eligible_matched_holdings_nine_zeros'] == 1
    assert result['counts']['identifier_rows_without_ticker'] == 1
    assert result['target_label_cusip_classes'] == {
        'multiple_literal_nine_character_cusips': 1,
        'no_nine_character_cusip': 1,
        'one_literal_nine_character_cusip': 1,
    }


@pytest.mark.parametrize('kwargs,message', [({'duplicate_member': True}, 'ambiguous active'),
                                              ({'duplicate_holding': True}, 'duplicate matched')])
def test_ambiguous_join_fails_closed(tmp_path, monkeypatch, kwargs, message):
    fixture(tmp_path, monkeypatch, **kwargs)
    with pytest.raises(ValueError, match=message):
        m.run()


def test_posthoc_filter_retains_primary_and_excludes_zero_only_for_ec():
    result = classify({'A', 'B', 'C'}, [('A', 'EC', '123456789'), ('A', 'DE', '999999999'),
                                       ('A', 'EC', '000000000'), ('B', 'EC', 'ABCDEFGHI'),
                                       ('B', 'DBT', 'ABC'), ('C', '', '')])
    assert result['primary_all_asset_classes'] == {'multiple_literal_nine_character_cusips': 1,
                                                     'no_nine_character_cusip': 1,
                                                     'one_literal_nine_character_cusip': 1}
    assert result['posthoc_ec_nonzero_classes'] == {'no_nine_character_cusip': 1,
                                                      'one_literal_nine_character_cusip': 2}
    assert result['posthoc_ec_nonzero_rows'] == 2
    with pytest.raises(ValueError, match='outside fixed'):
        classify({'A'}, [('B', 'EC', '123456789')])
