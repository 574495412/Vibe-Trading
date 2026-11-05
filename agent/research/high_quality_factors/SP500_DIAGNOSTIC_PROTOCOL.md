# Separate public S&P 500 signal diagnostic

Frozen 2026-11-03, before any factor IC or strategy economic results from this
dataset are inspected. This diagnostic responds to the request to download a
public data package. It does not replace the frozen exchange-wide US account
contract in `README.md`, and cannot pass its account or promotion gates.

## Candidate and dates

Use the same single fixed 252/21 stock momentum ranking proxy and higher-is-
better direction. Use only the downloaded snapshot's historical S&P 500
membership as the source-labelled universe; it is a distinct, narrower cohort.
There is no tuning of direction, windows or instruments after results.

Daily adjusted closes and monthly final-session signals; history begins in
2004. Training signals: 2005–2017; validation: 2018–2021; OOS: 2022–2025.
All outcomes must finish within their respective period. Measure a 21-session
close-to-close forward return after each signal date as an **informational
label** only; this is not an achievable fill or a simulated account return.
An independently checked exchange session calendar is required. If a session
or an endpoint price is absent, do not forward-fill; record it as unavailable.

Calculate cross-sectional Spearman rank IC on each signal date over the
intersection of contemporaneously eligible, valid factor scores and valid
forward labels; at least 30 pairs are required for that date. The label-valid
intersection is used for this diagnostic statistic only, never to select an
investable portfolio. A security without a valid forward label is counted in
the censoring/coverage receipt. Record available membership, valid signal and
valid label counts and missing fractions per date. No missing return is
assumed zero, and no observations, periods or candidates are silently omitted.

Report per period and calendar year the number of eligible signal dates,
number with valid IC, mean and median rank IC, fraction positive, per-date
valid-pair counts and label censoring. Do not annualize an IC, add overlapping
labels as profits, call statistical sign a profitability claim, or reinterpret
this as French/Carhart portfolio replication. A failed or undefined statistic
is retained. No significance or economic promotion gate is inferred from these
descriptive diagnostics alone.

## Required provenance and limitations

Freeze downloaded bytes with SHA-256, source URL, release metadata, retrieval
time, schema, software versions and license status before computing the
diagnostic. Confirm the membership interval semantics and identifier collisions;
the effective-date snapshot is not proof that membership revisions were known
then. Document adjusted-price vintage, missing/delisted observations and
coverage rather than assuming they are complete or point-in-time. If data
identity or semantics cannot be established, stop with UNKNOWN and preserve
the receipt. The original next-open account gate remains pending until a
complete, independently audited account and appropriate data are available.
