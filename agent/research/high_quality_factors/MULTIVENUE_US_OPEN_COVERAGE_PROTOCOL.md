# Multi-venue US equities: 2005 source-coverage diagnostic

Fixed 2026-11-03 before downloading or inspecting the publisher's US-equity
Parquet file. This is a post-hoc data-quality investigation of previously
identified missing openings; it is not a strategy, signal, return, or account
evaluation, and it cannot admit the data source.

Use the publisher's public
[dataset](https://huggingface.co/datasets/billyyiu747/multi-venue-market-history)
at repository revision `7291a396b02d3807e86a54436eba10da63ad813e`, file
`pre-core/us_equities_daily_ohlcv_20000103_20260925.parquet`. Its metadata
reports 90,487,547 bytes and SHA-256
`e0e09c9a47699f77f310b1318998d4a00e6b3693538a06c05ff82aa50ade3c20`.
The dataset card is labeled CC BY-NC-SA 4.0; provenance of the underlying
equity market data, the publisher's rights to license every underlying source,
delisting completeness, price adjustment, and time-of-publication history
remain unverified. The publisher describes 801 tickers: the source is not the
frozen all-US universe. Keep the downloaded file in ignored local data; do not
represent it as a verified independent source.

Compare to the **existing 1,579 2005 label × next-session-date pairs** from
`HF_2005_OPEN_SUPPLEMENT_RECEIPT.json`, SHA-256
`a739458a6066f50cefd08bed8e30d4f34da271e411b277a196af1c94564e4c3b`.
Use the targets from the original pinned membership, prices, and exchange
calendar as required by that receipt. Match only exact ticker text and date;
never normalize, strip suffixes or substitute prices. Count missing matches,
duplicates/ambiguous matches, invalid/nonpositive opening prices, and unique
positive-opening matches, plus per-session aggregates. Stop if the source
schema cannot be interpreted without guessing. Hash the source and all inputs
before and after analysis. No matched value proves permanent identity,
independent provenance, an executable open, historical availability, fill,
or cash/event treatment. Keep all research and economic gates UNKNOWN.
