from hashlib import sha256

import pandas as pd
import pytest

from research.high_quality_factors import source_identity_cases as audit


@pytest.fixture
def fixture(tmp_path, monkeypatch):
    pd.DataFrame({"ticker": ["A"], "date": pd.to_datetime(["2022-01-03"]),
                  "open": [10.], "close": [11.], "source": ["fixture"]}).to_parquet(tmp_path / "prices.parquet")
    pd.DataFrame({"ticker": ["A"], "start": pd.to_datetime(["2021-01-01"]),
                  "end": pd.to_datetime(["2022-01-05"])}).to_parquet(tmp_path / "membership_intervals.parquet")
    pd.DataFrame({"ticker": ["A"], "date": ["2022-01-04"], "kind": ["fixture"]}).to_csv(tmp_path / "no_trade_days.csv", index=False)
    hashes = {name: sha256((tmp_path / name).read_bytes()).hexdigest() for name in audit.HASHES}
    monkeypatch.setattr(audit, "HASHES", hashes)
    monkeypatch.setattr(audit, "CASES", {"A": ("2022-01-03", "2022-01-04", "2022-01-05")})
    return tmp_path


def test_distinguishes_membership_prices_and_publisher_flags(fixture):
    rows = audit.inspect(fixture)["cases"]
    assert rows[0]["source_membership_active"] and rows[0]["open_positive"]
    assert rows[1]["source_membership_active"] and rows[1]["publisher_no_trade_flag"]
    assert not rows[1]["price_row_present"] and rows[1]["open_positive"] is None
    assert not rows[2]["source_membership_active"]  # exclusive end date


def test_changed_file_is_rejected_before_analysis(fixture):
    (fixture / "no_trade_days.csv").write_text("changed")
    with pytest.raises(ValueError, match="hash mismatch"):
        audit.inspect(fixture)
