# Load the frozen factor through a separate project registry

`registry_zoo/research/momentum_252_21.py` is an external zoo plugin for
Vibe-Trading's existing `Registry(zoo_root=...)`. It delegates to the frozen
`membership_at_close` and `momentum_252_21` research functions; it does not
change the default zoo, the factor definition, or the account protocol.

From the repository root, with the project's dependencies (including Pydantic
2) installed and `agent` on the Python path:

```python
from pathlib import Path
from src.factors.registry import Registry

zoo_root = Path("agent/research/high_quality_factors/registry_zoo")
registry = Registry(zoo_root=zoo_root)
scores = registry.compute("research_momentum_252_21", {
    "close": adjusted_close,
    "pit_membership": membership,
    "pit_membership_known_at": membership_known_at,
})
```

For example, execute from the repository root with `PYTHONPATH=agent python`.
The three values above must be aligned date-by-security pandas DataFrames with
permanent security IDs. `close` is adjusted close; its timezone-aware index
must be a complete, independently verified exchange session-close calendar.
`membership` uses nullable or ordinary boolean columns, and
`membership_known_at` contains timezone-aware timestamps for those records.
Unknown, missing, false, or late-known membership is ineligible; missing
panels and invalid input schemas fail. The research function applies current
and endpoint price checks and computes the same fixed 252/21-bar z-score.

This custom registry contains only the research zoo; it is not merged with
the bundled registry. Registry-level output validation also rejects an output
that is more than 95% missing, so a short warmup or insufficient eligible
cross-section can raise `RegistryError` rather than produce a usable result.
Callers must treat this exception as an unknown research result, not as a
flat-position instruction or evidence that the factor failed economically.
The adapter cannot establish that supplied prices, identifiers, adjustment
vintages, membership, timestamps, or the calendar are genuine or complete.
It does not submit orders and does not establish historical profitability,
paper readiness, or live readiness. Data admission and accounting gates in
the research README remain unchanged.

Run the integration check with:

```sh
PYTHONPATH=agent python -m pytest agent/research/high_quality_factors/test_registry_zoo_adapter.py -q
```
