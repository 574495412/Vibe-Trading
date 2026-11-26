"""Replay archived responses through the actual native loader; no fresh quote call."""
from copy import deepcopy
from pathlib import Path
import os
os.environ["VIBE_TRADING_DATA_CACHE"] = "false"
from unittest.mock import patch

import numpy as np
import pandas as pd
import yaml

from backtest.loaders import yahoo_client
from backtest.loaders.yahoo_loader import DataLoader
from common import HERE, STUDIES, read, save, sha
from compare_frozen import compare


def main():
    plan = read(HERE / "native_quote_plan.json")
    original = STUDIES / "us_pre2021_universe_inputs_20261111_v1/runtime/prices_v1/receipts.json"
    captured = {r["symbol"]:r for r in read(original) if r.get("status")=="candidate_history_captured"}
    cohort = read(STUDIES / "us_pre2021_terminal_events_20261111_v1/cohort_extension.json")
    primary = {r["symbol"].removesuffix(".US"):r for r in yaml.safe_load(Path(cohort["bridge_path"]).read_text())["sources"]}
    out = HERE / "runtime/native_yahoo_v1"
    out.mkdir(exist_ok=False)
    results = []
    for basis, names in (("dividend_adjusted",plan["default_frozen_controls"]),("provider_quote",plan["raw_replay_targets"])):
        for symbol in names:
            source = captured[symbol]
            assert sha(source["raw_path"]) == source["raw_sha256"]
            body = read(source["raw_path"])
            with patch.object(yahoo_client,"throttled_get_json",return_value=deepcopy(body)) as transport:
                frame, = DataLoader(price_basis=basis).fetch([symbol+".US"],"2019-01-01","2022-12-31").values()
                assert transport.call_count == 1
            row = dict(symbol=symbol,price_basis=basis,raw_path=source["raw_path"],raw_sha256=source["raw_sha256"],
                rows=len(frame),first=str(frame.index[0].date()),last=str(frame.index[-1].date()),fresh_network_requests=0)
            if basis == "dividend_adjusted":
                assert sha(source["path"]) == source["sha256"]
                frozen = pd.read_csv(source["path"],index_col=0,parse_dates=True,float_precision="round_trip")
                assert frame.index.equals(frozen.index)
                np.testing.assert_allclose(frame.to_numpy(),frozen.to_numpy(),rtol=0,atol=1e-12)
                row.update(default_values_match_frozen_source=True,frozen_path=source["path"],frozen_sha256=source["sha256"])
            else:
                assert frame.attrs["nominal_price_units_verified"] is False
                file = out / (symbol + ".csv")
                frame.to_csv(file,index_label="date")
                existing = pd.read_csv(primary[symbol]["path"],index_col=0,parse_dates=True,float_precision="round_trip")
                row.update(path=str(file),sha256=sha(file),comparison_to_primary=compare(frame,existing),
                    nominal_price_units_verified=False,provider_quote_not_as_traded_certification=True)
            results.append(row)
            print("NATIVE_YAHOO_REPLAY",symbol,basis,len(frame),flush=True)
    save(HERE / "native_yahoo_replay.json",dict(default_controls=5,default_values_preserved=True,
        provider_quote_candidates=2,rows=results,fresh_network_quote_requests=0,
        native_owner_sha256={str(p):sha(p) for p in (HERE.parents[2]/"agent/backtest/loaders/yahoo_client.py",
            HERE.parents[2]/"agent/backtest/loaders/yahoo_loader.py")},full_strategy_admission=False))


if __name__ == "__main__": main()
