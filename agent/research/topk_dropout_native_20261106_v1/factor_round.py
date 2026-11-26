"""Prepare registered candidate signals on the unchanged native account data bridge."""

import csv
import json
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

CANDIDATES = {
    "riskadj": (
        "core_risk_adjusted_momentum_252_21",
        "https://ciencia.ucp.pt/en/publications/momentum-has-its-moments/",
    ),
    "momrev": ("core_momentum_reversal_252_21", "https://www.nber.org/papers/w2533"),
    "residualblend": ("m12_plus_market_residual_equal", "https://repub.eur.nl/pub/22252/ResidualMomentum-2011.pdf"),
    "intermediate": ("core_intermediate_momentum_12_7", "https://doi.org/10.1016/j.jfinec.2011.05.003"),
    "high52": ("academic_high52w", "https://onlinelibrary.wiley.com/doi/full/10.1111/j.1540-6261.2004.00695.x"),
    "earnings_overlay": ("intermediate_plus_available_eq", "https://www.nber.org/papers/w20984"),
    "horizon_blend": ("m12_plus_intermediate_equal_rank", "https://doi.org/10.1016/j.jfinec.2011.05.003"),
    "seasonal_overlay": ("intermediate_plus_calendar_seasonality", "https://doi.org/10.1016/j.jfineco.2007.02.003"),
    "filing_overlay": ("m12_plus_filing_response", "https://www.nber.org/papers/w20984"),
    "recent_overlay": ("m12_plus_recent_rank", "https://doi.org/10.1016/j.jfineco.2011.05.003"),
    "acceleration_overlay": ("m12_plus_acceleration_rank", "https://doi.org/10.1016/j.jfineco.2011.05.003"),
    "acceleration_filing": ("m12_acceleration_plus_filing_response", "https://www.nber.org/papers/w20984"),
    "intermediate_acceleration_filing": (
        "intermediate_plus_acceleration_filing", "https://www.nber.org/papers/w20984"
    ),
    "regime_fixed": ("regime_fixed_factor_selector", "https://www.nber.org/papers/w20439"),
    "regime_learned": ("regime_native_history_selector", "https://www.nber.org/papers/w20439"),
}


def prepare_candidates(out, bridge, base_inputs, call_analysis, save, sha, modes, *, filing_lineage=False):
    from src.factors.registry import Registry
    from src.tools.factor_analysis_tool import FactorAnalysisTool

    close = pd.read_csv(base_inputs / "total_return.csv", index_col=0, parse_dates=True)
    labels = base_inputs / "factors/returns.csv"
    momentum = pd.read_csv(base_inputs / "factors/MOM.csv", index_col=0, parse_dates=True)
    base_mask = momentum.notna()
    registry = Registry()
    paths = {}
    receipts = {}
    for mode, (factor_id, _) in CANDIDATES.items():
        if mode not in modes:
            continue
        inputs = {}
        coverage = {}
        if mode in {"regime_fixed", "regime_learned"}:
            from regime_research import apply_plan, component_scores

            design = out.parent / "regime_design_v1"
            design_file, plan_file = design / "design.json", design / "selection_plan.json"
            study = json.loads(design_file.read_text())
            inputs = {**study["input_hashes"], str(design_file): sha(design_file),
                      str(plan_file): study["plan_sha256"]}
            for path, digest in inputs.items():
                assert sha(Path(path)) == digest, path
            (spy_path,) = (Path(path) for path in inputs if path.endswith("/inputs/SPY.US.csv"))
            spy = pd.read_csv(spy_path, index_col=0, parse_dates=True).total_return
            manifest = json.loads((out.parent / "acceleration_filing_v1/filing_event_manifest.json").read_text())
            plan = json.loads(plan_file.read_text())
            coverage = {"state_counts": study["state_counts"], "causal_selection_verified": study["future_prefix_verified"]}

            def compute(panel):
                return apply_plan(component_scores(panel, momentum, spy, manifest), plan, mode.removeprefix("regime_"))
        elif mode == "residualblend":
            from src.quantlib.combination import combine_factors

            prior = base_inputs.parents[2] / "source_strategy_rd_20261106_v1"
            (receipt,) = (
                r for r in json.loads((prior / "prepared.json").read_text())["prices"] if r["symbol"] == "SPY.US"
            )
            path = prior / "inputs/SPY.US.csv"
            assert sha(path) == receipt["sha256"]
            spy = pd.read_csv(path, index_col=0, parse_dates=True).total_return.reindex(close.index)
            assert spy.notna().all() and spy.gt(0).all()
            benchmark = pd.DataFrame(dict.fromkeys(close.columns, spy), index=close.index)
            inputs = {str(path): receipt["sha256"]}

            def compute(panel):
                residual = (
                    registry.compute(
                        "core_market_residual_momentum_126_63", {"close": panel, "benchmark_close": benchmark}
                    )
                    .reindex_like(momentum)
                    .where(base_mask)
                )
                m12 = (
                    registry.compute(
                        "core_momentum_252_21",
                        {
                            "close": panel,
                            "cash_dividend": panel * 0,
                            "split_ratio": panel * 0 + 1,
                        },
                    )
                    .reindex_like(momentum)
                    .where(base_mask)
                )
                return combine_factors({"m12": m12, "market_residual": residual}, method="equal").composite
        elif mode in {"horizon_blend", "seasonal_overlay"}:
            from src.quantlib.combination import combine_factors

            def compute(panel):
                intermediate = registry.compute("core_intermediate_momentum_12_7", {"close": panel})
                if mode == "horizon_blend":
                    confirmation = registry.compute(
                        "core_momentum_252_21",
                        {
                            "close": panel,
                            "cash_dividend": panel * 0,
                            "split_ratio": panel * 0 + 1,
                        },
                    )
                else:
                    confirmation = registry.compute("core_same_calendar_month_momentum", {"close": panel})
                price = intermediate.reindex_like(momentum).where(base_mask).rank(axis=1, pct=True)
                other = confirmation.reindex_like(momentum).where(base_mask).rank(axis=1, pct=True)
                assert price.notna().equals(base_mask)
                if mode == "horizon_blend":
                    assert other.notna().equals(base_mask)
                ranks = {"intermediate": price, "confirmation": other}
                return combine_factors(ranks, method="equal", standardize=False).composite
        elif mode in {"recent_overlay", "acceleration_overlay"}:
            component_id = {
                "recent_overlay": "core_recent_momentum_126_21",
                "acceleration_overlay": "core_momentum_acceleration_231_21",
            }[mode]

            def compute(panel):
                base = (
                    registry.compute(
                        "core_momentum_252_21",
                        {"close": panel, "cash_dividend": panel * 0, "split_ratio": panel * 0 + 1},
                    )
                    .reindex_like(momentum)
                    .where(base_mask)
                )
                component = registry.compute(component_id, {"close": panel}).reindex_like(momentum).where(base_mask)
                assert base.notna().equals(base_mask)
                assert component.notna().equals(base_mask)
                return (2 * base.rank(axis=1, pct=True) + component.rank(axis=1, pct=True)) / 3
        elif mode in {"filing_overlay", "acceleration_filing", "intermediate_acceleration_filing"}:
            from filing_response import compute_filing_scores, event_manifest
            from src.quantlib.combination import combine_factors

            study = base_inputs.parents[2]
            prior = study / "source_strategy_rd_20261106_v1"
            (receipt,) = (
                r for r in json.loads((prior / "prepared.json").read_text())["prices"] if r["symbol"] == "SPY.US"
            )
            path = prior / "inputs/SPY.US.csv"
            assert sha(path) == receipt["sha256"]
            spy = pd.read_csv(path, index_col=0, parse_dates=True).total_return
            manifest, inputs = event_manifest(
                study, momentum, sha, save, out / "filing_event_manifest.json", connect_successors=filing_lineage
            )
            inputs[str(path)] = receipt["sha256"]
            coverage["admitted_windows_before_quote_check"] = sum(len(rows) for rows in manifest.values())

            def compute(panel):
                m12, event, composite = compute_filing_scores(registry, panel, spy, momentum, manifest)
                coverage["valid_event_scores"] = int(event.notna().sum().sum())
                if mode in {"acceleration_filing", "intermediate_acceleration_filing"}:
                    acceleration = (
                        registry.compute("core_momentum_acceleration_231_21", {"close": panel})
                        .reindex_like(momentum)
                        .where(base_mask)
                    )
                    assert acceleration.notna().equals(base_mask)
                    price = (2 * m12.rank(axis=1, pct=True) + acceleration.rank(axis=1, pct=True)) / 3
                    composite = combine_factors(
                        {"acceleration_price": price, "filing": event.rank(axis=1, pct=True)},
                        method="equal",
                        standardize=False,
                    ).composite
                    pd.testing.assert_frame_equal(composite.where(event.isna()), price.where(event.isna()))
                    if mode == "intermediate_acceleration_filing":
                        intermediate = (
                            registry.compute("core_intermediate_momentum_12_7", {"close": panel})
                            .reindex_like(momentum)
                            .where(base_mask)
                        )
                        assert intermediate.notna().equals(base_mask)
                        composite = (2 * composite.rank(axis=1, pct=True) + intermediate.rank(axis=1, pct=True)) / 3
                return composite
        elif mode == "earnings_overlay":
            from earnings_overlay import earnings_inputs
            from src.quantlib.combination import combine_factors

            folder = base_inputs.parents[2] / "quarterly_earnings_inputs_20261105_v1"
            values, sectors, inputs, excluded_late = earnings_inputs(folder, momentum, sha)
            earnings_rank = registry.compute(
                "core_earnings_common_rank",
                {
                    "fund:earnings_quality": values,
                    "fund:momentum_12_1": momentum,
                    "sector": sectors,
                },
            )
            coverage = {
                "known_eq_before_close": int(values.notna().sum().sum()),
                "excluded_after_close": excluded_late,
                "overlay_rank_cells": int(earnings_rank.notna().sum().sum()),
                "monthly_overlay_cells": earnings_rank.notna().sum(axis=1).tolist(),
            }

            def compute(panel):
                intermediate = registry.compute("core_intermediate_momentum_12_7", {"close": panel})
                rank = intermediate.reindex_like(momentum).where(base_mask).rank(axis=1, pct=True)
                return combine_factors(
                    {"price": rank, "earnings": earnings_rank}, method="equal", standardize=False
                ).composite
        else:

            def compute(panel):
                return registry.compute(factor_id, {"close": panel}).reindex_like(momentum).where(base_mask)

        candidate = compute(close)
        assert candidate.notna().equals(base_mask), (mode, "common eligible mask differs")
        assert np.isfinite(candidate.to_numpy()[base_mask.to_numpy()]).all()
        cutoff = pd.Timestamp("2025-01-01")
        perturbed = close.copy()
        perturbed.loc[cutoff:] *= np.linspace(1.5, 3.0, len(close.loc[cutoff:]))[:, None]
        prefix = compute(perturbed)
        pd.testing.assert_frame_equal(candidate.loc[:"2024-12-31"], prefix.loc[:"2024-12-31"])

        folder = out / "candidates" / mode
        folder.mkdir(parents=True)
        score_file = folder / "scores.csv"
        candidate.to_csv(score_file)
        result = call_analysis(FactorAnalysisTool(), score_file, labels, out / "factor" / factor_id)
        bridge_payload = yaml.safe_load(bridge.read_text())
        hashes = {}
        for entry in bridge_payload["sources"]:
            symbol = entry["symbol"]
            if symbol not in candidate:
                continue
            source = out / "candidates" / mode / f"{symbol}.csv"
            with open(entry["path"], newline="") as before, source.open("w", newline="") as after:
                reader = csv.reader(before)
                writer = csv.writer(after, lineterminator="\n")
                header = next(reader)
                date_col, score_col = header.index("date"), header.index("score_MOM")
                writer.writerow(header)
                scores = candidate[symbol].rename_axis("date")
                lookup = {str(d.date()): score for d, score in scores.items()}
                latest = ""
                for row in reader:
                    score = lookup.get(row[date_col], np.nan)
                    if np.isfinite(score):
                        latest = repr(float(score))
                    row[score_col] = latest
                    writer.writerow(row)
            entry["path"] = str(source)
            hashes[str(source)] = sha(source)
        candidate_bridge = folder / "data_bridge.yaml"
        candidate_bridge.write_text(yaml.safe_dump(bridge_payload))
        paths[mode] = candidate_bridge
        receipts[mode] = {
            "factor_id": factor_id,
            "score_file": str(score_file),
            "score_sha256": sha(score_file),
            "bridge_inputs": hashes,
            "score_cells": int(base_mask.sum().sum()),
            "factor_result": result,
            "extra_input_hashes": inputs,
            "coverage": coverage,
            "causality_prefix_verified": True,
        }
    save(out / "candidate_inputs.json", receipts)
    return paths
