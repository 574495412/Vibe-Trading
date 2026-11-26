# Reviewed issuer repurchase disclosures

`issuer_repurchase_news_at(documents, relations, terms, source_bodies, symbol=..., as_of=...)` extends the native typed issuer-news reader. It validates exact reviewed source spans and dates, issuer/version bindings, and independent source, relation-review and terms clocks. It does not classify text automatically or calculate a signal or return.

The exact `TERMS_FIELDS` schema contains no executed-share or cash-amount fields. `current_authorization_disclosure` means a source-reviewed authorization disclosure; `historical_authorization_execution` means an update or arrangement under an older authorization. That historical enum is **not** certification of an executed or completed repurchase. Every record retains `completion_status='not_certified'`.

Program-change fields distinguish additional authorization, an increase, a new program, replacement, and unspecified comparisons. Do not reinterpret a target **remaining authorization balance** as the amount added, a program ceiling as realized purchases, or replacement as the old and new ceilings summed together. This input contract parses no numeric amounts.

Authorization and effective dates are separate, nullable fields, each requiring its own exact source date text. Publication, a press-release date, an effective date or a remaining balance's as-of date cannot fill an undisclosed board-approval date. An announced authorization cannot have a future claimed approval date; a future program effective date can be disclosed without certifying execution.

Instrument scope distinguishes explicit common equity, ordinary equity plus CDIs, and issuer share programs whose class is unspecified. A nearby dividend's common-stock wording is not evidence that a separate authorization paragraph named the same class. Issuer news never certifies that a specific traded class was purchased.

Terms remain unavailable until both the native relation review and terms review are known. A newer unreviewed document version invalidates the older association; missing terms stay unknown, not false/zero news. Parent `issuer_event_news_at` behavior is unchanged. No empty result certifies news absence, and no government policy, sentiment or sector effect is inferred.

The research checkpoint `agent/research/repurchase_news_source_native_20261114_v1/` replays17 exact2022Q1 source documents and tests49 contracts. It separately retains actual2026review clocks and explicitly counterfactual source+1h clocks. Those retrospective assumptions do not certify a historical automatic classifier or a complete news feed. The full286-document literal-candidate queue and368 unknown source records remain incomplete for economic research.
