"""Schema and per-share availability probes; never a portfolio or return."""
import sys

from common import HERE, ROOT, read, save, sha

sys.path.insert(0, str(ROOT / "agent"))
from backtest.engines.timed_dividends import TimedDividends


def main():
    facts = {r["event_id"]: r for r in read(HERE / "bank_event_facts.json")}
    rows = []
    for old in read(HERE / "native_schema_probe_v1.json"):
        event = old["technical_config"]
        fact = facts[event["dividend_id"]]
        assert event["conversion_date"] == fact["actual_conversion_date"]
        assert event["conversion_known_date"] == fact["final_amount_known_date"]
        book = TimedDividends([event], [])
        row = {"event_id": event["dividend_id"], "schema_status": "accepted",
               "exact_fixing_day": event["conversion_date"], "input_admission": "NOT_ADMITTED",
               "technical_config": event}
        try:
            mark = book.mark(event["dividend_id"], event["date"])
            assert not fact["final_amount_not_usable_at_ex_open"]
            assert mark["phase"] == "final_conversion" and not mark["released"]
            assert abs(mark["net_hkd_per_share"] - float(fact["final_hkd_per_share_decimal"])) < 1e-12
            row.update(ex_date_without_FX="already_public_final_amount", mark=mark)
        except ValueError as exc:
            assert str(exc).startswith("MISSING_OBSERVED_DIVIDEND_FX:")
            assert fact["final_amount_not_usable_at_ex_open"]
            row.update(ex_date_without_FX="correctly_failed_missing_observed_FX", error=str(exc))
        rows.append(row)
    assert len(rows) == 33
    assert sum(r["exact_fixing_day"] is None for r in rows) == 21
    assert sum(r["ex_date_without_FX"] == "correctly_failed_missing_observed_FX" for r in rows) == 6
    save(HERE / "native_schema_probe_v2.json", {
        "source_sha256": sha(ROOT / "agent/backtest/engines/timed_dividends.py"),
        "schema_accepted": 33, "already_public_final_amount_at_ex_open": 27,
        "correctly_failed_missing_observed_FX": 6, "exact_fixing_day_undisclosed": 21,
        "withholding": "explicit zero-tax engineering scenario, not actual user tax",
        "accounts_or_return_series": 0, "input_admission": "NOT_ADMITTED", "rows": rows})
    print("33 accepted; 27 public final marks; 6 fail missing observed FX; 0 accounts")


if __name__ == "__main__":
    main()
