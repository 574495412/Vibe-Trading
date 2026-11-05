# Restricted stock spin-off model

This research-only model represents one narrowly defined stock distribution.
It does not establish the rights, ex-date, acquisition price, delivery, taxes,
or execution of any actual security. All tests use artificial account data.

The event kind is `stock_spinoff`. The `effective_date` is an independently
verified ex-entitlement session, **not** a record or payment date. The caller
must explicitly supply the assertion
`entitlement_policy="previous_close_no_due_bill"`: shares held at the prior
close have a fixed, unconditional entitlement and there is no due-bill
transfer mechanism that the account needs to track. This string is a caller
assumption, not evidence that the assumption is true. Unknown or different
policies fail closed. The caller must establish event and source completeness
independently; the overall research gate remains UNKNOWN.

For each parent share held before the ex-session open, the account records a
fixed positive `stock_ratio` of a distinct child permanent ID. The parent's
shares remain unchanged at the event; selling the parent at that open does
not remove the already established child claim, and buying at that open does
not create one. A pending child order is cancelled if a positive child claim
is created, otherwise the event does not cancel the order. The account cannot
sell undelivered child shares or use them as cash. It marks them at the
child's positive supplied close; a missing mark refuses the run. Actual
`stock_available_at` must be explicitly supplied at or after the event open;
opening or intraday delivery follows the existing stock-receivable model.
Child corporate actions from the event through the first delivery session are
unsupported and cause rejection. The model retains fractional shares and
does not cover cash-in-lieu, tax, withholding, conditional distributions,
share elections or unmodelled settlement terms. Its use requires evidence
that those omissions do not change the account under study.

The 2005 American Express/Ameriprise distribution is **not an admitted case**.
The [American Express SEC announcement](https://www.sec.gov/Archives/edgar/data/4962/000090342305000632/amexco8k-ex99_0824.htm)
describes record-to-distribution trading with rights transfer and fractional
cash; that due-bill handling and cash-in-lieu are outside this model. The
`stock_splits` vendor field previously seen for AXP does not establish actual
child shares. Precise account-level delivery and other required evidence have
not been verified; do not feed this event into the model as if they had.

Run the synthetic checks from the repository root with the research Python
dependencies:

```sh
PYTHONPATH=agent python -m pytest agent/research/high_quality_factors/test_stock_spinoff.py -q --import-mode=importlib
```

The strategy audit matches event terms to the caller's source-action table and
reconstructs signals and orders. The separate ledger audit reconstructs stock
claims, delivery, cash, holdings and NAV. Their agreement verifies only the
provided model and inputs, not authentic event terms, complete corporate
actions, live fills, or economic quality.
