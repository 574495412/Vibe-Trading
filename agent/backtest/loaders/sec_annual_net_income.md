# Local annual parent net-income input

`annual_net_income_snapshot` consumes the annual identity selected by native
`common_equity_snapshot`. It requires an exact accession, current fiscal end,
form and filed date, USD flow over 330–400 inclusive days, acceptance+1h and
the existing 550-day maximum age. Only literal `NetIncomeLoss` is accepted;
zero and negative values remain signed observations. Distinct starts/amounts,
invalid values, missing latest amendments and unsupported forms remain UNKNOWN.

There is no ProfitLoss (including NCI), income before extraordinary items,
continuing-income, EPS, comparative-year, quarterly summation or older-report
fallback. The SEC definition excludes the portion attributable to NCI. This
local literal-field adapter cannot certify historical Compustat NI or historical
API first-seen. The inherited conditional common-equity identity is not widened.

Pinned OpenSourceAP RoE (9f053398c4995651d822e90d81526d0644c6f3e5) uses
annual NI/CEQ, positive direction, retains negative denominators, and its
SignalDoc specifies abs(prc)>5 and June/12-month portfolios. Local factor
`core_annual_return_on_common_equity` masks zero/nonfinite denominators and
overflow. Apply the source price filter using existing exact nominal USD
month-end quotes; the local next-month diagnostics/monthly holdings differ
from the source annual portfolio. Registry/FA must precede any supported native
SignalEngine funded combination. A related profitability mechanism is not
automatically independent alpha or source-paper replication.
