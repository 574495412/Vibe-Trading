# Fixed-ratio stock-only merger: research model

The `stock_merger` event supports a narrow stock-for-stock conversion in the
synthetic or unadmitted cash-account replay. At the effective session, an old
position terminates, and each old share creates a fixed number of shares of a
distinct successor security. The successor shares remain a separately marked
claim until their explicitly supplied availability instant; they cannot be sold
before delivery. On delivery they become holdings. Outstanding orders for the
old security are cancelled under the replay's conservative event policy; an
order for the successor is cancelled when the account has a positive stock
claim. If the account held no old shares, no claim arises and a successor
order is not cancelled merely because of the merger. The successor's close is
required to mark any undelivered claim.

The cash component must be exactly zero; `pay_date` and `pay_available_at`
must be absent. The share ratio must be positive and fixed, the successor ID
must be known, and `known_at` and stock availability must be timezone-aware
instants satisfying the replay's checks. Successor actions through the delivery
session are rejected because adjustments to undelivered rights are not modeled.
Fractional shares are retained. Cash-in-lieu, elections, withholding, taxes,
conditional consideration, unknown entitlements, due bills and other
unmodeled rights are not supported. An old security must leave the eligible
universe by the effective date.

`test_stock_merger.py` uses hand-calculated synthetic positions to check the
claim, valuation, eventual delivery, malformed terms and independent ledger
and strategy reconstructions. Passing tests do not establish source-event
completeness, permanent identity, point-in-time availability, actual broker
processing, fill liquidity or economic performance. No real merger event has
been admitted by this addition.
