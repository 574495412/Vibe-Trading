"""Native replay preserves settlement intents, dated features and committed history."""

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path

import pandas as pd
import pytest
import yaml

from src.tools.paper_trade.accounts import AccountConflict, PaperAccounts
from src.tools.paper_trade.native_next_open import NativeNextOpenStep
from backtest.engines.global_equity import GlobalEquityEngine


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def seal(bundle):
    bridge = yaml.safe_load((bundle / "data_bridge.yaml").read_text())
    (bundle / "research_provenance.json").write_text(json.dumps({
        "config_sha256": sha(bundle / "config.json"), "bridge_sha256": sha(bundle / "data_bridge.yaml"),
        "signal_sha256": sha(bundle / "code/signal_engine.py"),
        "input_hashes": {s["path"]: sha(s["path"]) for s in bridge["sources"]}}))


def case(tmp_path, start="2021-03-01"):
    bundle = tmp_path / "bundle"
    (bundle / "code").mkdir(parents=True)
    dates = pd.bdate_range(pd.Timestamp(start) - pd.offsets.BDay(), periods=10)
    cfg = {"initial_cash": 1000, "codes": ["A.US", "B.US"], "source": "local",
        "us_cash_account": True, "us_whole_shares": True, "interval": "1D", "position_adjustment": "rebalance",
        "start_date": str(dates[0].date()), "end_date": str(dates[-1].date()), "slippage_us": 0,
        "rebalance_mask": [str(d.date()) for d in dates[1:3]], "cash_rebalance_retry_sessions": 5,
        "us_settlement_dates": [str(d.date()) for d in pd.bdate_range(dates[0] - pd.Timedelta(days=30), dates[-1] + pd.Timedelta(days=30))]}
    (bundle / "config.json").write_text(json.dumps(cfg))
    sources = []
    for symbol in cfg["codes"]:
        frame = pd.DataFrame({"open": 100., "high": 101., "low": 99., "close": 100.,
            "volume": 100000., "quality": 30., "score": 0.}, index=dates)
        if symbol == "A.US":
            frame.iloc[0, frame.columns.get_loc("score")] = 1.
        else:
            frame.loc[dates[1]:, "score"] = 1.
        path = bundle / (symbol + ".csv")
        frame.to_csv(path, index_label="date")
        sources.append({"symbol": symbol, "path": str(path), "type": "csv",
            "columns": {"score": "score", "quality": "quality"}})
    (bundle / "data_bridge.yaml").write_text(yaml.safe_dump({"sources": sources}))
    (bundle / "code/signal_engine.py").write_text('''import pandas as pd
class SignalEngine:
    def generate(self, data):
        quality = pd.DataFrame({s:f.quality for s,f in data.items()}).shift(1)
        self.quality = quality
        return {s:f.score for s,f in data.items()}
    def select_rebalance_targets_at(self, scores, held, timestamp):
        return {s:v for s,v in scores.items() if v>0 and (s in held or self.quality.loc[timestamp,s]>=25)}
''')
    seal(bundle)
    clock = [pd.Timestamp(dates[0]).tz_localize("UTC").to_pydatetime().replace(hour=22)]
    def make_step():
        return NativeNextOpenStep(bundle, start, profile="native-test")
    store = PaperAccounts(path=tmp_path / "historical-rehearsal.db", clock=lambda: clock[0], step=make_step())
    account = store.create(label="historical engineering rehearsal", market="us", account_state={"cash": 1000}, start="next_session")
    return dates, bundle, clock, store, account, make_step


@pytest.mark.parametrize("start,buy_index", [("2021-03-01", 5), ("2024-06-03", 4)])
def test_prefix_endpoint_does_not_cancel_cash_intent_and_restart_waits_for_native_settlement(tmp_path, start, buy_index):
    dates, _, clock, store, account, make_step = case(tmp_path, start)
    clock[0] = pd.Timestamp(dates[2]).tz_localize("UTC").to_pydatetime().replace(hour=22)
    first = store.advance(account["id"], expected_revision=0, to_date=str(dates[2].date()), strategy_path="native-test")
    state = first["account"]["account_state"]
    assert first["committed"] and state["positions"] == [] and state["cash"] == 0
    assert state["cash_including_claims"] == 1000 and state["cash_retry_pending"]["B.US"]["remaining"] == 10
    assert not any(f["reason"] == "end_of_backtest" for f in first["result"]["fills"])
    clock[0] = pd.Timestamp(dates[buy_index]).tz_localize("UTC").to_pydatetime().replace(hour=22)
    restarted = PaperAccounts(path=store.path, clock=lambda: clock[0], step=make_step())
    second = restarted.advance(account["id"], expected_revision=1, to_date=str(dates[buy_index].date()), strategy_path="native-test")
    assert second["committed"]
    buys = [f for f in second["result"]["fills"] if f["symbol"] == "B.US"]
    assert len(buys) == 1 and buys[0]["timestamp"][:10] == str(dates[buy_index].date()) and buys[0]["signed_quantity"] == 10
    assert second["account"]["account_state"]["positions"] == [{"symbol": "B.US", "qty": 10., "avg_cost": 100.}]
    assert not second["account"]["account_state"]["cash_retry_pending"]
    assert second["result"]["evidence_scope"] == "native_execution_replay" and not second["result"]["independent_forward_validation"]
    with pytest.raises(AccountConflict):
        restarted.advance(account["id"], expected_revision=1, to_date=str(dates[buy_index].date()), strategy_path="native-test")
    assert len(restarted.history(account["id"])) == 2


@pytest.mark.parametrize("field", ["cash", "cash_retry_pending"])
def test_corrupted_saved_cash_or_unfilled_intent_cannot_commit(tmp_path, field):
    dates, _, clock, store, account, make_step = case(tmp_path)
    clock[0] = datetime(2021, 3, 2, 22, tzinfo=timezone.utc)
    store.advance(account["id"], expected_revision=0, to_date="2021-03-02", strategy_path="native-test")
    doc = store.get(account["id"])
    if field == "cash":
        doc["account_state"]["cash"] += 1
    else:
        doc["account_state"][field]["B.US"]["remaining"] = 1
    with store._connect() as db:
        db.execute("UPDATE accounts SET document=? WHERE id=?", (json.dumps(doc), account["id"]))
    clock[0] = pd.Timestamp(dates[5]).tz_localize("UTC").to_pydatetime().replace(hour=22)
    restarted = PaperAccounts(path=store.path, clock=lambda: clock[0], step=make_step())
    with pytest.raises(ValueError, match="Saved cash/positions"):
        restarted.advance(account["id"], expected_revision=1, to_date=str(dates[5].date()), strategy_path="native-test")
    assert restarted.get(account["id"])["revision"] == 1 and len(restarted.history(account["id"])) == 1


def test_even_unused_committed_feature_revision_is_rejected_but_future_extension_is_not(tmp_path):
    dates, bundle, clock, store, account, make_step = case(tmp_path)
    clock[0] = datetime(2021, 3, 2, 22, tzinfo=timezone.utc)
    store.advance(account["id"], expected_revision=0, to_date="2021-03-02", strategy_path="native-test")
    path = bundle / "B.US.csv"
    f = pd.read_csv(path, index_col=0, parse_dates=True)
    f.loc[dates[1], "quality"] = 31  # same admission decision, different committed feature
    f.to_csv(path, index_label="date")
    seal(bundle)
    clock[0] = datetime(2021, 3, 5, 22, tzinfo=timezone.utc)
    restarted = PaperAccounts(path=store.path, clock=lambda: clock[0], step=make_step())
    with pytest.raises(ValueError, match="committed input/execution prefix"):
        restarted.advance(account["id"], expected_revision=1, to_date="2021-03-05", strategy_path="native-test")
    f.loc[dates[1], "quality"] = 30
    f.loc[dates[3]:, "quality"] = 1  # later-known features do not rewrite the old intent
    f.to_csv(path, index_label="date")
    seal(bundle)
    restarted = PaperAccounts(path=store.path, clock=lambda: clock[0], step=make_step())
    result = restarted.advance(account["id"], expected_revision=1, to_date="2021-03-05", strategy_path="native-test")
    assert result["committed"] and result["account"]["account_state"]["positions"][0]["symbol"] == "B.US"


def test_unsealed_mutation_or_financial_model_change_fails_closed(tmp_path):
    _, bundle, _, _, _, make_step = case(tmp_path)
    step = make_step()
    cfg = json.loads((bundle / "config.json").read_text())
    cfg["us_commission"] = .01
    (bundle / "config.json").write_text(json.dumps(cfg))
    with pytest.raises(ValueError, match="source changed"):
        step.replay("2021-03-02")
    with pytest.raises(ValueError, match="hash mismatch"):
        make_step()


def test_resealed_fee_or_code_revision_cannot_change_committed_model(tmp_path):
    _, bundle, clock, store, account, make_step = case(tmp_path)
    clock[0] = datetime(2021, 3, 2, 22, tzinfo=timezone.utc)
    store.advance(account["id"], expected_revision=0, to_date="2021-03-02", strategy_path="native-test")
    cfg = json.loads((bundle / "config.json").read_text())
    cfg["us_commission"] = .001
    (bundle / "config.json").write_text(json.dumps(cfg))
    seal(bundle)
    clock[0] = datetime(2021, 3, 5, 22, tzinfo=timezone.utc)
    new = PaperAccounts(path=store.path, clock=lambda: clock[0], step=make_step())
    with pytest.raises(ValueError, match="committed input/execution prefix"):
        new.advance(account["id"], expected_revision=1, to_date="2021-03-05", strategy_path="native-test")
    assert new.get(account["id"])["revision"] == 1


@pytest.mark.parametrize("value", [1, None, "true"])
def test_continuing_flag_is_explicit_boolean(value):
    engine = GlobalEquityEngine({})
    dates = pd.bdate_range("2021-03-01", periods=2)
    close = pd.DataFrame({"A.US": [100., 101.]}, index=dates)
    with pytest.raises(ValueError, match="continuing must be boolean"):
        engine._execute_bars(dates, {}, close, close * 0, ["A.US"], continuing=value)


def test_explicit_bundle_does_not_replace_process_data_bridge(tmp_path, monkeypatch):
    _, _, _, _, _, make_step = case(tmp_path)
    unrelated = str(tmp_path / "another-account.yaml")
    monkeypatch.setenv("VIBE_TRADING_LOCAL_DATA_CONFIG", unrelated)
    result = make_step().replay("2021-03-02")
    assert len(result["fills"]) == 2
    assert os.environ["VIBE_TRADING_LOCAL_DATA_CONFIG"] == unrelated
