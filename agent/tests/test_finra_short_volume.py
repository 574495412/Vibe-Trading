"""FINRA original-row integrity and dated reported-volume semantics."""

import pytest

from backtest.loaders.finra_short_volume import HEADER, parse_consolidated_daily, finra_available_at


def body(rows, trailer=None, header=HEADER):
    return (header + "\n" + "\n".join(rows) + ("\n" if rows else "") + str(len(rows) if trailer is None else trailer) + "\n").encode()


def test_consolidated_facilities_and_reported_exempt_subset_preserved():
    parsed = parse_consolidated_daily(body(["20230330|AAPL|150|30|300|B,Q,N"]), trade_date="2023-03-30")
    assert parsed["short_includes_exempt"] and parsed["source_rows"] == 1
    assert parsed["rows"][0]["short_volume"] == "150"
    assert parsed["rows"][0]["short_exempt_volume"] == "30"


@pytest.mark.parametrize("raw", [body(["20230330|AAPL|5|0|10|Q"],trailer=2),
    body(["20230329|AAPL|5|0|10|Q"]), body(["20230330|AAPL|5|0|10|Q"]*2),
    body(["20230330|AAPL|5|6|10|Q"]), body(["20230330|AAPL|11|0|10|Q"]),
    body(["20230330|AAPL|5|0|10|O"]), body(["20230330|AAPL|5|0|10|Q,Q"]),
    body(["20230330|AAPL|nan|0|10|Q"]), body(["20230330|AAPL|-1|0|10|Q"])])
def test_invalid_source_not_silently_repaired(raw):
    with pytest.raises(ValueError):
        parse_consolidated_daily(raw, trade_date="2023-03-30")


def test_empty_file_is_known_source_but_no_symbol_is_not_zero_flow():
    parsed = parse_consolidated_daily(body([]), trade_date="2023-03-30")
    assert parsed["source_rows"] == 0 and parsed["rows"] == [] and parsed["missing_symbol_is_unknown"]


def test_dated_fractional_precision_kept_exact_without_integer_truncation():
    raw = body(["20260223|BRK/B|1.250001|0.000001|2.500002|Q,N"])
    parsed = parse_consolidated_daily(raw, trade_date="2026-02-23")
    assert parsed["rows"][0]["short_volume"] == "1.250001"
    assert parsed["rows"][0]["symbol"] == "BRK/B"
    with pytest.raises(ValueError, match="precision"):
        parse_consolidated_daily(body(["20260220|BRK/B|1.25|0|2.5|Q,N"]), trade_date="2026-02-20")
    with pytest.raises(ValueError, match="precision"):
        parse_consolidated_daily(body(["20260223|AAPL|1.0000001|0|2|Q"]), trade_date="2026-02-23")


def test_zero_reported_volumes_are_preserved_not_invented_denominators():
    row = parse_consolidated_daily(body(["20230330|AAPL|0|0|0|Q"]), trade_date="2023-03-30")["rows"][0]
    assert row["total_volume"] == row["short_volume"] == "0"


def test_modeled_availability_follows_new_york_dst_not_observation_close():
    assert finra_available_at("2023-03-10").isoformat() == "2023-03-11T06:00:00+00:00"
    assert finra_available_at("2023-03-13").isoformat() == "2023-03-14T05:00:00+00:00"
