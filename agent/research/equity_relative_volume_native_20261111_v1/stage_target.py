"""Restore Target's 2021 common-share dividends from dated issuer releases."""
from copy import deepcopy
from pathlib import Path
import re

from bs4 import BeautifulSoup
import exchange_calendars as xcals
import pandas as pd
import requests

from common import HERE, read, save, sha

BASE = "https://corporate.target.com/press/release/2021/"
REGULAR = "target-corporation-declares-regular-quarterly-divi"
SOURCES = (
    ("2021-01-14", "01/" + REGULAR, 68),
    ("2021-03-11", "03/" + REGULAR, 68),
    ("2021-06-09", "06/target-corporation-increases-quarterly-dividend-by", 90),
    ("2021-09-23", "09/" + REGULAR, 90),
)
DATE = r"([A-Za-z.]+ \d{1,2}, \d{4})"


def main():
    from backtest.engines.global_equity import GlobalEquityEngine

    runtime = HERE / "runtime"
    old = runtime / "inputs_US_early_rol_v1"
    new = runtime / "inputs_US_early_tgt_v1"
    assert not new.exists()
    calendar = xcals.get_calendar("XNYS", start="2020-12-01", end="2022-01-01")
    metadata = read(old / "prepared.json")
    cfg = read(metadata["markets"]["US"]["base_config"])
    original = deepcopy(cfg)
    replacements = []
    source_hashes = {str(Path(__file__).resolve()): sha(__file__)}
    for declared, suffix, expected_cents in SOURCES:
        url = BASE + suffix
        response = requests.get(url, timeout=25)
        response.raise_for_status()
        assert response.url.startswith(BASE)
        html = runtime / "source_material" / f"target_declaration_{declared}.html"
        html.write_bytes(response.content)
        source_hashes[str(html)] = sha(html)
        disclosure = " ".join(BeautifulSoup(response.content, "html.parser").get_text(" ", strip=True).split())
        match = re.search(r"declared a quarterly dividend of (\d+) cents per common share", disclosure)
        assert int(match[1]) == expected_cents
        declaration = pd.Timestamp(declared)
        assert re.search(rf"\b{declaration:%b}[a-z]*\.? {declaration.day}, {declaration.year}\b",
                         disclosure[max(0, match.start() - 600):match.start()])
        clause = disclosure[match.start():match.start() + 400].replace(" ,", ",")
        pay = pd.Timestamp(re.search(r"payable " + DATE, clause)[1].replace("Sept.", "Sep."))
        record = pd.Timestamp(re.search(r"close of business (?:on )?" + DATE, clause)[1])
        ex = calendar.previous_session(record)
        known = (pd.Timestamp(declared + " 23:59:59", tz="America/New_York")
                 + pd.Timedelta(hours=1)).tz_convert("UTC")
        assert known < calendar.session_open(ex) and record < pay
        event = dict(
            symbol="TGT.US", date=str(ex.date()), kind="dividend",
            amount=expected_cents / 100, pay_date=str(pay.date()), record_date=str(record.date()),
            source=url, source_file=str(html), source_sha256=source_hashes[str(html)],
            declaration_date=declared, known_at_model=known.isoformat(),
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
    print("TARGET_NATIVE_INPUT", [(r["after"]["date"], r["after"]["amount"]) for r in replacements])


if __name__ == "__main__":
    main()
