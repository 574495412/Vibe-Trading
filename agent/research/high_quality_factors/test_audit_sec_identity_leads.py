import pandas as pd
import pytest

from research.high_quality_factors.audit_sec_identity_leads import compare


def _fixture():
    intervals = pd.DataFrame({"ticker": ["CB", "CB-201601", "XYZ"],
                              "start": ["2012-01-01"] * 3, "end": ["2013-01-01"] * 3})
    seeds = pd.DataFrame({"ticker": ["CB", "CB", "CB", "XYZ"],
                          "as_of": ["2012-06-29", "2012-06-29", "2013-01-01", "2012-06-29"],
                          "sec_id": ["OLD", "NEW", "OUTSIDE", None],
                          "verdict": ["uncertain", "uncertain", "confirmed", "uncertain"]})
    securities = pd.DataFrame({"sec_id": ["OLD", "NEW", "OUTSIDE"], "figi_source": ["cusip", "ticker", "name"]})
    uncertain = pd.DataFrame({"kind": ["security", "seed"], "sec_id": ["OLD", None],
                              "ticker": ["CB", "XYZ"], "date": ["2012-06-29", "2012-06-29"]})
    disputes = pd.DataFrame({"sec_id": ["NEW"]})
    return intervals, seeds, securities, uncertain, disputes


def test_preserves_same_day_conflict_and_never_strips_historical_suffix():
    result = compare(*_fixture())
    assert result["classification"] == "UNVERIFIED_LEADS_ONLY"
    assert result["membership_label_count"] == 3
    assert result["labels_with_overlap"] == 2
    assert result["labels_without_overlap"] == 1
    assert result["labels_with_same_day_multiple_source_ids"] == 1
    cb = result["per_label"]["CB"]
    assert cb["source_ids"] == ["NEW", "OLD"]
    assert cb["source_disputed_ids"] == ["NEW"]
    assert cb["source_identity_uncertain_ids"] == ["OLD"]
    assert cb["overlap_observations"] == 2  # exclusive end: Jan 2013 omitted
    assert result["per_label"]["CB-201601"]["source_ids"] == []
    assert result["per_label"]["XYZ"]["source_uncertain_seed_dates"] == ["2012-06-29"]


def test_rejects_overlapping_membership_intervals_and_duplicate_security_rows():
    intervals, seeds, securities, uncertain, disputes = _fixture()
    intervals = pd.concat([intervals, intervals.iloc[[0]]], ignore_index=True)
    with pytest.raises(ValueError, match="overlapping"):
        compare(intervals, seeds, securities, uncertain, disputes)
    intervals, seeds, securities, uncertain, disputes = _fixture()
    securities = pd.concat([securities, securities.iloc[[0]]], ignore_index=True)
    with pytest.raises(ValueError, match="duplicate"):
        compare(intervals, seeds, securities, uncertain, disputes)
