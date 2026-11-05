# Versioned raw closing prices: unadmitted research path

The original `run_asof_fixture` accepts a static, unversioned raw-close panel.
It is not point-in-time evidence: a later price correction can change a prior
closing NAV and the next opening order, while the conditional order audit
still passes. That entry point remains useful only for synthetic or otherwise
unadmitted inputs and retains `UNKNOWN` status.

The separate versioned-close path requires append-only observations with
`id`, exact session-close `price_date`, `known_at`, `revision_id`, `state` and
`raw_close`. It selects the newest observation available at **each day's own
close**, not at the end of the backtest. Latest-timestamp conflicts, missing
or withdrawn observations and late-only records yield missing values. The
schema rejects a final closing observation claimed known before that close,
so an available observation must in fact be timestamped exactly at the close
(including a 13:00 early close). This is intentionally strict and real feeds
published later may fail the contract.
The account replay already rejects a missing held-position mark or a missing
selected signal-close price. It must not forward-fill or infer availability.
An independent reconstruction checks all selected cells; it verifies only
conditional arithmetic, not whether the source's versions and timestamps are
complete or correct. No prices, fills, permissions or profitability are
certified. Full-market capacity has not been tested.

The dedicated wrapper passes the very same selected panel to the candidate,
benchmark, ledger and zero-fee counterfactual. Its receipt binds the normalized
version rows, selected panel, full selection trace and audit to both research
runs. Its separate local export includes those artifacts and the existing
net/zero-fee exports and an existing-format bundle of all underlying account
inputs plus caller-supplied source bytes; verification repeats the selection
audit and checks their bindings. A hash and a caller-supplied source do not
prove a truthful source-to-input transformation. This is not an admitted
data-source bundle and never changes the
frozen research gate from `UNKNOWN`. Data and derivatives may have storage or
sharing restrictions; exporting is explicit and requires applicable rights.
