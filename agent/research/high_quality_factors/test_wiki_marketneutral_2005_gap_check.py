"""Exercise exact-label classification without treating fixture prices as data."""
import hashlib
import json
import zipfile

import pytest

from research.high_quality_factors import wiki_marketneutral_2005_gap_check as target


def test_exact_labels_dates_invalids_duplicates_and_pinned_inputs(tmp_path, monkeypatch):
    dates = [f'2005-{month:02d}-01' for month in range(1, 13)]
    months = []
    for i, day in enumerate(dates):
        count = 132 if i < 11 else 127
        months.append({'next_session': day, 'source_labels': [
            {'ticker': f'T{j:03d}', 'daily_open_category': 'missing_open'} for j in range(count)]})
    prior = tmp_path / 'prior.json'
    prior.write_text(json.dumps({'months': months}))
    archive = tmp_path / 'source.zip'
    with zipfile.ZipFile(archive, 'w') as out:
        out.writestr(target.MEMBER, 'ticker,date,open\n'
                     'T000,2005-01-01,10\n'
                     'T001,2005-01-01,0\n'
                     'T002,2005-01-01,10\n'
                     'T002,2005-01-01,11\n'
                     'T003-200901,2005-01-01,10\n'
                     'T004,2004-12-31,10\n')
    monkeypatch.setattr(target, 'EXPECTED', hashlib.sha256(archive.read_bytes()).hexdigest())
    monkeypatch.setattr(target, 'RECEIPT_SHA', hashlib.sha256(prior.read_bytes()).hexdigest())
    result = target.check(archive, prior)
    assert result['status'] == 'NOT_ADMITTED_DATA_ONLY'
    assert result['target_label_date_pairs'] == 1579
    assert result['unique_positive_open_row'] == 1
    assert result['duplicate_or_nonpositive'] == 2
    assert result['no_exact_label_row'] == 1576
    archive.write_bytes(archive.read_bytes() + b'tamper')
    with pytest.raises(ValueError, match='pinned hashes'):
        target.check(archive, prior)
