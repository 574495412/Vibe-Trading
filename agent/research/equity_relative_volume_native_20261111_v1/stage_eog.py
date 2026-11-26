"""Bind EOG's original 2021–22 dividend disclosures to frozen account events."""
from pathlib import Path

from bs4 import BeautifulSoup
import exchange_calendars as xcals
import pandas as pd
import requests

from common import HERE, read, save, sha

BASE = "https://investors.eogresources.com/"
REGULAR = "-EOG-Resources-Declares-Quarterly-Dividend-on-Common-Stock"
SOURCES = (
    ("2020-12-17", REGULAR, (("2021-01-15", "2021-01-29", (0.375,)),)),
    ("2021-02-25", "-EOG-Resources-Reports-Fourth-Quarter-and-Full-Year-2020-Results-Raises-Dividend-by-10-and-Announces-2021-Capital-Program-Focused-on-Improving-Total-Returns-Sets-Goal-to-Achieve-Zero-Routine-Flaring-by-2025-and-Ambition-to-Reach-Net-Zero-Scope-1",
     (("2021-04-16", "2021-04-30", (0.4125,)),)),
    ("2021-05-06", "-EOG-Resources-Reports-Excellent-First-Quarter-2021-Results-Declares-1-00-per-Share-Special-Dividend",
     (("2021-07-16", "2021-07-30", (0.4125, 1.00)),)),
    ("2021-09-22", REGULAR, (("2021-10-15", "2021-10-29", (0.4125,)),)),
    ("2021-11-04", "-EOG-Resources-Reports-Excellent-Third-Quarter-2021-Results-Raises-Regular-Dividend-82-and-Declares-2-00-per-Share-Special-Dividend",
     (("2021-12-15", "2021-12-30", (2.00,)), ("2022-01-14", "2022-01-28", (0.75,)))),
)


def date_text(value):
    date = pd.Timestamp(value)
    return f"{date:%B} {date.day}, {date.year}"


def main():
    from backtest.engines.global_equity import GlobalEquityEngine

    runtime = HERE / "runtime"
    old = runtime / "inputs_US_early_tgt_v1"
    new = runtime / "inputs_US_early_eog_v1"
    assert not new.exists()
    calendar = xcals.get_calendar("XNYS", start="2020-12-01", end="2022-02-01")
    metadata = read(old / "prepared.json")
    cfg = read(metadata["markets"]["US"]["base_config"])
    replacements = []
    hashes = {str(Path(__file__).resolve()): sha(__file__)}
    for declared, suffix, terms in SOURCES:
        response = requests.get(BASE + declared + suffix, timeout=25)
        response.raise_for_status()
        assert response.url.startswith(BASE)
        html = runtime / "source_material" / f"eog_declaration_{declared}.html"
        html.write_bytes(response.content)
        hashes[str(html)] = sha(html)
        text = " ".join(BeautifulSoup(response.content, "html.parser").get_text(" ", strip=True).split())
        known = (pd.Timestamp(declared + " 23:59:59", tz="America/New_York")
                 + pd.Timedelta(hours=1)).tz_convert("UTC")
        for record, pay, components in terms:
            matches = [index for index in range(len(text)) if text.startswith(date_text(record), index)]
            cash_tokens = tuple(f"${amount:.4f}".rstrip("0") for amount in components)
            assert any(all(token in text[max(0, index - 1400):index + 260]
                           for token in (*cash_tokens, date_text(pay))) for index in matches), (declared, record)
            ex = calendar.previous_session(pd.Timestamp(record))
            assert known < calendar.session_open(ex) and record < pay
            event = dict(
                symbol="EOG.US", date=str(ex.date()), kind="dividend",
                amount=round(sum(components), 4), record_date=record, pay_date=pay,
                cash_components_per_common_share=list(components), declaration_date=declared,
                source=response.url, source_file=str(html), source_sha256=hashes[str(html)],
                known_at_model=known.isoformat(),
                availability_model="Issuer dated disclosure, NY day end+1h. T+2 ex date matched to the frozen event.",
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
    assert len(replacements) == 6
    GlobalEquityEngine(cfg, market="us")
    amendment = new / "input_amendment.json"
    save(amendment, dict(changes=replacements, source_prepared_sha256=sha(old / "prepared.json"),
                         frozen_factor_scores_and_label_masks_preserved=True))
    config = new / "base_config.json"
    save(config, cfg)
    hashes[str(amendment)] = sha(amendment)
    metadata["source_and_input_hashes"].update(hashes)
    metadata["markets"]["US"].update(base_config=str(config), base_config_sha256=sha(config))
    save(new / "prepared.json", metadata)
    for filename in ("protocol.json", "factor_receipts.json"):
        (new / filename).write_bytes((old / filename).read_bytes())
    print("EOG_NATIVE_INPUT", [(r["after"]["date"], r["after"]["amount"]) for r in replacements])


if __name__ == "__main__":
    main()
