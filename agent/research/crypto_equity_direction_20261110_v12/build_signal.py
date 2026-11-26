"""One directional component;no NFI composite-entry or profit reproduction."""

import inspect
import math


def directional_targets(scores, held, direction, quality, method, count, budget):
    if method not in {"direction", "joint"} or count < 1 or not 0 < budget <= 1:
        raise ValueError("Invalid directional admission contract")
    allowed = []
    for symbol, score in scores.items():
        d, q = direction.get(symbol, float("nan")), quality.get(symbol, float("nan"))
        passes = math.isfinite(d) and d > 0
        if method == "joint":
            passes = passes and math.isfinite(q) and q >= 25
        if math.isfinite(score) and score > 0 and (symbol in held or passes):
            allowed.append(symbol)
    ranked = sorted(allowed, key=lambda s: (-scores[s], s))
    incumbents = [s for s in ranked if s in held][:count]
    protected = set(incumbents[:max(0, len(incumbents) - 1)])
    selected = protected.union([s for s in ranked if s not in protected][:count - len(protected)])
    return dict.fromkeys(selected, budget / count)


def build_signal(parent, method):
    if method == "off":
        return parent
    if method not in {"direction", "joint"}:
        raise ValueError("Unknown direction policy")
    replacements = {
        "ENTRY_QUALITY = 'off'": f"ENTRY_QUALITY = {method!r}",
        "        quality = pd.DataFrame({s: f.entry_adx14 for s, f in data_map.items()})":
            "        quality = pd.DataFrame({s: f.entry_adx14 for s, f in data_map.items()})\n"
            "        direction = pd.DataFrame({s: f.entry_direction14 for s, f in data_map.items()})\n"
            "        self._entry_direction = {s: direction[s].shift(1) for s in direction}",
        "        return quality_targets(scores, held, quality, TOP_K, 0.8)":
            "        direction = {s: values.loc[timestamp] for s, values in self._entry_direction.items()}\n"
            "        return directional_targets(scores, held, direction, quality, ENTRY_QUALITY, TOP_K, 0.8)",
    }
    for old, new in replacements.items():
        if parent.count(old) != 1:
            raise ValueError("Parent signal/default contract changed")
        parent = parent.replace(old, new)
    return parent + "\n\n" + inspect.getsource(directional_targets)
