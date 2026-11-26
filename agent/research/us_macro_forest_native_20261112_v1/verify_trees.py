"""Independent vectorized node traversal of exported data-only tree arrays."""

import numpy as np

from common import HERE, read, save


def main():
    checks = []
    for policy in ["forest_stock", "forest_macro"]:
        folder = HERE / "runtime/models" / policy
        if not (folder / "predictions.json").exists():
            continue
        rows = read(folder / "predictions.json")
        cache = {}
        max_error = 0.0
        cells = 0
        for row in rows:
            stamp, anchor = row["decision"], row["actual_fit_decision"]
            if anchor not in cache:
                with np.load(folder / (anchor + "_trees.npz"), allow_pickle=False) as source:
                    cache[anchor] = {key: source[key] for key in source.files}
            trees = cache[anchor]
            x = np.load(folder / (stamp + "_live.npy"), allow_pickle=False).astype(np.float32)
            prediction = np.load(folder / (stamp + "_prediction.npy"), allow_pickle=False)
            total = np.zeros(len(x))
            count = len([k for k in trees if k.endswith("_feature")])
            for i in range(count):
                prefix = str(i) + "_"
                nodes = np.zeros(len(x), dtype=int)
                left, right, feature, threshold, values, missing = [
                    trees[prefix + k]
                    for k in ["children_left", "children_right", "feature", "threshold", "value", "missing_go_to_left"]
                ]
                while True:
                    active = np.flatnonzero(left[nodes] >= 0)
                    if not len(active):
                        break
                    node = nodes[active]
                    value = x[active, feature[node]]
                    go_left = np.where(np.isnan(value), missing[node].astype(bool), value <= threshold[node])
                    nodes[active] = np.where(go_left, left[node], right[node])
                total += values[nodes, 0, 0]
            manual = total / count
            error = float(np.max(np.abs(manual - prediction)))
            assert error < 1e-12
            max_error = max(max_error, error)
            cells += len(prediction)
        checks.append(
            dict(
                policy=policy,
                months_checked=len(rows),
                predictions_checked=cells,
                exported_annual_forests=len(cache),
                max_prediction_error=max_error,
                independent_node_traversal=True,
                partial_model="failure.json" in [p.name for p in folder.iterdir()],
            )
        )
    save(
        HERE / "tree_verification.json",
        dict(checks=checks, passed=True, no_sklearn_predict_called_by_verifier=True, no_account_simulation=True),
    )
    print("TREE_ARRAY_TRAVERSAL_PASSED", checks, flush=True)


if __name__ == "__main__":
    main()
