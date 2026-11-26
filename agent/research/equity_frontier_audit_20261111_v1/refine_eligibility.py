"""Separate economic comparability from a provably matching selection pool."""
from collections import defaultdict
from pathlib import Path
import ast

import numpy as np
import pandas as pd

from audit import HERE, read, save, sha, digest


def generate_signature(path):
    tree = ast.parse(path.read_text())
    engine = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "SignalEngine")
    function = next(node for node in engine.body if isinstance(node, ast.FunctionDef) and node.name == "generate")
    return digest(ast.dump(function, include_attributes=False))


def main():
    prior = read(HERE / "results.json")
    template = HERE.parent / "equity_skewness_native_20261111_v1/signal_engine.py"
    expected = generate_signature(template)
    field_templates = [HERE.parent / name / "signal_engine.py" for name in (
        "equity_residual_volatility_native_20261111_v1", "equity_variance_budget_native_20261111_v1")]
    field_signatures = {generate_signature(p) for p in field_templates}
    panel_signatures = {expected, generate_signature(HERE.parent / "equity_correlation_cap_native_20261111_v1/signal_engine.py")}
    field_cache = {}
    rows, unknown, groups = [], [], defaultdict(list)
    for original in prior["accounts"]:
        row = dict(original)
        run = Path(row["run_dir"])
        path = run / "code/score_panel.csv"
        code = run / "code/signal_engine.py"
        kind = generate_signature(code)
        config = read(run / "config.json")
        quote_files = sorted((run / "artifacts").glob("ohlcv_*.csv"))
        clock = pd.to_datetime(pd.read_csv(quote_files[0], usecols=[0]).iloc[:,0], utc=True)
        decisions = []
        for execution in pd.to_datetime(config["rebalance_mask"], utc=True):
            previous = clock[clock < execution]
            if not len(previous):
                raise ValueError("No observed prior-session clock")
            decisions.append(previous.iloc[-1])
        decisions = pd.DatetimeIndex(decisions)
        if path.exists() and kind in panel_signatures:
            table = pd.read_csv(path, index_col=0, float_precision="round_trip")
            table.index = pd.to_datetime(table.index, utc=True)
            table = table.reindex(decisions)
            source_evidence = dict(source_score_sha256=sha(path))
        elif kind in field_signatures:
            constants = {}
            for node in ast.parse(code.read_text()).body:
                if isinstance(node, ast.Assign):
                    for name in node.targets:
                        if isinstance(name, ast.Name) and name.id in ("SCORE_FIELD", "DECISION_FIELD"):
                            constants[name.id] = ast.literal_eval(node.value)
            assert len(constants) == 2 and all(isinstance(x,str) for x in constants.values())
            columns = {}
            for quote in quote_files:
                stat = quote.stat()
                key = stat.st_dev, stat.st_ino, stat.st_mtime_ns, constants["SCORE_FIELD"], constants["DECISION_FIELD"]
                if key not in field_cache:
                    data = pd.read_csv(quote, usecols=lambda c:c in (
                        "trade_date", "date", "timestamp", constants["SCORE_FIELD"], constants["DECISION_FIELD"]),
                        index_col=0, float_precision="round_trip")
                    data.index = pd.to_datetime(data.index, utc=True)
                    field_cache[key] = data[constants["SCORE_FIELD"]].where(data[constants["DECISION_FIELD"]].eq(1))
                columns[quote.stem.removeprefix("ohlcv_")] = field_cache[key].reindex(decisions)
            table = pd.DataFrame(columns, index=decisions)
            source_evidence = dict(native_quote_fields=constants)
        else:
            row.update(eligibility_status="UNKNOWN_NOT_INFERRED_FROM_REALIZED_HOLDINGS")
            unknown.append(dict(run_dir=str(run), study=row["study"], reason=row["eligibility_status"]))
            rows.append(row)
            continue
        assert table.index.is_unique and table.columns.is_unique
        table.index = pd.to_datetime(table.index, utc=True)
        assert table.index.is_monotonic_increasing
        columns = sorted(table.columns[np.isfinite(table.to_numpy()).any(axis=0)])
        mask = np.isfinite(table[columns].to_numpy())
        signature = digest(dict(dates=table.index.strftime("%Y-%m-%dT%H:%M:%SZ").tolist(),
            columns=columns, finite_mask=np.packbits(mask).tobytes().hex(), shape=list(mask.shape)))
        row.update(eligibility_status="FROZEN_SCORE_FINITE_MASK_AND_MATCHED_GENERATE_AST",
            eligibility_signature=signature, **source_evidence, source_code_sha256=sha(code),
            eligible_stock_observations=int(mask.sum()), minimum_names=int(mask.sum(axis=1).min()),
            strict_group_signature=digest([row["contract_signature"], signature]))
        rows.append(row)
        groups[row["strict_group_signature"]].append(row)
    output = []
    for signature, accounts in groups.items():
        unique = {}
        for row in accounts:
            item = unique.setdefault(row["financial_signature"], dict(representative=row, aliases=[]))
            item["aliases"].append(dict(study=row["study"], policy=row["policy"], run_dir=row["run_dir"]))
        candidates = list(unique.values())
        frontier = []
        for item in candidates:
            a = item["representative"]
            if not any(b["representative"]["calendar_cagr"] >= a["calendar_cagr"]
                       and b["representative"]["max_drawdown"] >= a["max_drawdown"]
                       and (b["representative"]["calendar_cagr"] > a["calendar_cagr"]
                            or b["representative"]["max_drawdown"] > a["max_drawdown"])
                       for b in candidates):
                frontier.append(item)
        a = accounts[0]
        output.append(dict(signature=signature, contract_signature=a["contract_signature"],
            market=a["market"], start=a["start"], end=a["end"], cost_labels=sorted({str(r["cost"]) for r in accounts}),
            claim_labels=sorted({str(r["claim"]) for r in accounts}), minimum_names=a["minimum_names"],
            eligible_stock_observations=a["eligible_stock_observations"], native_runs=len(accounts),
            unique_financial_paths=len(unique), frontier=sorted(frontier, key=lambda item:-item["representative"]["calendar_cagr"])))
    save(HERE / "eligibility_review_v2.json", dict(original_results_sha256=sha(HERE / "results.json"),
        same_native_contract_is_not_same_selection_pool=True, matched_template_sha256=sha(template),
        matched_generate_ast_signature=expected, supported_field_templates={str(p):sha(p) for p in field_templates},
        supported_panel_ast_signatures=sorted(panel_signatures), accounts=rows, strict_groups=output,
        unknown_eligibility=unknown, known_eligibility_runs=sum(g["native_runs"] for g in output),
        qualification_causality_not_certified_by_this_audit=True))
    print("ELIGIBILITY_REFINED", len(rows)-len(unknown), "known;", len(unknown), "unknown; groups", len(output), flush=True)


if __name__ == "__main__":
    main()
