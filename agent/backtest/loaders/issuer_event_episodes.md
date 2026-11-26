# Latest known issuer episode disclosures

`latest_issuer_episode_disclosures_at` is a local native input extension over
`issuer_event_news_at`. It groups exact admitted annotations using explicit
analyst episode assignments. It computes no signal, sentiment, allocation or
return, and does not certify current legal or transaction status.

Assignments use `ASSIGNMENT_FIELDS` from the module. They bind exact annotation
link, event, version, symbol and issuer IDs. `assignment_known_at` is a third
clock and cannot precede the annotation. `role_evidence` must equal that link's
validated source excerpt; optional qualifications must be visible source text.
Episode and role names are declared metadata, not independently certified
semantic inference. Retrospective actual clocks and modeled processing clocks
must remain separate.

Within each symbol/issuer/episode, only currently admitted, known assignments
participate. Latest means greatest document availability, not greatest human
annotation timestamp. Later retrospective review of an old document therefore
cannot make that document the latest source. Equal source clocks retain all
candidates and leave the single event/role fields empty. Native document
revisions and annotation clocks retain their owning-reader behavior; an
unreviewed new version cannot inherit an old annotation.

The result retains the known disclosure history and latest qualifications.
`later_unassigned_company_source_count` reports later selected issuer documents
without a known episode assignment. It is limited to the provided corpus and
window, and zero does not certify no other news. Missing/future assignments are
reported in attributes; empty output never proves no episode exists.
`operative_status_certified`, `semantic_classification_certified` and
`coverage_complete` always remain false.

The API leaves the policy/event interfaces, their allowed types and their
inputs unchanged. It does not infer that a proceeding ended, all approvals
were obtained, or a transaction completed merely from an episode label. Those
claims require their own exact source disclosures and qualifications.

Validation: `agent/tests/test_issuer_event_episodes.py`, alongside the existing
event and policy-reader suites. The 2023Q3 source study exercises actual
ICE/AMGN disclosure clocks and original decision cutoffs through this API.
These are input checks, not factor analyses or account backtests.
