# US common-stock quotation reference

`USQuoteReference` supplies strict next/previous **positive displayed-quotation reference levels**, with a cent grid at/above USD1 and a .0001 grid below USD1. At the boundary, above .9999 is 1 and below 1 is .9999. There is no positive level below .0001. Input serialization uses `Decimal(str(value))`. Supported source sessions are 2011-02-11 through 2026-09-30.

This opt-in reference is neither per-venue/broker acceptance nor a rounding rule for simulated execution prices. OTC eligibility, security identity and actual tick restrictions require separate evidence. Private sub-.0001 order exceptions are not included. See [FINRA6434](https://www.finra.org/rules-guidance/rulebooks/finra-rules/6434).

Native `turtle_system2.system2_inputs(..., quote_profile='us_common_min_quote_reference')` applies this only to channel boundaries. Default `legacy_cent` retains the prior fixed-cent calculations. Neither N, sizing nor other channel-independent fields change. The conditional full-window standard-cost study is economically rejected; it is not a source-futures replication or live execution approval. See `agent/research/turtle_quote_reference_native_20261114_v3/README.md`.
