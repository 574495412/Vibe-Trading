"""Synthetic end-to-end native lifecycle, explicitly not strategy economics."""
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import sqlite3

import pandas as pd
import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def save(path, value):
    Path(path).write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


SIGNAL = '''import pandas as pd
class SignalEngine:
    def generate(self, data_map):
        return {s: pd.Series(0., index=f.index) for s,f in data_map.items()}
    def plan_cash_day_orders(self, bars, state, timestamp):
        day=str(timestamp.date()); orders=[]
        if state['bootstrap']:
            return [dict(id='A-entry',kind='buy_limit',symbol='A.US',quantity=10,price=100.,metadata={})]
        for symbol,p in sorted(state['positions'].items()):
            base=dict(symbol=symbol,quantity=int(p['size']),campaign_id=p['campaign']['id'])
            orders.append(dict(base,id=day+symbol+'stop',kind='sell_stop',price=90.))
            if symbol=='B.US' and p['held_bars']==3:
                orders.append(dict(base,id=day+symbol+'close',kind='sell_close'))
        if day in ['2021-03-01','2021-03-04']:
            orders.append(dict(id='B-entry-'+day,kind='buy_limit',symbol='B.US',quantity=1,price=100.,metadata={}))
        return orders
'''


def main():
    out = HERE / "runtime/tool_fixture"
    out.mkdir(parents=True, exist_ok=False)
    os.environ.update(VIBE_TRADING_HOME=str(out), VIBE_TRADING_HYPOTHESES_PATH=str(out / "hypotheses.json"),
        VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out / "strategy_store.db"), VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out),
        VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE), VIBE_TRADING_DATA_CACHE="false", MPLCONFIGDIR=str(out / "matplotlib"))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.hypothesis_tool import CreateHypothesisTool
    from src.tools.autopilot_tool import GenerateBacktestConfigTool, ScaffoldSignalEngineTool, LinkAutopilotBacktestTool
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.tools.backtest_tool import run_backtest
    from src.strategy_store._shared import get_store
    assert get_store().db_path == out / "strategy_store.db"
    dates = pd.bdate_range("2021-02-26", periods=9)
    sources = []
    for symbol in ["A.US", "B.US"]:
        frame = pd.DataFrame(dict(open=100., high=110., low=95., close=100., volume=100000.), index=dates)
        frame.index.name = "date"
        if symbol == "A.US": frame.loc["2021-03-02", ["open", "low", "close"]] = [80., 75., 80.]
        else: frame.loc["2021-03-10", "close"] = 102.
        path = out / (symbol + ".csv"); frame.to_csv(path)
        sources.append(dict(symbol=symbol, path=str(path), format="csv"))
    bridge = out / "bridge.yaml"; bridge.write_text(yaml.safe_dump(dict(sources=sources)))
    receipts, results = [], []
    def call(tool, **kwargs):
        result = json.loads(tool.execute(**kwargs)); receipts.append(dict(tool=tool.name, arguments=kwargs, result=result))
        save(out / "tool_receipts.json", receipts)
        assert result["status"] == "ok", result
        return result
    for scale in (1, 2):
        h = call(CreateHypothesisTool(), title=f"ENGINEERING_ONLY_synthetic_day_orders_cost{scale}",
                 status="testing", universe="equity_us", thesis="Synthetic order/cash/timing fixture,not a profitable strategy",
                 signal_definition="Queued buy limits,gap stop,sale cash lock,day expiry,fourth-session close", data_sources=["local"],
                 skills=["strategy-dev-manager"], invalidation_notes="Synthetic data:never strategy/economic evidence")["hypothesis"]
        generated = call(GenerateBacktestConfigTool(), hypothesis_id=h["hypothesis_id"], start_date="2021-02-26", end_date="2021-03-10")
        run = Path(generated["run_dir"])
        call(ScaffoldSignalEngineTool(), hypothesis_id=h["hypothesis_id"], run_dir=str(run))
        signal = run / "code/signal_engine.py"; signal.write_text(SIGNAL)
        artifact = call(SdmRegisterTool(), artifact_type="strategy", name=f"ENGINEERING_ONLY_cost{scale}", universe="equity_us",
            hypothesis_id=h["hypothesis_id"], signal_engine_path=str(signal), signal_definition="Native synthetic day-order lifecycle",
            entry_rules="Synthetic fixture", exit_rules="Synthetic fixture", position_sizing="Fixed test quantities",
            intended_use="ENGINEERING_ONLY_NOT_STRATEGY_RETURNS", limitations="Synthetic data;never a50/25candidate")["artifact"]
        config = dict(codes=["A.US", "B.US"], start_date="2021-02-26", evaluation_start_date="2021-03-01", end_date="2021-03-10",
            source="local", interval="1D", initial_cash=1000., leverage=1., position_adjustment="hold", us_cash_account=True,
            us_whole_shares=True, us_complete_buy_allocation=True, us_cash_day_orders=True,
            us_commission=.003*scale, us_minimum_fee=1.*scale, slippage_us=.001*scale,
            us_corporate_actions=[], us_settlement_dates=list(pd.bdate_range("2021-02-01", "2021-05-01").strftime("%Y-%m-%d")),
            artifact_id=artifact["id"], bench_type="initial", research_fixture_only=True)
        save(run / "config.json", config); (run / "data_bridge.yaml").write_bytes(bridge.read_bytes())
        os.environ["VIBE_TRADING_LOCAL_DATA_CONFIG"] = str(run / "data_bridge.yaml")
        result = json.loads(run_backtest(str(run))); save(run / "backtest_tool_receipt.json", result)
        assert result["status"] == "ok" and result["bench_record"]["status"] == "recorded", result
        call(LinkAutopilotBacktestTool(), hypothesis_id=h["hypothesis_id"], run_dir=str(run), notes="Engineering synthetic fixture only")
        benches = [asdict(b) for b in get_store().get_bench_history(artifact["id"])]
        assert len(benches) == 1 and benches[0]["bench_type"] == "initial"
        call(SdmStatusTool(), action="disable", artifact_id=artifact["id"], reason="Synthetic engineering fixture,not strategy evidence")
        art = run / "artifacts"
        fills = [json.loads(x) for x in (art / "fills.jsonl").read_text().splitlines()]
        assert [(f["symbol"], f["action"], f["timestamp"][:10]) for f in fills] == [
            ("A.US", "open", "2021-03-01"), ("A.US", "close", "2021-03-02"),
            ("B.US", "open", "2021-03-05"), ("B.US", "close", "2021-03-10")]
        assert fills[0]["signed_quantity"] == 9 and fills[2]["signed_quantity"] == 1
        expected = 1000. - sum(f["signed_quantity"] * f["execution_price"] + f["fee"] for f in fills)
        equity = pd.read_csv(art / "equity.csv")
        assert abs(equity.equity.iloc[-1]-expected) < 1e-10
        assert min(r["available_cash"] for r in json.loads((art / "cash_account_journal.json").read_text())) >= 0
        journal = json.loads((art / "cash_day_orders.json").read_text())
        blocked = [r for r in journal if r.get("order", {}).get("id") == "B-entry-2021-03-01" and r["event"] == "resolve"]
        assert len(blocked) == 1 and blocked[0]["status"] == "expire_insufficient_settled_cash"
        assert fills[-1]["reason"] == "cash_day_sell_close"
        for f in fills:
            if f["action"] == "open": assert f["execution_price"] <= 100.
        results.append(dict(cost_scale=scale, run_dir=str(run), artifact_id=artifact["id"], actual_initial_bench=True,
                            native_fills=4, terminal_native_cash=expected, independently_reconciled_cash=True))
    with sqlite3.connect(out / "strategy_store.db") as db:
        assert db.execute("SELECT COUNT(*) FROM bench_history").fetchone()[0] == 2
        assert db.execute("SELECT COUNT(*) FROM artifacts WHERE status='disabled'").fetchone()[0] == 2
    save(HERE / "native_fixture_results.json", dict(fixture_only=True, synthetic_data=True, strategy_return_evidence=False,
        actual_native_technical_accounts=2, actual_initial_technical_benches=2, fixtures=results,
        goal_complete=False, promotion_eligible=False, orders_submitted=0))
    print("NATIVE_DAY_ORDER_TECHNICAL_FIXTURES_PASSED", len(results), flush=True)


if __name__ == "__main__": main()
