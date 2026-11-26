"""Restore documented Rollins common-share cash events in the native input."""
from copy import deepcopy
from pathlib import Path
import re

from bs4 import BeautifulSoup
import exchange_calendars as xcals
import pandas as pd
import requests

from common import HERE, read, save, sha

BASE = "https://www.rollins.com/investors/"
SOURCES = (
    ("2021-01-26", BASE + "financial-information/sec-filings/content/0001171200-21-000028/i21031_ex99-1.htm"),
    ("2021-04-27", BASE + "press-releases/detail/13/rollins-inc-announces-regular-quarterly-cash-dividend"),
    ("2021-07-27", BASE + "press-releases/detail/7/rollins-inc-announces-regular-quarterly-cash-dividend"),
    ("2021-10-26", BASE + "financial-information/sec-filings/content/0000084839-21-000011/rol-20211026ex991dfd2ee.htm"),
)
DATE = r"([A-Za-z]+ \d{1,2}, \d{4})"


def main():
    from backtest.engines.global_equity import GlobalEquityEngine

    runtime = HERE / "runtime"
    old = runtime / "inputs_US_early_v2"
    new = runtime / "inputs_US_early_rol_v1"
    assert not new.exists()
    material = runtime / "source_material"
    calendar = xcals.get_calendar("XNYS", start="2020-12-01", end="2022-01-01")
    metadata = read(old / "prepared.json")
    cfg = read(metadata["markets"]["US"]["base_config"])
    original = deepcopy(cfg)
    replacements = []
    source_hashes = {str(Path(__file__).resolve()): sha(__file__)}
    for declared, url in SOURCES:
        response = requests.get(url, timeout=25)
        response.raise_for_status()
        assert response.url.startswith(BASE)
        html = material / f"rollins_declaration_{declared}.html"
        html.write_bytes(response.content)
        source_hashes[str(html)] = sha(html)
        disclosure = " ".join(BeautifulSoup(response.content, "html.parser").get_text(" ", strip=True).split())
        declaration = pd.Timestamp(declared)
        assert f"{declaration:%B} {declaration.day}, {declaration.year}" in disclosure
        start = disclosure.index("declared a regular quarterly cash dividend")
        clause = disclosure[start:start + 350]
        amounts = [float(value) for value in re.findall(r"\$(\d+\.\d+) per share", clause)]
        assert amounts == ([.10, .08] if declared == "2021-10-26" else [.08]), clause
        pay = pd.Timestamp(re.search(r"payable (?:on )?" + DATE, clause)[1])
        record = pd.Timestamp(re.search(r"close of business on " + DATE, clause)[1])
        ex = calendar.previous_session(record)
        known = (pd.Timestamp(declared + " 23:59:59", tz="America/New_York")
                 + pd.Timedelta(hours=1)).tz_convert("UTC")
        assert known < calendar.session_open(ex) and record < pay
        event = dict(
            symbol="ROL.US", date=str(ex.date()), kind="dividend",
            amount=round(sum(amounts), 2), pay_date=str(pay.date()), record_date=str(record.date()),
            source=url, source_file=str(html), source_sha256=source_hashes[str(html)],
            declaration_date=declared, cash_components_per_common_share=amounts,
            known_at_model=known.isoformat(),
            availability_model="Issuer dated disclosure, NY day end+1h. Ex date derived using T+2 and matched to the previously frozen event date.",
            broker_payment_certified=False,
        )
        indexes = [i for i, old_event in enumerate(cfg["us_corporate_actions"])
                   if (old_event["symbol"], old_event["date"]) == (event["symbol"], event["date"])]
        assert len(indexes) == 1
        (index,) = indexes
        before = cfg["us_corporate_actions"][index]
        assert before["kind"] == "unsupported"
        cfg["us_corporate_actions"][index] = event
        replacements.append(dict(index=index, before=before, after=event))
    for replacement in replacements:
        original["us_corporate_actions"][replacement["index"]] = replacement["after"]
    assert original == cfg and len(replacements) == 4
    GlobalEquityEngine(cfg, market="us")
    amendment = new / "input_amendment.json"
    save(amendment, dict(changes=replacements, source_prepared_sha256=sha(old / "prepared.json"),
                         frozen_factor_scores_and_label_masks_preserved=True))
    config = new / "base_config.json"
    save(config, cfg)
    source_hashes[str(amendment)] = sha(amendment)
    metadata["source_and_input_hashes"].update(source_hashes)
    metadata["markets"]["US"].update(base_config=str(config), base_config_sha256=sha(config))
    save(new / "prepared.json", metadata)
    for filename in ("protocol.json", "factor_receipts.json"):
        (new / filename).write_bytes((old / filename).read_bytes())
    print("ROLLINS_NATIVE_INPUT", [(r["after"]["date"], r["after"]["amount"]) for r in replacements])


if __name__ == "__main__":
    main()
