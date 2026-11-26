"""Keep the original 505 members and distinguish lookup aliases from rights."""
import os
os.environ["VIBE_TRADING_DATA_CACHE"] = "false"

from pathlib import Path
import pandas as pd
import numpy as np
import yaml
import exchange_calendars as xcals

from backtest.loaders.local_loader import DataLoader
from common import HERE,QUOTE,read,save,sha


def main():
    out = HERE / "runtime/cohort_candidates_v1"
    out.mkdir(exist_ok=False)
    old_review = read(QUOTE / "cohort_candidate_review.json")
    original = yaml.safe_load(Path(old_review["bridge_path"]).read_text())["sources"]
    source_map = {r["symbol"]:r for r in original}
    assert len(source_map) == 505
    aliases = [r for r in read(HERE / "runtime/parent_aliases_v1/receipts.json") if r["status"] == "composed"]
    assert len(aliases) == 3
    for row in aliases:
        assert sha(row["path"]) == row["sha256"]
        source_map[row["canonical_symbol"]] = dict(symbol=row["canonical_symbol"],type="csv",path=row["path"],columns={})
    assert set(source_map) == {r["symbol"] for r in original}
    bridge = out / "bridge.yaml"
    bridge.write_text(yaml.safe_dump(dict(sources=list(source_map.values())),sort_keys=False))
    frames = DataLoader(config_path=bridge).fetch(list(source_map),"2019-01-01","2022-12-31",interval="1D")
    assert len(frames) == 505
    expected = xcals.get_calendar("XNYS").sessions_in_range("2019-01-01","2022-12-31")
    missing = []
    for symbol,frame in frames.items():
        target = pd.read_csv(source_map[symbol]["path"],index_col=0,parse_dates=True,float_precision="round_trip")
        assert target.index.equals(frame.index)
        np.testing.assert_allclose(target,frame,rtol=1e-14,atol=1e-12)
        gaps = expected.difference(frame.index)
        if len(gaps):
            missing.append(dict(symbol=symbol,first=str(frame.index[0].date()),last=str(frame.index[-1].date()),
                prefix=[str(d.date()) for d in gaps[gaps<frame.index[0]]],tail=[str(d.date()) for d in gaps[gaps>frame.index[-1]]],
                interior=[str(d.date()) for d in gaps[(gaps>=frame.index[0])&(gaps<=frame.index[-1])]],
                legal_or_source_reason_not_inferred=True))
    role_rows = []
    for quote in read(HERE / "runtime/successor_quotes_v2/receipts.json"):
        symbol = quote["symbol"]
        is_alias = symbol in {r["parent_new_symbol"] for r in aliases}
        role_rows.append(dict(provider_symbol=symbol,source_path=quote.get("path"),source_sha256=quote.get("sha256"),
            role="lookup_alias_only" if is_alias else "entitlement_successor",
            original_2020_selection_member=(symbol+".US") in source_map,
            creates_new_selection_member=False,does_not_clear_existing_core_member_scores=True,
            execution_only_if_not_original_member=not is_alias and (symbol+".US") not in source_map))
    assert not any(r["provider_symbol"] == "MBI" for r in role_rows)
    total = sum(len(f) for f in frames.values())
    assert total == old_review["candidate_rows"] + 682 == 496455
    save(HERE / "cohort_extension.json",dict(original_members=505,native_local_loader_frames=505,
        candidate_rows=total,complete_structural_windows=sum(f.index.equals(expected) for f in frames.values()),
        newly_restored_parent_date_observations=682,parent_aliases=3,remaining_quote_exception_symbols=len(missing),
        remaining_quote_exceptions=missing,bridge_path=str(bridge),source_roles=role_rows,
        existing_core_successor_names=[r["provider_symbol"] for r in role_rows if r["original_2020_selection_member"]],
        additional_execution_only_names=[r["provider_symbol"] for r in role_rows if r["execution_only_if_not_original_member"]],
        selection_universe_unchanged=True,parent_prices_not_total_return=True,
        unresolved_distributions_and_dividends_not_set_to_zero=True,full_strategy_universe_ready=False,
        this_cohort_native_return_accounts=0,production_eligible=False))
    print("EXTENDED_COHORT",len(frames),total,"rows",sum(f.index.equals(expected) for f in frames.values()),"complete structural windows",flush=True)


if __name__ == "__main__": main()
