"""Reconcile stored scores, and attribute equal-count differences on identical NFI fills."""

from csv import DictReader
from gzip import open as open_gzip
from math import exp, fsum, isclose

from study import CANDIDATE, CONTROLS, HERE, MODEL_IDS, checked, read, receipt, write


def payoff(row):
    return float(row["profit_abs"]) / float(row["prior_equity"])


def trade_key(row):
    return row["clock"], row["pair"]


def verify_scores(filename, model):
    with open_gzip(filename, "rt", newline="") as stream:
        rows = list(DictReader(stream))
    assert len({trade_key(row) for row in rows}) == len(rows)
    tags = model["tags"]
    for row in rows:
        daily = float(row["signed_return"])
        liquidity = float(row["liquidity_rank"])
        assert isclose(float(row["interaction"]), daily * liquidity, rel_tol=1e-14, abs_tol=1e-16)
        assert isclose(payoff(row), float(row["payoff"]), rel_tol=1e-14, abs_tol=1e-15)
        values = [(float(row[field]) - mean) / scale
                  for field, mean, scale in zip(model["features"], model["mean"], model["scale"], strict=True)]
        for name, identifier in MODEL_IDS.items():
            coefficients = model["models"][name]["coef"]
            category = fsum(c for tag, c in zip(tags, coefficients) if tag == row["tag"])
            linear = model["models"][name]["intercept"] + category + fsum(
                value * coefficient for value, coefficient in zip(values, coefficients[len(tags):])
            )
            assert isclose(1 / (1 + exp(-linear)), float(row[identifier]), rel_tol=0, abs_tol=1e-15)
    return rows


def compare(rows, report, model):
    take = len(rows) // 4
    keys = {}
    for identifier in MODEL_IDS.values():
        sorted_events = sorted(rows, key=lambda row: (-float(row[identifier]), *trade_key(row)))
        baseline = report["models"][identifier]
        selected = {trade_key(row): payoff(row) for row in sorted_events[:take]}
        keys[identifier] = selected
        filtered = [payoff(row) for row in rows if float(row[identifier]) >= model["thresholds"][identifier]]
        for data, key in ((selected.values(), "matched_quarter"), (filtered, "fixed_training_cutoff")):
            saved = baseline[key]
            assert saved["selected"] == len(data)
            assert saved["wins_at_least_1pct"] == sum(y >= .01 for y in data)
            assert saved["losses_at_least_1pct"] == sum(y <= -.01 for y in data)
            if data:
                assert isclose(saved["mean_payoff"], fsum(data) / len(data), abs_tol=1e-15)
    candidate = keys[CANDIDATE]
    attribution = {}
    for name in CONTROLS:
        original = keys[name]
        introduced = {key: candidate[key] for key in candidate.keys() - original.keys()}
        lost = {key: original[key] for key in original.keys() - candidate.keys()}
        assert len(introduced) == len(lost)
        return_delta = (fsum(introduced.values()) - fsum(lost.values())) / take
        expected = (
            report["models"][CANDIDATE]["matched_quarter"]["mean_payoff"]
            - report["models"][name]["matched_quarter"]["mean_payoff"]
        )
        assert isclose(return_delta, expected, abs_tol=1e-15)
        attribution[name] = {
            "selected_in_both": len(original.keys() & candidate.keys()),
            "replaced": len(introduced), "payoff_improvement": return_delta,
            "introduced_large_wins": sorted(
                [{"first_fill": clock, "pair": pair, "normalized_profit": value}
                 for (clock, pair), value in introduced.items() if value >= .01], key=lambda row: (row["first_fill"], row["pair"])),
            "omitted_large_wins": sorted(
                [{"first_fill": clock, "pair": pair, "normalized_profit": value}
                 for (clock, pair), value in lost.items() if value >= .01], key=lambda row: (row["first_fill"], row["pair"])),
        }
    return attribution


def main():
    result_file = HERE / "result.json"
    result = read(result_file)
    model = read(checked(result["model"]))
    rows = verify_scores(HERE / "diagnostics/training.csv.gz", model)
    confirmations = len(rows)
    attribution = {}
    for case, report in result["held_out"].items():
        rows = verify_scores(HERE / "diagnostics" / case / "events.csv.gz", model)
        confirmations += len(rows)
        attribution[case] = compare(rows, report, model)
    write(HERE / "verification.json", {"result": receipt(result_file), "verified_events": confirmations,
                                       "probabilities_recomputed": confirmations * len(MODEL_IDS),
                                       "equal_count_attribution": attribution,
                                       "scope": "Retrospective fixed-count ranks on the same observed trades; no wallet replay"})


if __name__ == "__main__":
    main()
