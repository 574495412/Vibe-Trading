"""Check exact open and membership denominator semantics of the source audit."""
import pandas as pd
import pyarrow as pa

from research.high_quality_factors.hf_minute_coverage_audit import summarize


def test_member_exact_open_later_and_unmatched_example_are_separate():
    day = "2005-01-03"
    start = pd.Timestamp("2005-01-03 14:30", tz="UTC")
    end = pd.Timestamp("2005-01-03 21:00", tz="UTC")
    df = pd.DataFrame({"ticker": ["AAPL", "IBM", "LEH"],
                       "timestamp": [start, start + pd.Timedelta(minutes=1), start + pd.Timedelta(minutes=1)],
                       "open": [10.0, 20.0, 30.0], "volume": [1.0, 2.0, 3.0]})
    result = summarize(day, ["AAPL", "IBM", "MISS"], pa.Table.from_pandas(df), start, end)
    assert result["member_labels"] == 3
    assert result["with_exact_open_row"] == 1
    assert result["without_open_but_later_regular"] == 1
    assert result["without_any_day_row"] == ["MISS"]
    assert not result["examples"]["LEH"]["member_label"]
    assert result["examples"]["LEH"]["first_regular"]["timestamp_utc"] == "2005-01-03T14:31:00+00:00"


def test_duplicate_and_invalid_open_do_not_become_positive_coverage():
    day = "2023-03-10"
    start = pd.Timestamp("2023-03-10 14:30", tz="UTC")
    df = pd.DataFrame({"ticker": ["SIVB", "SIVB"], "timestamp": [start, start],
                       "open": [0.0, float("nan")], "volume": [3.0, 4.0]})
    result = summarize(day, ["SIVB"], pa.Table.from_pandas(df), start, start + pd.Timedelta(hours=6))
    assert result["with_exact_open_row"] == 1
    assert result["with_positive_exact_open_and_volume"] == 0
    assert result["duplicate_open_labels"] == {"SIVB": 2}
