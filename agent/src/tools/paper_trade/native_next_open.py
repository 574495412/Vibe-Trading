"""Local US next-open replay adapter for the native PaperAccounts step seam.

Financial execution belongs exclusively to GlobalEquityEngine. This adapter
rebuilds a bounded prefix and verifies immutable inputs, state and execution
history before a caller-owned PaperAccounts ledger can commit another step.
It does not admit prospective data, seal decisions, schedule work or send orders.
"""

from __future__ import annotations

import csv
from dataclasses import asdict
import hashlib
import inspect
import json
from pathlib import Path

import numpy as np
import pandas as pd
import yaml


def _primitive(value):
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, set):
        return sorted(value)
    raise TypeError(f"Unsupported native replay value: {type(value).__name__}")


def _json(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, default=_primitive, separators=(",", ":"))


def _copy(value):
    return json.loads(_json(value))


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class NativeNextOpenStep:
    """Explicit callable injection for PaperAccounts; its default matcher is unchanged.

    ``bundle`` must contain admitted config.json, code/signal_engine.py,
    data_bridge.yaml and research_provenance.json with matching file hashes.
    Success says native execution replay, not independent forward validation.
    """

    def __init__(self, bundle, account_start, *, profile):
        self.bundle = Path(bundle).resolve()
        self.account_start = pd.Timestamp(account_start)
        self.profile = profile
        if not isinstance(profile, str) or not profile:
            raise ValueError("Native replay requires an explicit strategy profile")
        self.config = json.loads((self.bundle / "config.json").read_text())
        self.bridge = yaml.safe_load((self.bundle / "data_bridge.yaml").read_text())
        provenance = json.loads((self.bundle / "research_provenance.json").read_text())
        self.bundle_hashes = {}
        for file, key in [("config.json", "config_sha256"), ("data_bridge.yaml", "bridge_sha256"),
                          ("code/signal_engine.py", "signal_sha256")]:
            if _sha(self.bundle / file) != provenance[key]:
                raise ValueError(f"Native replay bundle hash mismatch: {file}")
            self.bundle_hashes[str(self.bundle / file)] = provenance[key]
        cfg = self.config
        if (not cfg.get("us_cash_account") or cfg.get("hk_cash_account") or cfg.get("source") != "local"
                or cfg.get("interval", "1D") != "1D" or cfg.get("position_adjustment") != "rebalance"
                or not isinstance(cfg.get("rebalance_mask"), list) or cfg.get("equity_profit_guard", False)):
            raise ValueError("Native next-open replay requires daily US cash/explicit rebalance;profitguard unsupported")
        if self.account_start < pd.Timestamp(cfg["start_date"]) or self.account_start > pd.Timestamp(cfg["end_date"]):
            raise ValueError("Replay account start is outside the admitted bundle")
        if not self.bridge.get("sources") or any(s.get("type") != "csv" for s in self.bridge["sources"]):
            raise ValueError("Native replay requires sealed local CSV sources")
        if len({s["symbol"] for s in self.bridge["sources"]}) != len(self.bridge["sources"]):
            raise ValueError("Native replay refuses duplicate source symbols")
        self.input_hashes = {}
        for source in self.bridge["sources"]:
            path = source["path"]
            if not Path(path).is_absolute() or path not in provenance.get("input_hashes", {}):
                raise ValueError("Native replay requires source input hashes and absolute CSV paths")
            if _sha(path) != provenance["input_hashes"][path]:
                raise ValueError("Native replay source input hash mismatch")
            self.input_hashes[path] = provenance["input_hashes"][path]
        from backtest.engines.base import BaseEngine, _load_optimizer
        from backtest.engines.global_equity import GlobalEquityEngine
        from backtest import models
        from backtest.loaders import local_loader
        if _load_optimizer(cfg) is not None:
            raise ValueError("Native next-open replay does not support a weight optimizer")
        dependencies = {Path(inspect.getfile(c)) for c in GlobalEquityEngine.__mro__
                        if c not in {object} and c.__module__.startswith("backtest.")}
        dependencies.update([Path(__file__), Path(models.__file__), Path(local_loader.__file__)])
        self.native_hashes = {str(f): _sha(f) for f in sorted(dependencies)}
        # Dates/events may append, but past portions are bound by input_prefix.
        temporal = {"end_date", "rebalance_mask", "us_corporate_actions", "us_settlement_dates",
                    "artifact_id", "bench_type"}
        model = {k: v for k, v in cfg.items() if k not in temporal}
        schema = [{k: s.get(k) for k in ["symbol", "type", "columns", "date_format"]}
                  for s in sorted(self.bridge["sources"], key=lambda s: s["symbol"])]
        self.model_sha256 = hashlib.sha256(_json({"config": model, "schema": schema,
            "signal": _sha(self.bundle / "code/signal_engine.py"), "native": self.native_hashes,
            "account_start": self.account_start.isoformat(), "profile": profile}).encode()).hexdigest()
        self._base_type = BaseEngine

    def input_prefix(self, through):
        """Bind all raw and feature columns, past actions and used settlement dates."""
        through = pd.Timestamp(through).date().isoformat()
        digest = hashlib.sha256()
        for source in sorted(self.bridge["sources"], key=lambda s: s["symbol"]):
            digest.update(_json(source["symbol"]).encode())
            with Path(source["path"]).open(newline="") as file:
                rows = csv.reader(file)
                header = next(rows)
                if header[0] != "date":
                    raise ValueError("Native replay CSV requires a leading ISO date column")
                digest.update(_json(header).encode())
                previous = None
                for row in rows:
                    if previous is not None and row[0] <= previous:
                        raise ValueError("Native replay source dates must be sorted and unique")
                    previous = row[0]
                    if row[0] <= through:
                        digest.update(_json(row).encode())
        events = [e for e in self.config.get("us_corporate_actions", [])
                  if min(e["date"], e.get("notice_date", e["date"])) <= through]
        settlement = self.config["us_settlement_dates"]
        # The next two known settlement sessions can date a sale already made.
        used = [d for d in settlement if d <= through] + [d for d in settlement if d > through][:2]
        mask = [d for d in self.config["rebalance_mask"] if d <= through]
        digest.update(_json({"events": events, "settlement": used, "rebalance_mask": mask}).encode())
        return digest.hexdigest()

    @staticmethod
    def _state(engine, timestamp):
        return _copy({"cash": engine.available_cash(timestamp), "cash_including_claims": engine.capital,
            "positions": [{"symbol": p.symbol, "qty": p.size, "avg_cost": p.entry_price}
                          for p in sorted(engine.positions.values(), key=lambda p: p.symbol)],
            "native_positions": [asdict(p) for p in sorted(engine.positions.values(), key=lambda p: p.symbol)],
            "cash_receivables": engine._cash_receivables, "cash_retry_pending": engine._cash_retry_pending,
            "cash_retry_sequence": engine._cash_retry_sequence, "native_bar_index": engine._bar_idx,
            "pending_child_sales": engine._pending_child_sales, "terminated_symbols": engine._terminated,
            "bonus_claims": engine._bonus_claims, "event_cursor": engine._event_cursor})

    def replay(self, end):
        from backtest.engines.base import _align
        from backtest.engines.global_equity import GlobalEquityEngine
        from backtest.loaders.local_loader import DataLoader
        from backtest.runner import _load_module_from_file, _validate_signal_engine_class

        end = pd.Timestamp(end)
        if end < self.account_start or end > pd.Timestamp(self.config["end_date"]):
            raise ValueError("Replay date outside admitted bundle")
        for f, digest in {**self.native_hashes, **self.bundle_hashes, **self.input_hashes}.items():
            if _sha(f) != digest:
                raise ValueError("Native execution source changed during replay")
        frames = DataLoader(config_path=self.bundle / "data_bridge.yaml").fetch(
            self.config["codes"], self.config["start_date"], str(end.date()), interval="1D")
        if not frames:
            raise ValueError("No native replay bars")
        owner = self

        class ContinuingEngine(GlobalEquityEngine):
            def _resolve_execution_dates(self, dates):
                return frozenset(pd.Timestamp(d) for d in self.rebalance_mask).intersection(dates)

            def after_rebalance_bar(self, timestamp, data_map, codes):
                stopped = super().after_rebalance_bar(timestamp, data_map, codes)
                self.paper_checkpoints[str(timestamp.date())] = owner._state(self, timestamp)
                return stopped

        engine = ContinuingEngine(self.config, market="us")
        engine.paper_checkpoints = {}
        frames = engine.prepare_market_data(frames)
        module = _load_module_from_file(self.bundle / "code/signal_engine.py", "native_paper_" + self.model_sha256)
        _validate_signal_engine_class(module.SignalEngine)
        signal = module.SignalEngine()
        if getattr(signal, "generate_target_panel", None) is not None:
            raise ValueError("Native next-open replay requires a holdings selector,not a target panel")
        generated = signal.generate(frames)
        if not isinstance(generated, dict) or not all(isinstance(v, pd.Series) for v in generated.values()):
            raise ValueError("Invalid native replay signal map")
        codes = sorted(set(generated).intersection(frames))
        dates, close, valuation, scores, _ = _align(frames, generated, codes)
        codes = [c for c in codes if c in scores]
        dates = dates[(dates >= self.account_start) & (dates <= end)]
        if dates.empty or dates[-1] != end:
            raise ValueError("No completed native replay session at requested end")
        timed = getattr(signal, "select_rebalance_targets_at", None)
        legacy = getattr(signal, "select_rebalance_targets", None)
        selector = timed if timed is not None else legacy
        if not callable(selector):
            raise ValueError("Native replay requires a callable holdings selector")
        decisions = []

        def select(scores, held, timestamp):
            targets = selector(scores, held, timestamp) if timed is not None else selector(scores, held)
            decisions.append({"date": str(timestamp.date()), "held": sorted(held), "targets": targets})
            return targets

        engine._execute_bars(dates, frames, close.loc[dates], scores.loc[dates], codes,
            close_val_df=valuation.loc[dates], rebalance_selector=select, selector_uses_timestamp=True, continuing=True)
        if (not engine.equity_snapshots or engine.equity_snapshots[-1].timestamp != end
                or str(end.date()) not in engine.paper_checkpoints):
            raise ValueError("Native replay stopped before requested end")
        nav = [{"date": cash["date"], "cash": cash["available_cash"],
            "cash_including_claims": cash["capital_including_claims"], "equity": snap.equity}
            for cash, snap in zip(engine._cash_journal, engine.equity_snapshots, strict=True)]
        fills = _copy([asdict(f) for f in engine.fill_records])
        return {"engine": engine, "nav": nav, "fills": fills, "decisions": _copy(decisions)}

    def _fingerprint(self, replay, through):
        day = str(pd.Timestamp(through).date())
        engine = replay["engine"]
        history = {"nav": [r for r in replay["nav"] if r["date"] <= day],
            "fills": [r for r in replay["fills"] if r["timestamp"][:10] <= day],
            "decisions": [r for r in replay["decisions"] if r["date"] <= day],
            "states": {d: s for d, s in engine.paper_checkpoints.items() if d <= day},
            "retry_journal": [r for r in engine._cash_retry_journal if r["date"] <= day],
            "input_prefix": self.input_prefix(through), "model": self.model_sha256}
        return hashlib.sha256(_json(history).encode()).hexdigest()

    def __call__(self, request):
        if (request["market"] != "us" or request.get("strategy_path") != self.profile
                or request.get("orders") is not None or request.get("fee_model")):
            raise ValueError("Native replay requires its strategy profile,no explicit order or fee override")
        start, end = pd.Timestamp(request["from_date"]), pd.Timestamp(request["to_date"])
        if start < self.account_start or start > end:
            raise ValueError("Invalid native replay request window")
        replay = self.replay(end)
        engine = replay["engine"]
        saved = request["account_state"]
        before = start - pd.Timedelta(days=1)
        if saved.get("paper_profile") is None:
            if start != self.account_start or saved.get("positions") or saved["cash"] != self.config["initial_cash"]:
                raise ValueError("Initial ledger does not match native replay profile")
        else:
            prior = [d for d in engine.paper_checkpoints if d < str(start.date())]
            if (saved.get("paper_profile") != self.profile or saved.get("model_sha256") != self.model_sha256
                    or saved.get("prefix_sha256") != self._fingerprint(replay, before) or not prior):
                raise ValueError("Native replay differs from committed input/execution prefix")
            expected = engine.paper_checkpoints[max(prior)]
            if any(saved.get(k) != value for k, value in expected.items()):
                raise ValueError("Saved cash/positions/native intent state differs from replay")
        new_nav = [r for r in replay["nav"] if r["date"] >= str(start.date())]
        state = {**engine.paper_checkpoints[str(end.date())], "paper_profile": self.profile,
                 "model_sha256": self.model_sha256, "prefix_sha256": self._fingerprint(replay, end)}
        return _json({"account_id": request["account_id"], "end_state": state, "nav_series": new_nav,
            "fills": [r for r in replay["fills"] if r["timestamp"][:10] >= str(start.date())],
            "corporate_actions": [r for r in engine._action_journal if r["processed_session"] >= str(start.date())],
            "rebalance_evidence": [r for r in replay["decisions"] if r["date"] >= str(start.date())],
            "cash_retry_evidence": [r for r in engine._cash_retry_journal if r["date"] >= str(start.date())],
            "market": "us", "execution_clock": "next_session_open", "data_as_of": str(end.date()),
            "evidence_scope": "native_execution_replay", "independent_forward_validation": False})
