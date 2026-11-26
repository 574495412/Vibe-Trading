# Issuer policy-news associations

`issuer_policy_news_at` is a local native input extension. It records an
explicit policy relationship from an original issuer disclosure independently
of document tone, directional impact, market expectations or account returns.

Supply `DOCUMENT_FIELDS`, `RELATION_FIELDS`, exact source bytes keyed by SHA256,
the requested company symbol and a timezone-aware decision instant. Use the
actual venue close (including early closes), then the supported SignalEngine's
normal next-session execution lag. Source metadata must independently establish
the symbol/issuer binding; this loader checks annotation consistency and exact
visible source evidence, and does not discover or certify tickers or semantics.

An association requires the exact document version and matching issuer, an
identity excerpt, an explicit relationship excerpt and a declared review method.
Document availability cannot precede publication; relation availability cannot
precede document availability. A newer document version supersedes the old one
even if the new version has no completed relationship review. Later annotations
can withdraw a relationship but cannot change an earlier decision.

Only `direct_policy_subject` and `named_affected_product` are admitted relation
types. `mention_only` and `unknown` remain unresolved. Exact evidence is a
custody and review requirement, not proof that an arbitrary sentence entails
the supplied relation. Current retrospective review and modeled processing
clocks need explicit disclosure; hashes do not certify historical first-seen.

The output has no score, sentiment or automatic sector mapping. It always marks
corpus coverage uncertified. An empty ledger for an issuer does not mean zero
news, a neutral company outlook or a complete absence of policy effects. Do not
pass missing associations to `historical_events` as zero-valued complete news
coverage. Any later scoring policy needs a separately frozen hypothesis and
model/source provenance. Stock factors then use Registry and `factor_analysis`;
common macro state rules use supported SignalEngine and actual native accounts.
Funded evidence requires hypothesis/config/scaffold/backtest/link/actual bench.

The two-case source and clock audit, without strategy returns, is preserved in
`agent/research/policy_news_links_native_20261113_v1/`.
