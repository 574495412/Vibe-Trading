"""Bind issuer-confirmed share splits and verify as-traded quote units."""
from pathlib import Path

from bs4 import BeautifulSoup
import pandas as pd
import requests
import yaml

from common import HERE, read, save, sha

SEC = "https://www.sec.gov/Archives/edgar/data/"
SOURCES = {
    "APH.US": dict(declared="2021-01-27", date="2021-03-05", previous="2021-03-04", ratio=2,
                   announcement=SEC + "820313/000155837021000424/aph-20210127xex99d1.htm",
                   confirmation=SEC + "820313/000155837021004999/aph-20210428xex99d1.htm",
                   terms=("2-for-1 stock split", "February 16, 2021", "March 4, 2021", "March 5, 2021")),
    "ANET.US": dict(declared="2021-11-01", date="2021-11-18", previous="2021-11-17", ratio=4,
                    announcement=SEC + "1596532/000159653221000351/ex991q321-earningsrelease.htm",
                    confirmation="https://investors.arista.com/Communications/Press-Releases-and-Events/Press-Release-Detail/2021/Arista-Networks-Completes-Four-for-One-Stock-Split/default.aspx",
                    terms=("four-for-one stock split", "November 11, 2021", "November 18, 2021")),
}


def main():
    from backtest.engines.global_equity import GlobalEquityEngine

    runtime = HERE / "runtime"
    old, new = (runtime / name for name in ("inputs_US_early_cash_v1", "inputs_US_early_splits_v1"))
    assert not new.exists()
    meta = read(old / "prepared.json")
    item = meta["markets"]["US"]
    cfg = read(item["base_config"])
    hashes = {str(Path(__file__).resolve()): sha(__file__)}
    bridge = yaml.safe_load(Path(item["bridge"]).read_text())
    quotes = {source["symbol"]: source["path"] for source in bridge["sources"]}
    changes = []
    for symbol, row in SOURCES.items():
        texts, receipts = {}, {}
        for role in ("announcement", "confirmation"):
            url = row[role]
            response = requests.get(url, timeout=20, headers={"User-Agent": "Vibe-Trading Research research@vibetrading.example"})
            response.raise_for_status()
            file = runtime / "source_material" / f"{symbol}_{role}_split.html"
            file.write_bytes(response.content)
            texts[role] = " ".join(BeautifulSoup(response.content, "html.parser").get_text(" ", strip=True).split())
            hashes[str(file)] = sha(file)
            receipts[role] = dict(source=response.url, source_file=str(file), source_sha256=hashes[str(file)])
        assert all(term.casefold() in texts["confirmation"].casefold() for term in row["terms"]), symbol
        assert row["terms"][0].casefold() in texts["announcement"].casefold(), symbol
        quote_file = quotes[symbol]
        assert sha(quote_file) == item["input_hashes"][quote_file]
        table = pd.read_csv(quote_file, index_col=0, float_precision="round_trip")
        assert table.index[table.index.get_loc(row["date"])-1] == row["previous"]
        previous = table.loc[row["previous"], "close"]
        opened = table.loc[row["date"], "open"]
        restored = opened * row["ratio"] / previous - 1
        assert abs(restored) < .08 and abs(opened / previous - 1) > .4
        known = (pd.Timestamp(row["declared"] + " 23:59:59", tz="America/New_York")
                 + pd.Timedelta(hours=1)).tz_convert("UTC")
        assert known < pd.Timestamp(row["date"], tz="UTC")
        match = [i for i,e in enumerate(cfg["us_corporate_actions"]) if (e["symbol"],e["date"]) == (symbol,row["date"])]
        (index,) = match
        before = cfg["us_corporate_actions"][index]
        assert before["kind"] == "unsupported" and before["vendor_price_factor"] == row["ratio"]
        after = dict(symbol=symbol,date=row["date"],kind="split",ratio=row["ratio"], **receipts["confirmation"],
                     announcement=receipts["announcement"], known_at_model=known.isoformat(),
                     quote_unit_check=dict(path=quote_file, sha256=sha(quote_file),
                                           previous_close=previous,effective_open=opened,economic_open_gap=restored),
                     broker_delivery_certified=False)
        cfg["us_corporate_actions"][index] = after
        changes.append(dict(index=index,before=before,after=after))
    GlobalEquityEngine(cfg, market="us")
    amendment = new / "input_amendment.json"
    save(amendment, dict(changes=changes, source_prepared_sha256=sha(old/"prepared.json"),
                         frozen_factor_scores_and_label_masks_preserved=True))
    hashes[str(amendment)] = sha(amendment)
    config = new / "base_config.json"
    save(config,cfg)
    item.update(base_config=str(config),base_config_sha256=sha(config))
    meta["source_and_input_hashes"].update(hashes)
    save(new/"prepared.json",meta)
    for name in ("protocol.json","factor_receipts.json"):
        (new/name).write_bytes((old/name).read_bytes())
    print("SPLITS",[(r["after"]["symbol"],r["after"]["ratio"]) for r in changes],flush=True)


if __name__ == "__main__":
    main()
