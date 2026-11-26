"""Dated parent quote restoration; separate distributed rights remain unresolved."""
import os
os.environ["VIBE_TRADING_DATA_CACHE"] = "false"

from pathlib import Path
import exchange_calendars as xcals
import numpy as np
import pandas as pd
import yaml

from backtest.loaders.local_loader import DataLoader
from backtest.loaders.ticker_lineage_inputs import compose_ticker_lineage
from common import HERE, QUOTE, read, save, sha


def main():
    out = HERE / "runtime/parent_aliases_v1"
    out.mkdir(exist_ok=False)
    book = {r["symbol"]:r for r in read(HERE / "event_book.json")["events"]}
    old = yaml.safe_load(Path(read(QUOTE / "cohort_candidate_review.json")["bridge_path"]).read_text())
    original = {r["symbol"].removesuffix(".US"):r for r in old["sources"]}
    new = {r["symbol"]:r for r in read(HERE / "runtime/successor_quotes_v2/receipts.json") if r["status"] == "captured"}
    notices = read(HERE / "runtime/prior_notices_v1/receipts.json")
    former = HERE.parent / "early_corporate_actions_followup_20261111_v1/runtime/sources_v3"
    lb = read(former / "BBWI_approved_spinoff.receipt.json")
    assert sha(lb["path"]) == lb["sha256"]
    lb_doc = read(former / "BBWI_readback_4-6.json")
    assert lb_doc["status"] == "ok" and not lb_doc["truncated"]
    assert all(s in lb_doc["text"] for s in ("BBWI", "August 3, 2021", "July 9, 2021"))
    fbhs = next(r for r in notices if r.get("symbol") == "FBHS" and r["role"] == "prior_news"
                and "FBIN" in Path(r["text_path"]).read_text())
    assert sha(fbhs["path"]) == fbhs["sha256"]
    rules = {
        "COG":dict(new="CTRA",effective="2021-10-04",known=(pd.Timestamp(book["COG"]["SEC_acceptance"])+pd.Timedelta(hours=1)).isoformat(),
            notice_source=book["COG"]["source"],notice_file=book["COG"]["source_file"],notice_sha256=book["COG"]["source_sha256"],
            notice_basis="SEC acceptance plus one hour"),
        "LB":dict(new="BBWI",effective="2021-08-03",known=(pd.Timestamp("2021-07-09 23:59:59",tz="America/New_York")+pd.Timedelta(hours=1)).tz_convert("UTC").isoformat(),
            notice_source=lb["url"],notice_file=lb["path"],notice_sha256=lb["sha256"],
            notice_basis="Original dated July9 approved distribution and parent code notice, NY day-end plus1h; retrospective current-vintage model"),
        "FBHS":dict(new="FBIN",effective="2022-12-15",known=(pd.Timestamp(fbhs["parent_filing"]["acceptanceDateTime"])+pd.Timedelta(hours=1)).isoformat(),
            notice_source=fbhs["url"],notice_file=fbhs["path"],notice_sha256=fbhs["sha256"],
            notice_basis="December1 SEC information statement supplied before the code change; completed identity corroborated by later 8-K"),
    }
    save(out / "plan.json",dict(rules=rules, source_roles="Parent quote identity only, not distribution accounting",
        source_book_sha256=sha(HERE / "event_book.json"), preserve_old_cohort_codes=True,
        no_quantity_or_cash_action_applied=True, no_child_rights_erased=True, full_strategy_admission=False))
    expected = xcals.get_calendar("XNYS").sessions_in_range("2019-01-01", "2022-12-31")
    rows, bridges = [], []
    for symbol, rule in rules.items():
        row = dict(symbol=symbol, parent_new_symbol=rule["new"],rule=rule)
        try:
            source = original[symbol]
            initial = {"path":source["path"],"sha256":sha(source["path"])}
            tail = new[rule["new"]]
            pieces = []
            for name,begin,end,file in ((symbol,"2019-01-01",rule["effective"],initial),
                    (rule["new"],rule["effective"],"2023-01-01",tail)):
                assert sha(file["path"]) == file["sha256"]
                pieces.append(dict(provider_symbol=name + ".US",valid_from=begin,valid_to=end,
                    issuer_cik=book[symbol]["issuer_cik"],share_class="Common stock",quote_currency="USD",quantity_ratio=1,
                    notice_source=rule["notice_source"],notice_known_at=rule["known"],
                    effective_open=xcals.get_calendar("XNYS").session_open(rule["effective"]).isoformat(),
                    source_path=file["path"],source_sha256=file["sha256"]))
            frame, proof = compose_ticker_lineage(symbol + ".US",pieces,expected)
            file = out / (symbol + ".csv")
            frame.to_csv(file,index_label="date")
            previous = pd.read_csv(initial["path"],index_col=0,parse_dates=True,float_precision="round_trip")
            proof.update(status="composed",path=str(file),sha256=sha(file),rows=len(frame),
                additional_observed_sessions=len(frame.index.difference(previous.index)),
                parent_quantity_unchanged=True,source_wrong_period_ignored=True,
                unresolved_distribution_child=book[symbol].get("child"),
                no_distributed_share_or_cash_entitlement_processed=True, full_strategy_admission=False)
            row.update(proof)
            bridges.append(dict(symbol=symbol + ".US",type="csv",path=str(file),columns={}))
        except Exception as error:
            row.update(status="native_composition_failed_retained",error_type=type(error).__name__,error=str(error))
        rows.append(row)
        save(out / "receipts.json",rows)
        print("PARENT_ALIAS",symbol,row["status"],row.get("additional_observed_sessions"),flush=True)
    config = out / "bridge.yaml"
    config.write_text(yaml.safe_dump(dict(sources=bridges),sort_keys=False))
    loaded = DataLoader(config_path=config).fetch([r["symbol"] for r in bridges],"2019-01-01","2022-12-31",interval="1D")
    assert len(loaded) == len(bridges)
    for row in rows:
        if row["status"] != "composed": continue
        actual = loaded[row["canonical_symbol"]]
        expected_frame = pd.read_csv(row["path"],index_col=0,parse_dates=True,float_precision="round_trip")
        assert actual.index.equals(expected_frame.index)
        np.testing.assert_allclose(actual,expected_frame,rtol=1e-14,atol=1e-12)
    save(HERE / "parent_alias_review.json",dict(attempted=len(rules),successful=len(bridges),
        native_local_loader_frames=len(loaded),additional_observed_sessions=sum(r.get("additional_observed_sessions",0) for r in rows),
        receipts=str(out / "receipts.json"), child_distributions_not_processed=True,
        full_strategy_admission=False,new_accounts_run=0))


if __name__ == "__main__": main()
