"""Bind the previous score and prepare a causal, timestamped pair matrix."""
from argparse import ArgumentParser
import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd

from common import HERE, read, save, sha
from freeze import PRIOR

# Reuse the already audited return grid and action masking contract.
spec = importlib.util.spec_from_file_location("prior_semideviation_inputs", PRIOR / "prepare.py")
prior = importlib.util.module_from_spec(spec)
# The earlier module's own frozen-study reference is an input, not this study's.
prior_freeze = importlib.util.spec_from_file_location("semideviation_freeze", PRIOR / "freeze.py")
older = importlib.util.module_from_spec(prior_freeze)
prior_freeze.loader.exec_module(older)
import freeze
freeze.OLD = older.OLD
spec.loader.exec_module(prior)
bind, frame = prior.bind, prior.frame


def edges(values, threshold):
    """Estimate signed Pearson correlations only on complete, nonconstant windows."""
    known = np.isfinite(values).all(axis=0)
    selected = np.flatnonzero(known)
    centered = values[:, selected] - values[:, selected].mean(axis=0)
    length = np.sqrt((centered * centered).sum(axis=0))
    good = length > 0
    known[selected[~good]] = False
    selected = selected[good]
    normalized = centered[:, good] / length[good]
    correlation = normalized.T @ normalized
    blocked = np.ones((values.shape[1], values.shape[1]), dtype=bool)
    blocked[np.ix_(selected, selected)] = correlation > threshold
    np.fill_diagonal(blocked, False)
    return blocked, known, correlation, selected


def audit_and_prepare(returns, panel, executions, rules):
    dates = panel.index
    window = rules["lookback_sessions"]
    threshold = rules["upper_pearson"]
    matrices, observations, summaries = [], [], []
    point = dates[len(dates)//2]
    modified = returns.copy()
    modified.loc[modified.index > point] *= -7
    symbols = panel.columns.to_numpy(dtype=str)
    returns = returns.reindex(columns=symbols)
    for decision, execution in zip(dates, executions, strict=True):
        end = returns.index.get_loc(decision)
        assert decision < pd.Timestamp(execution) and end + 1 >= window
        sample = returns.iloc[end-window+1:end+1].to_numpy()
        mask, available, correlation, selected = edges(sample, threshold)
        assert np.array_equal(mask, mask.T) and not mask.diagonal().any()
        expected = np.atleast_2d(np.corrcoef(sample[:, selected], rowvar=False))
        assert np.allclose(expected, correlation, atol=1e-12)
        np.fill_diagonal(expected, 0.)
        assert np.array_equal(expected > threshold, mask[np.ix_(selected, selected)])
        if decision <= point:
            updated, other, _, _ = edges(modified.reindex(columns=symbols).iloc[end-window+1:end+1].to_numpy(), threshold)
            assert np.array_equal(mask, updated) and np.array_equal(available, other)
        eligible = panel.loc[decision].notna().to_numpy()
        joint = mask[np.ix_(eligible, eligible)]
        summaries.append(dict(decision=str(decision.date()), execution=execution, eligible=int(eligible.sum()),
                              eligible_without_valid_correlation=int((eligible & ~available).sum()),
                              blocked_eligible_pairs=int(joint.sum()//2)))
        matrices.append(mask)
        observations.append(available)
    return dict(symbols=symbols, executions=np.asarray(executions,dtype=str), blocked=np.stack(matrices),
                available=np.stack(observations)), summaries


def main():
    parser = ArgumentParser()
    parser.add_argument("cohort", choices=("US_early","US_recent","HK"))
    args = parser.parse_args()
    out = HERE/"runtime"/f"inputs_{args.cohort}_v1"
    out.mkdir(parents=True)
    protocol = read(HERE/"protocol.json")
    assert sha(HERE/"protocol.json")==read(HERE/"freeze_receipt.json")["protocol_sha256"]
    hashes = {}
    bound = {name:bind(hashes,row["path"],row["sha256"]) for name,row in protocol["inputs"].items()}
    old = read(bound["prior_protocol"])
    paths = {name:bind(hashes,row["path"],row["sha256"]) for name,row in old["inputs"].items()}
    market = protocol["cohorts"][args.cohort]["market"]
    original = read(bound[args.cohort])
    item = original["markets"][market]
    for path,digest in original["source_and_input_hashes"].items():
        bind(hashes,path,digest)
    feature_cfg = read(bind(hashes,item["base_config"],item["base_config_sha256"]))
    early = read(paths["restored_early"])["markets"]["US"]
    early_cfg = read(bind(hashes,early["base_config"],early["base_config_sha256"]))
    _, returns, _, _ = prior.market_inputs(market, paths, feature_cfg, early_cfg["us_corporate_actions"], hashes)
    if args.cohort=="US_early":
        restored = read(bound["restored_early_account"])
        for path,digest in restored["source_and_input_hashes"].items():
            bind(hashes,path,digest)
        latest = restored["markets"]["US"]
        item.update(base_config=latest["base_config"],base_config_sha256=latest["base_config_sha256"])
    baseline = item["scores"]["baseline"]
    score = frame(bind(hashes,baseline["path"],baseline["sha256"]))
    calendar = item["calendars"]["monthly"]
    assert list(score.index.strftime("%Y-%m-%d")) == calendar["decisions"]
    cached, summaries = audit_and_prepare(returns, score, calendar["executions"], protocol["correlation"])
    matrix = out/"correlation_pairs.npz"
    np.savez_compressed(matrix, **cached)
    item["pair_matrix"] = dict(path=str(matrix), sha256=sha(matrix))
    item["scores"] = {"baseline":baseline,"correlation_cap":baseline}
    bind(hashes,matrix)
    for path in [HERE/"protocol.json",HERE/"freeze_receipt.json",Path(__file__)]:
        bind(hashes,path)
    (out/"protocol.json").write_bytes((HERE/"protocol.json").read_bytes())
    (out/"factor_receipts.json").write_bytes((bound[args.cohort].parent/"factor_receipts.json").read_bytes())
    save(out/"input_review.json",dict(cohort=args.cohort, pair_observations=summaries,
                                      causal_prefix_checked=True, reused_original_score_sha256=baseline["sha256"]))
    save(out/"prepared.json",dict(cohort=args.cohort,protocol_sha256=sha(HERE/"protocol.json"),
                                   markets={market:item},source_and_input_hashes=hashes))
    print("PREPARED",args.cohort,len(summaries),matrix.stat().st_size,flush=True)


if __name__=="__main__":
    main()
