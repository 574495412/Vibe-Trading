"""Read-only check of the exposure constants consumed by actual native runs."""
import ast
from pathlib import Path

import pandas as pd

from common import HERE, read, save, sha


def main():
    prep = read(HERE / "runtime/inputs_recent/prepared.json")
    item = prep["markets"]["US"]
    table = pd.read_csv(item["budget_path"], float_precision="round_trip")
    states = pd.read_csv(HERE / "runtime/inputs_recent/gpr_states.csv")
    assert list(table.decision) == list(states.decision)
    for state, schedule in zip(states.itertuples(index=False), table.itertuples(index=False), strict=True):
        expected = (.5 if state.risk_high else 1.) if state.state_known else schedule.adaptive
        assert schedule.gpr_switch == expected
        assert schedule.full_control == (1. if state.state_known else schedule.adaptive)
        assert schedule.baseline == schedule.adaptive
    checks = []
    accounts = read(HERE / "runtime/accounts_v1/accounts.json")
    assert len(accounts) == 6
    for row in accounts:
        assert row["status"] == "ok"
        run = Path(row["run_dir"])
        code = run / "code/signal_engine.py"
        assert sha(code) == read(run / "research_provenance.json")["signal_sha256"]
        tree = ast.parse(code.read_text())
        assignments = {node.targets[0].id: ast.literal_eval(node.value) for node in tree.body
                       if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)}
        expected = {r.execution: (r.decision, float(getattr(r, row["policy"]))) for r in table.itertuples(index=False)}
        assert assignments["EXPOSURE_BY_EXECUTION"] == expected
        assert assignments["SCORE_FIELD"] == "score_monthly_baseline"
        assert assignments["TOP_K"] == 10 and assignments["N_DROP"] == 1 and assignments["BUDGET"] == 1.
        checks.append(dict(case=row["key"], native_signal_sha256=sha(code), exposure_decisions_checked=len(expected),
                           native_signal_exposures_equal_frozen_source_schedule=True))
    audits = read(HERE / "runtime/accounts_v1/per_account_audits.json")
    save(HERE / "native_exposure_audit.json", dict(native_cases=6, exposure_decisions_checked=sum(c["exposure_decisions_checked"] for c in checks),
         target_cells_independently_checked=sum(a["target_cells_checked"] for a in audits),
         max_target_error=max(a["max_target_error"] for a in audits), max_nav_error=max(a["max_nav_error"] for a in audits),
         max_cash_error=max(a["max_cash_error"] for a in audits), cases=checks, reporting_only=True))
    print("AUDITED_NATIVE_EXPOSURES", 6 * 42, flush=True)


if __name__ == "__main__":
    main()
