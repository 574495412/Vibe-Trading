# 2005 opening-bar label diagnostics: frozen method

This is a retrospective data-coverage and identifier diagnostic, not a
factor, trading, return, or data-admission calculation. Fix the input universe
to the existing 12 signal-date records in `HF_2005_OPEN_SUPPLEMENT_RECEIPT.json`,
including all 1,579 pairs with daily-source open missing or absent. Verify the
receipt hash, original S&P source hashes, 12 shard hashes and XNYS schedule
before and after the calculation. A missing or corrupt shard aborts; it is not
classified as absent market data.

For every such pair, inspect all rows on the next New York calendar day for
the exact original source label. Report whether there is a matching bar at
the scheduled 09:30 open, only later in the regular session, only outside the
regular session, or no rows at all. Separately derive two deterministic
*candidate text variants*, with no claim of identity: remove one final
`-YYYYMM` suffix; then replace `.` by `-` or `-` by `.` in the stripped label.
Never strip `Q`, infer prior company names, or use fuzzy matching. For each
pair report exact timestamp and regular-day coverage for these candidates,
collisions with other active original source labels, duplicate 09:30 records,
and positive finite open/volume. A candidate must never be substituted into
the signal, investment universe, or account. Retain all unmatched cases and
do not choose a filter based on the measured coverage.

Separately audit the previously noted `LEHMQ-201203`/`LEH` example. Use SEC
original documents available before the measured date for historical issuer
and ticker claims, and independently report whether either raw source uses
that text and whether an exact 09:30 bar exists. Later SEC documents may be
used only as retrospectively identified leads, never proof of prior knowledge.
CIK identifies an issuer, not necessarily a share class or dataset series;
neither a text match nor a public statement authenticates a vendor's bars.

Save complete per-label classifications, source hashes, code and calendar
versions, coverage counts and limitations in new artifacts. Recompute input
hashes after reading. The pre-existing frozen S&P diagnostic remains UNKNOWN:
this audit establishes neither continuous security identity nor data rights,
corporate-action treatment, actual opening fills or historical data vintage.
