"""Apply the sourced HOLX fixed cash claim using the existing native merger contract."""


def repair_holx(config, *, include_ea=False):
    events = config["us_corporate_actions"]
    key = ("HOLX.US", "2026-04-07")
    (original,) = (
        event for event in events if (event["symbol"], event["date"]) == key and event["kind"] == "unsupported"
    )
    assert original["reason"] == "CASH_AND_CONTINGENT_RIGHT"
    repaired = {
        "symbol": key[0],
        "date": key[1],
        "kind": "merger",
        "amount": 76.0,
        "pay_date": None,
        "source": "https://www.sec.gov/Archives/edgar/data/859737/000119312526144632/d135035d8k.htm",
        "effective_time_source": "https://www.nasdaqtrader.com/TraderNews.aspx?id=ECA2026-222",
        "contingent_right": {
            "units_per_share": 1,
            "maximum_cash_per_right": 3.0,
            "modeled_mark_per_right": 0.0,
            "tradable": False,
        },
    }
    events = [repaired if event is original else event for event in events]
    if include_ea:
        (ea,) = (
            event
            for event in events
            if (event["symbol"], event["date"], event["kind"]) == ("EA.US", "2026-08-04", "unsupported")
        )
        assert ea["reason"] == "CASH_MERGER"
        after_close = {
            "symbol": "EA.US",
            "legal_date": "2026-08-04",
            "date": "2026-08-05",
            "kind": "merger",
            "amount": 210.0,
            "pay_date": None,
            "source": "https://www.sec.gov/Archives/edgar/data/712515/000114036126031157/ef20079099_8k.htm",
            "effective_time_source": "https://www.nasdaqtrader.com/TraderNews.aspx?id=ECA2026-545",
        }
        events = [after_close if event is ea else event for event in events]
    return {**config, "us_corporate_actions": events}
