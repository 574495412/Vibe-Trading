import pandas as pd

from research.high_quality_factors.hf_2005_label_diagnostic import snapshot, variants


def test_text_candidates_are_limited_and_never_guess_bankruptcy_suffix():
    assert variants("ABS-200606") == ("ABS",)
    assert variants("LEHMQ-201203") == ("LEHMQ",)
    assert variants("BRK.B") == ("BRK-B",)
    assert variants("BRK-B") == ("BRK.B",)
    assert variants("LEH") == ()


def test_snapshot_counts_only_one_valid_exact_open_and_later_not_close():
    start = pd.Timestamp("2005-02-01 14:30", tz="UTC")
    end = pd.Timestamp("2005-02-01 21:00", tz="UTC")
    rows = pd.DataFrame({"timestamp": [start, start + pd.Timedelta(minutes=1), end],
                         "open": [25., 25.1, 25.2], "volume": [10., 20., 30.]})
    result = snapshot(rows, start, end)
    assert result["rows_day"] == 3
    assert result["rows_regular_later"] == 1
    assert result["rows_open"] == 1
    assert result["open_positive_unique"] is True
    duplicate = pd.concat([rows, rows.iloc[[0]]], ignore_index=True)
    assert snapshot(duplicate, start, end)["open_positive_unique"] is False
    invalid = rows.copy()
    invalid.loc[0, "volume"] = 0
    assert snapshot(invalid, start, end)["open_positive_unique"] is False
