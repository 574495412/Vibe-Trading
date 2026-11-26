# SEC policy-document source admission

This is a local native input extension, not upstream functionality, a complete
news feed, a semantic classifier or a profitable strategy. It extends the
project's existing SEC input owners rather than introducing an account engine.

`admit_policy_header(header_body, event=...)` checks an original metadata-ready
8-K Item8.01 against a complete source header. Exact accession, sole filer CIK,
filing date, New York acceptance clock and primary document filename must agree.
The supplied modeled availability is acceptance plus one hour. By default,
multi-filer documents remain unknown. Explicit `allow_exact_coregistrant=True`
requires every FILER to have one unique CIK/name and exactly one to match the
target CIK. It retains all filer identities and does not certify that the
target is the sole subject of the document. SUBJECT COMPANY cannot replace
the target FILER. Amendments, missing/mismatched metadata and conflicting
clocks remain unknown.
This first step can reject an input before acquiring another source document.

`admit_policy_document(header_body, document_body, event=...)` also requires
visible original 8-K/Item8.01 content, accepting the observed `Item. 8.01`
heading punctuation as well as `Item 8.01`. It records both hashes and normalized
visible text after the existing policy-news text owner's hidden-node removal.
The caller must retain successful complete capture receipts for the exact URLs.
Source byte custody does not prove that every paragraph concerns the filer.
Linked exhibits are not fetched by this interface.

`policy_review_hits(text)` reports literal export-control, tariff, sanction,
regulatory and geopolitical mentions with exact text offsets and context.
Mentions can occur in other filing items or legal boilerplate. No hit is not
evidence of no event. Neither result admits a policy association, assigns
sentiment, infers market expectations or propagates a signal to sector peers.

Actual relationships require full source review and the existing
`issuer_policy_news_at` interface, with exact issuer and relationship evidence
and document/annotation version clocks. Current retrospective review and a
modeled processing delay do not certify a historical real-time feed.
Missing text/relationships must not be converted to zero-valued news factors.

Capture remains owned by `sec_earnings_text.capture_text`: sequential shared
SEC throttle/contact, bounded response, no retries or alternate routes, global
stop on403/429. `source_archive` additionally accepts a newly captured closed
`primary.raw` for lossless gzip storage; existing receipt/hash contracts and
header/exhibit behavior are unchanged. Only the current job's closed source
files may be encoded; old study files are not rewritten.

`policy_primary_corpus_native_20261113_v1` freezes all308cached candidates in
2023Q4 of the original495-stock universe. This source-engineering quarter
contains earlier inspected NVIDIA cases and is not independent OOS. Original
index coverage gaps, metadata uncertainties, unrequested exhibits, unfiled
events and the rest of the account window remain outside its coverage.
Mixed Other Events documents may incidentally discuss distributions or actions;
this research adds no structured dividend/action inputs or accounting changes.

Only after a full, frozen, adequately covered semantic input exists should a
stock signal proceed through Registry/factor_analysis and supported
SignalEngine/hypothesis/configuration/actual backtest/link/SQLite bench. Common
macro states use the supported allocation interfaces, not invented stock IC.
The source corpus and green tests alone establish no funded return.

The separate full-history input study reconciles these source-format extensions
with the sealed pilot: all256 original default proof objects remain exact;
the prior single heading-format failure can now be read from identical bytes,
and36 existing multi-filer headers admit the exact target only with opt-in.
Original failures are retained. No source version, signal, financial threshold,
stock pool, account window or economic result is rewritten by this extension.

## Independently verified filing and acceptance dates

`recover_policy_acceptance_clock(header_body, event=...)` is an explicit local
source extension for an original 8-K whose sole metadata rejection was
`acceptance_date_conflict`. SEC filing dates can differ from acceptance dates;
the original header must independently match the exact legal filing date and
the raw submissions acceptance instant. The caller retains complete successful
capture receipts. The function returns a new candidate and header proof; it
does not mutate the original event, read the primary document, supply a semantic
review, or certify historical public dissemination.

The returned candidate requires explicit
`allow_header_verified_date_difference=True` when subsequently calling
`admit_policy_header` or `admit_policy_document`. This flag requires an explicit
boolean and checks `accepted_source` against the original header instant.
Defaults and default proof layouts retain the old same-date contract.
Amendments, additional rejection reasons, missing zones, mismatched instants,
identity differences and wrong original filing dates remain rejected. No legal
filing date is substituted for a missing acceptance timestamp. The one-hour
availability remains a model assumption, not a measured delivery latency.

`sec_acceptance_clock_probe_20261114_v1` retains the initial use of the 10-K-only
parser on three 8-Ks as failed diagnostic evidence. Its three new exact header
captures succeeded; the subsequent 8-K source checks recovered those three
clocks. Twenty sampled prior successful headers compare exactly with both the
retained pre-extension implementation and original proof objects. This is a
bounded diagnostic, not recovery of the entire 274-record unknown-clock cohort
or a repaired strategy backtest.

`policy_source_acceptance_clock` is a separate source-clock-only interface for
exact 8-K and 8-K/A originals. It independently validates the raw UTC instant,
header New York acceptance, legal filing date, Item 8.01, target FILER identity,
and primary filename/form. It preserves the original metadata rejection
reasons. A clock proof does not admit a primary document, semantic association,
historical first-seen time, or an amendment version link. This lets a native
event input locate an uncertain update without treating it as a new event.
The owning default document-admission interfaces retain their earlier rules.
