# Direct parent continuing-income quarter input

This local native extension supplies a single economic measure:
`us-gaap:IncomeLossFromContinuingOperations`, reported in USD for a directly
reported 75–105 day quarter. The source taxonomy description attributes the
after-tax result to the parent. The NCI-inclusive concept, EPS, net income,
annual-minus-YTD synthesis and non-USD values are not substitutes.

`quarterly_parent_income_records` binds values to the original accession,
form, filing date and current report-period end. Identical values can repeat;
conflicting values, quarter starts or source metadata stay unknown. Signed
income and explicit zero remain valid observations. Missing new 10-Q fields
invalidate the older quarter. A 10-K without a directly reported selected
quarter does not invent Q4. Source acceptance must be timezone-aware and after
the reported period ends; availability is modeled acceptance plus one hour.

`select_parent_income_snapshot` reuses the native quarterly snapshot selector:
latest known report-period end, then availability/version, with a maximum 183
days from period end. Input preparation must preserve the exact issuer map,
original metadata and source hashes. Current CompanyFacts plus historical
filing clocks do not certify a historical API vintage or original-report text.

The earnings-streak adaptation supplies thirteen exact calendar-month as-of
snapshots at lags 0,3,...,36. It requires all thirteen values. Its source boundary
arithmetic is pinned OpenSourceAP NumEarnIncrease, but this parent-income
measure and availability contract are explicit local adaptations, not
Compustat IBQ or original-paper replication. The source missing-as-positive
branch does not certify absent SEC measurements; unknown inputs remain unknown.
The source all-positive default-zero boundary is preserved.

The first real study failed input coverage: only 7–29 eligible stocks per
decision and more than 95% unknown factor cells. The native Registry rejected
the output. Tests and a research definition do not establish predictive power,
a new accepted alpha or a completed account backtest.
