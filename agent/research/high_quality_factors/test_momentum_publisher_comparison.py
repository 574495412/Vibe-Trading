"""Boundary checks for the fixed descriptive publisher comparison."""
import io
import zipfile

import pandas as pd
import pytest

from research.high_quality_factors.momentum_publisher_comparison import compare, parse_french, parse_openap, verify


def french_zip(month_rows):
    content = "202609 CRSP database\n\n,Mom\n" + month_rows + "\n\n,Mom\n 2020, 99.0\n"
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr("F-F_Momentum_Factor.csv", content)
    return output.getvalue()


def test_french_parser_uses_monthly_block_and_keeps_missing():
    data, _ = parse_french(french_zip("200501, 1.25\n200502, -99.99"))
    assert data == {"2005-01": 1.25, "2005-02": None}


def test_duplicate_and_malformed_dates_are_rejected():
    with pytest.raises(ValueError, match="duplicate"):
        parse_french(french_zip("200501, 1.0\n200501, 2.0"))
    with pytest.raises(ValueError, match="malformed"):
        parse_french(french_zip("2005, 1.0"))
    with pytest.raises(ValueError, match="duplicate"):
        parse_openap(pd.DataFrame({"date": ["2005-01-01", "2005-01-31"], "Mom12m": [1.0, 2.0]}))


def test_missing_pairs_are_unknown_and_not_zero_filled():
    result = compare({"2005-01": 1.0, "2005-02": -2.0}, {"2005-01": 2.0, "2005-02": None})
    assert result["status"] == "UNKNOWN"
    assert result["monthly"][1]["missing"] == ["openap"]
    assert result["windows"]["all"]["paired"] == 1
    assert result["windows"]["all"]["pearson_correlation"] is None
    assert result["windows"]["all"]["mean_difference_pp"] == 1.0


def test_sign_and_monthly_difference_are_not_compounded():
    f = {"2005-01": 1.0, "2005-02": -2.0, "2005-03": 0.0}
    o = {"2005-01": -1.0, "2005-02": -1.0, "2005-03": 0.0}
    result = compare(f, o)
    assert result["windows"]["all"]["sign_agreement"] == pytest.approx(2 / 3)
    assert result["windows"]["all"]["mean_difference_pp"] == pytest.approx(-1 / 3)
    assert result["largest_absolute_differences"][0]["month"] == "2005-01"


def test_input_hash_mismatch_is_rejected_before_parsing(tmp_path):
    path = tmp_path / "data"
    path.write_bytes(b"untrusted")
    with pytest.raises(ValueError, match="pinned input mismatch"):
        verify(path, "0" * 64)
