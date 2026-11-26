"""Next-open paper step using native equity execution and the PaperAccounts store.

The account is isolated from the normal close-only paper entry point. Its
bounded session bundle is replayed from the initial cash on each advance.
A committed prefix fingerprint prevents later inputs from rewriting history.
"""

from dataclasses import asdict
from hashlib import sha256
import json
import os
from pathlib import Path

import pandas as pd

from run_native import read, sha
from signal_engine import SignalEngine

PROFILE = "filing-overlay-next-open-v1"


class ContinuingEquityEngine:
    @staticmethod
    def create(config):
        from backtest.engines.global_equity import GlobalEquityEngine

        class PaperEquityEngine(GlobalEquityEngine):
            def can_liquidate_at_end(self, symbol, timestamp):
                return False

            def _resolve_execution_dates(self, dates):
                scheduled = frozenset(pd.Timestamp(day) for day in self.rebalance_mask)
                return scheduled.intersection(dates)

        return PaperEquityEngine(config, market="us")


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


class NextOpenStep:
    def __init__(self, run_dir, account_start, *, profile=PROFILE, execution_check=None):
        self.run_dir = Path(run_dir)
        self.profile = profile
        self.execution_check = execution_check
        self.config = read(self.run_dir / "config.json")
        self.account_start = pd.Timestamp(account_start)
        provenance = read(self.run_dir / "research_provenance.json")
        for file, key in [("config.json", "config_sha256"), ("data_bridge.yaml", "bridge_sha256")]:
            assert sha(self.run_dir / file) == provenance[key]
        if not self.config["us_cash_account"] or self.config["source"] != "local":
            raise ValueError("next-open paper requires an admitted local US cash bundle")
        if not isinstance(self.config["rebalance_mask"], list):
            raise ValueError("next-open paper requires explicit exchange sessions")
        if sha(self.run_dir / "code/signal_engine.py") != sha(Path(__file__).with_name("signal_engine.py")):
            raise ValueError("paper signal engine differs from the admitted run")

    def __call__(self, request):
        if (
            request["market"] != "us"
            or request.get("strategy_path") != self.profile
            or request.get("orders") is not None
            or request.get("fee_model")
        ):
            raise ValueError("next-open paper account requires its registered strategy profile")
        saved = request["account_state"]
        start = pd.Timestamp(request["from_date"])
        end = pd.Timestamp(request["to_date"])
        if start < self.account_start or end > pd.Timestamp(self.config["end_date"]):
            return json.dumps({"code": "PAPER_DATA_NOT_READY", "message": "date outside admitted session bundle"})
        nav, fills, engine = self.replay(end)
        prefix = self.fingerprint(nav, fills, start)
        if saved.get("paper_profile") is None:
            if start != self.account_start or saved["positions"] or saved["cash"] != self.config["initial_cash"]:
                raise ValueError("paper account initial ledger does not match its profile")
        elif saved["paper_profile"] != self.profile or saved.get("prefix_sha256") != prefix:
            raise ValueError("paper replay differs from the committed prefix")
        new_nav = [row for row in nav if row["date"] >= str(start.date())]
        if not new_nav:
            return json.dumps({"code": "PAPER_DATA_NOT_READY", "message": "no completed market session"})
        end_state = {
            "cash": nav[-1]["cash"],
            "cash_including_claims": nav[-1]["cash_including_claims"],
            "positions": [
                {"symbol": p.symbol, "qty": p.size, "avg_cost": p.entry_price}
                for p in sorted(engine.positions.values(), key=lambda p: p.symbol)
            ],
            "cash_receivables": engine._cash_receivables,
            "paper_profile": self.profile,
            "prefix_sha256": self.fingerprint(nav, fills, end + pd.Timedelta(days=1)),
        }
        return json.dumps(
            {
                "account_id": request["account_id"],
                "end_state": end_state,
                "nav_series": new_nav,
                "fills": [row for row in fills if row["timestamp"][:10] >= str(start.date())],
                "corporate_actions": [
                    row for row in engine._action_journal if row["processed_session"] >= str(start.date())
                ],
                "rebalance_evidence": [
                    row for row in self.rebalance_evidence if row["date"] >= str(start.date())
                ],
                "market": "us",
                "execution_clock": "next_session_open",
                "data_as_of": str(end.date()),
                "data_bridge_sha256": sha(self.run_dir / "data_bridge.yaml"),
            },
            allow_nan=False,
        )

    @staticmethod
    def fingerprint(nav, fills, before):
        day = str(before.date())
        return digest(
            {
                "nav": [row for row in nav if row["date"] < day],
                "fills": [row for row in fills if row["timestamp"][:10] < day],
            }
        )

    def market_data(self, end):
        from backtest.loaders.local_loader import DataLoader

        config = self.config
        codes = config["codes"]
        setting = "VIBE_TRADING_LOCAL_DATA_CONFIG"
        previous = os.environ.get(setting)
        os.environ[setting] = str(self.run_dir / "data_bridge.yaml")
        try:
            frames = DataLoader().fetch(codes, config["start_date"], str(end.date()), interval=config["interval"])
        finally:
            if previous is None:
                os.environ.pop(setting, None)
            else:
                os.environ[setting] = previous
        delivery_symbols = {event.get("child") for event in config["us_corporate_actions"]}
        if set(codes) - frames.keys() - delivery_symbols:
            raise ValueError("paper source is missing members of the frozen cohort")
        # A distribution-only symbol may not have started trading in this
        # prefix. The native action hook requires its quote before any delivery.
        codes = [symbol for symbol in codes if symbol in frames]
        return frames, codes

    def replay(self, end):
        from backtest.engines.base import _align

        config = self.config
        self.rebalance_evidence = []
        frames, codes = self.market_data(end)
        engine = ContinuingEquityEngine.create(config)
        frames = engine.prepare_market_data(frames)
        signal = SignalEngine()
        dates, close, valuations, scores, _ = _align(frames, signal.generate(frames), codes)
        use = (dates >= self.account_start) & (dates <= end)
        dates = dates[use]
        if dates.empty or dates[-1] != end:
            raise ValueError("paper bundle has no complete requested execution session")

        def select(scores, held):
            selected = signal.select_rebalance_targets(scores, held)
            if self.execution_check is not None:
                evidence = self.execution_check(engine._bar_ts, scores, held, selected)
                if evidence is not None:
                    self.rebalance_evidence.append(evidence)
            return selected

        engine._execute_bars(
            dates,
            frames,
            close.loc[dates],
            scores.loc[dates],
            codes,
            close_val_df=valuations.loc[dates],
            rebalance_selector=select,
        )
        # Declining the research run's artificial terminal liquidation leaves the
        # positions open. Use the native unliquidated close valuation on that bar.
        closing_nav = engine._calc_equity(valuations, dates[-1])
        nav = [
            {
                "date": cash["date"],
                "cash": cash["available_cash"],
                "cash_including_claims": cash["capital_including_claims"],
                "equity": snap.equity,
            }
            for cash, snap in zip(engine._cash_journal, engine.equity_snapshots, strict=True)
        ]
        nav[-1]["equity"] = closing_nav
        fills = [{**asdict(fill), "timestamp": fill.timestamp.isoformat()} for fill in engine.fill_records]
        return nav, fills, engine
