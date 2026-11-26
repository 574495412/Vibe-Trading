# Next-month price-return labels

`next_month_price_returns` is a local native input extension. It computes
nominal close[end] / close[decision] - 1 from a completed XNYS month end to
the following XNYS month end. It adds no cash dividends or reinvestment and
does not substitute a fixed 21-session shift. Labels are future outcomes,
not historical decision inputs or an account return simulation.

The source grid and event mask must align exactly. Every held-session price,
including the starting price, must be finite and positive. Missing endpoint
history remains unknown. Any caller-declared nonordinary event after the
decision through the endpoint censors that stock-window; an event already
effective on the decision date is not a holding-period crossing. The caller
owns source identity, nominal units, event completeness and quote currency.

The first use caught a return-basis mismatch in inherited research labels:
20314 cells matched total-return endpoints, with 5537 differing from nominal
price endpoints. Original files and 3 completed diagnostics were preserved.
The corrected native labels received 3 separate native factor_analysis calls
under unchanged exposures, direction, lag, predictive gates and dates. Both
versions rejected the candidate. See dollar_volume_source_native_20261115_v1;
this does not alter the previously completed funded baseline account.
