# Typed issuer event inputs

`issuer_event_news.issuer_event_news_at` is a local native input adapter over
`issuer_policy_news_at`, not an upstream strategy or an automated classifier.
It retains the existing document and annotation tables, exact source hashes,
visible evidence, company identity, document revisions and two availability
clocks. Historical documents with today's annotations are unavailable at an
earlier decision time. A modeled processing clock must be declared separately.

The adapter supports the original policy relationship types and three explicit
additional reviewed types:

| Relation | Output event domain | Meaning |
|---|---|---|
| `direct_geopolitical_subject` | `geopolitical_relationship` | Source explicitly links the issuer to a geopolitical matter. |
| `direct_business_subject` | `business_disclosure` | Source explicitly describes issuer business information or an action; no policy or geopolitical cause inferred. |
| `corporate_macro_outlook` | `corporate_forecast_not_policy_actual` | Issuer's own macro forecast or related outlook; not a government actual or consensus surprise. |

`event_association_admitted` means an exact reviewed source relationship is
available. It does not mean financial materiality, a completed action, a new
independent episode, positive/negative sentiment or a tradable surprise.
`event_domain` preserves the distinction. The policy interface's
`association_admitted` field is absent, and its default relation contract is
unchanged. Mentions, unknown and unreviewed versions remain unadmitted. Missing
rows never certify no news, and future unreviewed revisions invalidate old
annotations in the same way as the owning policy reader.

Before calling the owner for source/version/clock validation, new types are
mapped to `unknown` in a detached table. Only the exact annotation IDs selected
by the owner regain their declared type. Conflicting annotations are rejected
before mapping so two new types cannot collapse into a seemingly identical
unresolved record. Neither inputs nor the owner's globals are modified.

Validation: `agent/tests/test_issuer_event_news.py` and the original policy
reader suite. The source study
`agent/research/policy_semantic_2022q1_native_20261113_v1` performs actual native
reads on 22 reviewed documents, 88 historical document clocks, future-prefix
comparisons and 84 comparisons with the previously sealed policy-only corpus.
These are input checks; they are not factor analyses or account backtests.
