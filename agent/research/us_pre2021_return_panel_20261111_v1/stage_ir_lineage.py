"""Repair the canonical IR quote input via the existing native lineage adapter."""
from pathlib import Path
from pypdf import PdfReader
import pandas as pd
import numpy as np
import exchange_calendars as xcals
import yaml
from backtest.loaders.ticker_lineage_inputs import compose_ticker_lineage
from backtest.loaders.local_loader import DataLoader
from prepare import HERE, STUDIES, freeze, read, sha


def main():
    folder = HERE / "runtime/ir_lineage"
    quote = read(folder / "quote_receipt.json")
    assert quote["status"] == "captured" and sha(quote["path"]) == quote["sha256"]
    original = yaml.safe_load(Path(read(HERE / "inventory_plan.json")["price_bridge"]).read_text())["sources"]
    old = next(r for r in original if r["symbol"] == "IR.US")
    completion = read(folder / "GDI_IR_completed.receipt.json")
    notice = read(folder / "GDI_IR_prior_OCC.receipt.json")
    assert completion["status"] == notice["status"] == 200
    assert sha(completion["path"]) == completion["sha256"]
    assert sha(notice["path"]) == notice["sha256"]
    text = " ".join(" ".join(page.extract_text().split()) for page in PdfReader(notice["path"]).pages)
    assert all(t in text for t in ["FEBRUARY 28, 2020", "Gardner Denver", "GDI changes to IR", "100 Ingersoll Rand Inc. (IR) Common Shares"])
    completed_text = Path(completion["text_path"]).read_text().replace("“", '"').replace("”", '"')
    assert '"GDI"' in completed_text and '"IR"' in completed_text and "March 2, 2020" in completed_text
    plan = dict(scope="Same-issuer GDI-to-IR input repair, not a same-ticker successor account action",
        issuer_cik="0001699150", share_class="Common Stock, $0.01 par value per share", ratio=1,
        old_quote_path=old["path"], old_quote_sha256=sha(old["path"]),
        prefix=quote["path"], prefix_sha256=quote["sha256"], boundary="2020-03-02",
        legal_completion_source=completion["path"], legal_completion_sha256=completion["sha256"],
        prior_notice_source=notice["path"], prior_notice_sha256=notice["sha256"],
        notice_known_at_model="2020-02-29T00:59:59-05:00", effective_open="2020-03-02T09:30:00-05:00",
        source_clock_model="OCC dated notice at NY day-end plus one hour; not historical dissemination certification",
        observed_difference_seen=True, financial_results_seen_in_this_phase=False,
        policy="Date-bound unchanged GDI observations before2020Mar2; unchanged original IR observations thereafter; no rescaling or interpolation",
        all_original_members_retained=505, full_strategy_admission=False)
    freeze(HERE / "ir_repair_plan.json", plan)
    cal = xcals.get_calendar("XNYS")
    sessions = cal.sessions_in_range("2019-01-02", "2022-12-30")
    base = dict(issuer_cik=plan["issuer_cik"], share_class=plan["share_class"], quote_currency="USD", quantity_ratio=1)
    segments = [dict(**base, provider_symbol="GDI.US", source_path=quote["path"], source_sha256=quote["sha256"],
        valid_from="2019-01-02", valid_to="2020-03-02"),
        dict(**base, provider_symbol="IR.US", source_path=old["path"], source_sha256=sha(old["path"]),
        valid_from="2020-03-02", valid_to="2022-12-31", notice_known_at=plan["notice_known_at_model"],
        effective_open=plan["effective_open"], notice_source=notice["url"])]
    frame, receipt = compose_ticker_lineage("IR.US", segments, sessions)
    output = HERE / "runtime/cohort_candidates_v1"
    output.mkdir(exist_ok=False)
    path = output / "IR.csv"
    frame.to_csv(path, index_label="date")
    entries = [{**r, "path": str(path)} if r["symbol"] == "IR.US" else r for r in original]
    bridge = output / "bridge.yaml"
    bridge.write_text(yaml.safe_dump(dict(sources=entries), sort_keys=False))
    loaded = DataLoader(config_path=bridge).fetch(["IR.US"], "2019-01-01", "2022-12-31", interval="1D")["IR.US"]
    np.testing.assert_allclose(loaded[list(frame.columns)], frame, rtol=0, atol=1e-12)
    assert loaded.index.equals(frame.index)
    old_frame = pd.read_csv(old["path"], index_col=0, parse_dates=True, float_precision="round_trip")
    assert old_frame.loc["2020-02-28", "close"] == 129.04
    assert frame.loc["2020-02-28", "close"] == 32.79
    pd.testing.assert_frame_equal(frame.loc["2020-03-02":], old_frame.loc["2020-03-02":], check_freq=False)
    frozen = pd.read_parquet(HERE / "runtime/release_subset.parquet")
    ref = frozen.loc[frozen.ticker.eq("IR")].set_index("date").close.reindex(frame.index)
    prefix = frame.index < pd.Timestamp("2020-03-02")
    maxdiff = float((frame.loc[prefix, "close"] / ref.loc[prefix] - 1).abs().max())
    assert maxdiff < 1e-6
    freeze(HERE / "ir_native_input_review.json", dict(native_lineage=receipt, rows=len(frame),
        replaced_wrong_issuer_prefix_rows=int(prefix.sum()), output_path=str(path), output_sha256=sha(path),
        bridge_path=str(bridge), bridge_sha256=sha(bridge), original_bridge_sha256=read(HERE / "inventory_plan.json")["price_bridge_sha256"],
        original_members=505, other_sources_unchanged=504, later_IR_rows_unchanged=True,
        frozen_publisher_prefix_close_max_relative_difference=maxdiff,
        comparison_not_independent_vendor_certification=True, source_vintage_certified=False,
        source_daily_units_certified=False, full_strategy_universe_ready=False,
        factor_analysis_calls=0, native_strategy_accounts=0, production_eligible=False))
    print("NATIVE_IR_REPAIRED292 wrong-issuer warmup rows;1008 sessions;504 other members unchanged")


if __name__ == "__main__":
    main()
