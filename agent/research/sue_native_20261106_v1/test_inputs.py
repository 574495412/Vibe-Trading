import pandas as pd

from build_eps import quarter_records, select
import signal_template


def test_release_clock_restatement_and_quarter_retention():
    metadata = [
        {"accessionNumber": "original", "form": "10-Q", "reportDate": "2022-09-30", "filingDate": "2022-11-01", "acceptanceDateTime": "2022-11-01T14:00:00Z"},
        {"accessionNumber": "annual", "form": "10-K", "reportDate": "2022-12-31", "filingDate": "2023-02-01", "acceptanceDateTime": "2023-02-01T14:00:00Z"},
        {"accessionNumber": "amend", "form": "10-Q/A", "reportDate": "2022-09-30", "filingDate": "2023-02-02", "acceptanceDateTime": "2023-02-02T14:00:00Z"},
    ]
    facts = [
        {"accn": "original", "filed": "2022-11-01", "start": "2022-07-01", "end": "2022-09-30", "val": 1.0},
        {"accn": "annual", "filed": "2023-02-01", "start": "2022-01-01", "end": "2022-12-31", "val": 8.0},
        {"accn": "amend", "filed": "2023-02-02", "start": "2022-07-01", "end": "2022-09-30", "val": 2.0},
    ]
    records = quarter_records(metadata, facts)
    assert len(records) == 2  # Annual EPS cannot masquerade as Q4.
    assert select(records, pd.Timestamp("2022-11-01T14:59:00Z"))["value"] is None
    assert select(records, pd.Timestamp("2022-11-01T15:00:00Z"))["value"] == "1.0"
    assert select(records, pd.Timestamp("2023-02-01T21:00:00Z"))["value"] == "1.0"
    assert select(records, pd.Timestamp("2023-02-02T15:00:00Z"))["value"] == "2.0"
    assert select(records, pd.Timestamp("2023-05-01T15:00:00Z"))["status"] == "STALE"


def test_conflicting_current_quarter_does_not_fall_back():
    m = [{"accessionNumber": "a", "form": "10-Q", "reportDate": "2023-03-31", "filingDate": "2023-05-01", "acceptanceDateTime": "2023-05-01T14:00:00Z"}]
    facts = [{"accn": "a", "filed": "2023-05-01", "start": "2023-01-01", "end": "2023-03-31", "val": v} for v in [1, 2]]
    assert select(quarter_records(m, facts), pd.Timestamp("2023-05-02T00:00:00Z"))["status"] == "CONFLICT"


def test_issuer_weights_share_classes_and_end_of_quote(monkeypatch):
    monkeypatch.setattr(signal_template, "MODE", "SUE")
    dates = pd.date_range("2023-01-01", periods=2)
    data = {}
    for symbol, key, score in [("A1", 1, 10), ("A2", 1, 10), ("B", 2, 5)]:
        data[symbol] = pd.DataFrame({"issuer_key": key, "score_SUE": score, "eligible": 1.0}, index=dates)
    result = signal_template.SignalEngine().generate(data)
    assert result["A1"].iloc[0] == .5 and result["A2"].iloc[0] == .5 and result["B"].iloc[0] == 0
    data["A2"] = data["A2"].iloc[:1]
    result = signal_template.SignalEngine().generate(data)
    assert result["A1"].iloc[1] == 0 and result["B"].iloc[1] == 1
