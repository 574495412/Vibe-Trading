"""Locate issuer documents needed by candidate holdings in a non-evidentiary run."""
from argparse import ArgumentParser
from contextlib import redirect_stdout
import io
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from unittest.mock import patch

from common import HERE, read, save, sha


def inspect(run, prepared):
    from backtest import runner
    from backtest.engines.us_cash_account import USCashAccountMixin

    original = USCashAccountMixin.before_rebalance_bar
    missing = {}

    def collect(self, timestamp, data_map, codes):
        while True:
            try:
                return original(self, timestamp, data_map, codes)
            except ValueError as exc:
                event = self._cash_events[self._event_cursor - 1]
                prefix = f"UNRESOLVED_MATERIAL_ACTION:{event['symbol']}:{event['date']}:"
                if not (str(exc).startswith(prefix) and event["kind"] == "unsupported"
                        and event.get("terminal") is False
                        and event.get("reason") == "EARLY_CASH_DISTRIBUTION_AMOUNT_OR_PAYMENT_SOURCE_UNRESOLVED"):
                    raise
                missing[event["symbol"], event["date"]] = dict(
                    symbol=event["symbol"], date=event["date"], observed_before_rebalance=str(timestamp.date()),
                )

    with TemporaryDirectory(prefix="cash_source_discovery_", dir=HERE / "runtime") as temp:
        path = Path(temp)
        for name in ("config.json", "data_bridge.yaml"):
            shutil.copyfile(run / name, path / name)
        updated = read(prepared / "prepared.json")["markets"]["US"]
        assert sha(updated["base_config"]) == updated["base_config_sha256"]
        cfg = read(path / "config.json")
        cfg["us_corporate_actions"] = read(updated["base_config"])["us_corporate_actions"]
        save(path / "config.json", cfg)
        shutil.copytree(run / "code", path / "code")
        os.environ.update(VIBE_TRADING_ALLOWED_RUN_ROOTS=str(path),
                          VIBE_TRADING_LOCAL_DATA_CONFIG=str(path / "data_bridge.yaml"),
                          VIBE_TRADING_DATA_CACHE="false")
        from src.config.accessor import reset_env_config
        reset_env_config()
        try:
            with patch.object(USCashAccountMixin, "before_rebalance_bar", collect), redirect_stdout(io.StringIO()):
                runner.main(path)
            status = "provisional_document_search_complete"
        except (ValueError, SystemExit) as exc:
            status = str(exc)
    return status, list(missing.values())


def main():
    parser = ArgumentParser()
    parser.add_argument("prepared")
    parser.add_argument("receipt")
    args = parser.parse_args()
    prepared = HERE / "runtime" / args.prepared
    source = HERE / "runtime/US_early_cash_check_v1"
    cases = []
    for row in read(source / "accounts.json"):
        run = Path(row["run_dir"])
        status, missing = inspect(run, prepared)
        cases.append(dict(case=row["key"], native_source_run=str(run), config_sha256=sha(run / "config.json"),
                          status=status, missing_cash_events=missing))
    save(HERE / args.receipt, dict(prepared=prepared.name, prepared_sha256=sha(prepared / "prepared.json"),
         used_for_returns=False, registered_benches=0,
         omitted_unsupported_cash_changes_future_holdings=True, cases=cases))
    for row in cases:
        print(row["case"], row["status"], row["missing_cash_events"], flush=True)


if __name__ == "__main__":
    main()
