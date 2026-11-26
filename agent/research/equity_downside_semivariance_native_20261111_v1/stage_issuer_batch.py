"""Stage exact issuer cash terms without changing frozen inputs or account rules."""
from argparse import ArgumentParser
from pathlib import Path
import re

from bs4 import BeautifulSoup
import exchange_calendars as xcals
import pandas as pd
import requests

from common import HERE, read, save, sha


def main():
    from backtest.engines.global_equity import GlobalEquityEngine

    parser = ArgumentParser()
    parser.add_argument("prior")
    parser.add_argument("stage")
    parser.add_argument("source_spec")
    args = parser.parse_args()
    runtime = HERE / "runtime"
    old, new = runtime / args.prior, runtime / args.stage
    assert not new.exists()
    spec = HERE / args.source_spec
    calendar = xcals.get_calendar("XNYS", start="2020-01-01", end="2023-01-31")
    metadata = read(old / "prepared.json")
    cfg = read(metadata["markets"]["US"]["base_config"])
    changes = []
    hashes = {str(Path(__file__).resolve()): sha(__file__), str(spec): sha(spec)}
    for row in read(spec):
        symbol, declared, url = (row[k] for k in ("symbol", "declaration_date", "url"))
        if row.get("issuer_table_extract"):
            source_file = HERE / row["issuer_table_extract"]
            receipt = read(source_file)[symbol]
            assert receipt["source"] == url
            parts = [field.strip() for field in receipt["row"].split("|")]
            observed, published_ex, record, payment = map(pd.Timestamp, parts[:4])
            amount = float(parts[4])
            assert str(observed.date()) == declared and str(published_ex.date()) == row["frozen_ex_date"]
            retrieval_url = url
        else:
            response = requests.get(url, headers={"User-Agent": "Vibe-Trading Research research@vibetrading.example"},
                                    timeout=20)
            response.raise_for_status()
            assert response.url == url
            retrieval_url = response.url
            source_file = runtime / "source_material" / f"{symbol}_{declared}_issuer_cash.html"
            source_file.write_bytes(response.content)
            doc = BeautifulSoup(response.content, "html.parser")
            disclosure = " ".join(doc.get_text(" ", strip=True).split()).replace(" ,", ",")
            stamp = pd.Timestamp(declared)
            tokens = (declared, f"{stamp:%B} {stamp.day}, {stamp.year}",
                      f"{stamp:%b} {stamp.day}, {stamp.year}", f"{stamp:%b}. {stamp.day}, {stamp.year}", f"{stamp:%b %d, %Y}")
            assert any(token.casefold() in disclosure.casefold() or token.casefold() in str(doc).casefold()
                       for token in tokens), (symbol, "date")
            excerpt = re.search(row["terms_regex"], disclosure, re.IGNORECASE)
            assert excerpt, (symbol, "cash terms")
            fields = excerpt.groupdict()
            record = pd.Timestamp(fields["record"])
            payment = pd.Timestamp(fields["payment"])
            amount = float(fields["amount"])
        hashes[str(source_file)] = sha(source_file)
        assert amount == row["expected_amount"]
        ex = calendar.previous_session(record)
        known = (pd.Timestamp(declared + " 23:59:59", tz="America/New_York")
                 + pd.Timedelta(hours=1)).tz_convert("UTC")
        assert known < calendar.session_open(ex)
        event = dict(symbol=symbol, date=str(ex.date()), kind="dividend", amount=amount,
                     pay_date=str(payment.date()), record_date=str(record.date()), source=row.get("origin_url", url),
                     source_retrieval_url=retrieval_url, source_file=str(source_file),
                     source_sha256=hashes[str(source_file)], declaration_date=declared, known_at_model=known.isoformat(),
                     availability_model="Issuer release date, NY day end+1h; T+2 ex date matched to frozen input",
                     broker_payment_certified=False)
        assert record < payment and event["date"] == row["frozen_ex_date"]
        indexes = [i for i, e in enumerate(cfg["us_corporate_actions"])
                   if (e["symbol"], e["date"]) == (event["symbol"], event["date"])]
        assert len(indexes) == 1
        (index,) = indexes
        before = cfg["us_corporate_actions"][index]
        assert before["kind"] == "unsupported" and before["terminal"] is False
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
    print("DECLARED_CASH", [(r["after"]["symbol"], r["after"]["date"], r["after"]["amount"]) for r in changes])


if __name__ == "__main__":
    main()
