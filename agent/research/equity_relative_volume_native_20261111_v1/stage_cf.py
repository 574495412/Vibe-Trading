"""Restore dated CF Industries dividends needed by the frozen strategy."""
from pathlib import Path

from bs4 import BeautifulSoup
import exchange_calendars as xcals
import pandas as pd
import requests

from common import HERE, read, save, sha

BASE = "https://www.sec.gov/Archives/edgar/data/1324404/"
SOURCES = (
    ("2021-05-05", "000132440421000011/cf-05052021_ex991xearnings.htm",
     "April 28, 2021", "2021-05-17", "2021-05-28"),
    ("2021-08-09", "000132440421000020/cf-08092021_ex991xearnings.htm",
     "July 28, 2021", "2021-08-16", "2021-08-31"),
    ("2021-11-03", "000132440421000030/cf-11032021_ex991xearnings.htm",
     "October 13, 2021", "2021-11-15", "2021-11-30"),
)


def date_text(value):
    date = pd.Timestamp(value)
    return f"{date:%B} {date.day}, {date.year}"


def main():
    from backtest.engines.global_equity import GlobalEquityEngine

    runtime = HERE / "runtime"
    old = runtime / "inputs_US_early_eog_v1"
    new = runtime / "inputs_US_early_cf_v1"
    assert not new.exists()
    calendar = xcals.get_calendar("XNYS", start="2021-01-01", end="2022-01-01")
    metadata = read(old / "prepared.json")
    cfg = read(metadata["markets"]["US"]["base_config"])
    changes = []
    hashes = {str(Path(__file__).resolve()): sha(__file__)}
    for publication, slug, declaration, record, payment in SOURCES:
        response = requests.get(BASE + slug, headers={"User-Agent": "Vibe-Trading Research public-data contact research@vibetrading.example"}, timeout=20)
        response.raise_for_status()
        assert response.url.startswith(BASE)
        path = runtime / "source_material" / f"cf_disclosure_{publication}.html"
        path.write_bytes(response.content)
        hashes[str(path)] = sha(path)
        disclosure = " ".join(BeautifulSoup(response.content, "html.parser").get_text(" ", strip=True).split())
        stamp = pd.Timestamp(publication)
        assert (date_text(publication) in disclosure or f"{stamp:%b}. {stamp.day}, {stamp.year}" in disclosure
                or f"{stamp:%m/%d/%Y}" in disclosure), publication
        expected = (f"On {declaration}, CF Industries’ Board of Directors declared a quarterly dividend of "
                    f"$0.30 per common share. The dividend will be paid on {date_text(payment)} "
                    f"to stockholders of record as of {date_text(record)}.")
        assert expected in disclosure.replace("'", "’"), declaration
        ex = calendar.previous_session(pd.Timestamp(record))
        known = (pd.Timestamp(publication + " 23:59:59", tz="America/New_York")
                 + pd.Timedelta(hours=1)).tz_convert("UTC")
        assert known < calendar.session_open(ex)
        event = dict(
            symbol="CF.US", date=str(ex.date()), kind="dividend", amount=.30, pay_date=payment,
            record_date=record, source=response.url, source_file=str(path), source_sha256=hashes[str(path)],
            known_at_model=known.isoformat(), availability_model="Issuer results release date, NY day end+1h",
            broker_payment_certified=False,
        )
        indexes = [i for i, e in enumerate(cfg["us_corporate_actions"])
                   if (e["symbol"], e["date"]) == (event["symbol"], event["date"])]
        assert len(indexes) == 1
        (index,) = indexes
        before = cfg["us_corporate_actions"][index]
        assert before["kind"] == "unsupported"
        cfg["us_corporate_actions"][index] = event
        changes.append(dict(index=index, before=before, after=event))
    GlobalEquityEngine(cfg, market="us")
    amendment = new / "input_amendment.json"
    save(amendment, dict(changes=changes, source_prepared_sha256=sha(old / "prepared.json"),
                         frozen_factor_scores_and_label_masks_preserved=True))
    config = new / "base_config.json"
    save(config, cfg)
    hashes[str(amendment)] = sha(amendment)
    metadata["source_and_input_hashes"].update(hashes)
    metadata["markets"]["US"].update(base_config=str(config), base_config_sha256=sha(config))
    save(new / "prepared.json", metadata)
    for filename in ("protocol.json", "factor_receipts.json"):
        (new / filename).write_bytes((old / filename).read_bytes())
    print("CF_NATIVE_INPUT", [(r["after"]["date"], r["after"]["amount"]) for r in changes])


if __name__ == "__main__":
    main()
