# SIVB: halt versus positive vendor price row

This is a data-quality case, not a factor result, trade, account replay or
delisting valuation. It tests whether a positive opening-price row and the
absence of a vendor no-trade flag are enough to establish execution. They are
not. The account and S&P diagnostic gates remain **UNKNOWN / NOT_ADMITTED**.

## Independent public event evidence

On 2023-03-10, [Nasdaq announced](https://ir.nasdaq.com/news-releases/news-release-details/nasdaq-halts-svb-financial-group)
that trading in SVB Financial Group's SIVB and SIVBP was halted at **08:35:18
America/New_York**, and said the halt would remain in effect until its request
for information was satisfied. The [Nasdaq regular-session rule](https://listingcenter.nasdaq.com/assets/RuleBook/Nasdaq/rules/Nasdaq%20Equity%201.html)
describes a **09:30** Eastern start. The halt event therefore preceded the
regular open by 54 minutes and 42 seconds; March 10 was Eastern Standard Time
(`UTC-05:00`). The March 17 [issuer Form 8-K](https://www.sec.gov/Archives/edgar/data/719739/000119312523073665/d485308d8k.htm)
confirms that Nasdaq halted the common stock on March 10 and states that
Nasdaq would suspend it on March 28.

The halt timestamp is **event time**, not an observed receipt or publication
time for any market participant. These sources were checked through web text
on 2026-11-03 China time; their source bytes were not captured or hashed. We
did not obtain a complete, authoritative halt/resumption timeline, execution
tape, final settlement, corporate-action recovery or broker record. The cited
announcement alone does not prove the availability of a particular fill or
establish the status of every later session. Bank receivership and ownership
of the holding-company stock must not be conflated.

## Pinned package observations

The downloaded 2026-10-31 rolling-release price, membership and no-trade files
are verified by SHA-256 before and after reading. The detailed
[machine-readable receipt](SIVB_HALT_CASE_RECEIPT.json) contains the hashes,
methods, exact timestamps and limitations. Each of the SIVB rows for March
10, 13 and 14:

* has a positive finite `open` and `close`, a positive `volume` field, and
  a source label of `tiingo` in the downloaded package;
* has `open` and `close` numerically equal to its March 9 `close`;
* has no matching SIVB/date record in the package's `no_trade_days.csv`; and
* lies in the package's reconstructed `[2018-03-19, 2023-03-15)` membership
  interval.

`tiingo` here is a **package label**, not independent proof of the original
vendor's data or responsibility. The package's positive volume could be
carried or otherwise transformed; it does not by itself prove that shares
were executable at a regular opening auction. The reconstructed membership
interval does not establish when membership data became available, and the
same ticker label alone is not a complete permanent-security-ID audit.

In particular, the source row for March 10 cannot be treated as a verified
09:30 execution merely because its open and volume fields are positive or no
vendor flag was emitted. The audit does **not** remove or alter this row, nor
does it infer liquidation at the last price, zero, or any settlement amount.
Whether a strategy owned SIVB is deliberately not examined.

## Reproduce

With the pinned local package, pandas, NumPy and pyarrow installed:

```sh
PYTHONPATH=agent python agent/research/high_quality_factors/audit_sivb_halt_case.py \
  --output /tmp/sivb_halt_case_receipt.json
```

The script checks the three source-file hashes before and after reading,
reports signs and exact equality to the March 9 close without exporting the
price values, and rejects missing/duplicate case rows. A checksum only
identifies the downloaded bytes; it is not evidence that they are complete,
authoritative, historically available or licensed for redistribution.
