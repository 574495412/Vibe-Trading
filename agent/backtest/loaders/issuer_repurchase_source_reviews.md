# Scoped source reviews for repurchase notifications

This is a local native input extension, not upstream functionality, automated
semantic classification, complete company-news coverage or account evidence.

`issuer_repurchase_source_reviews_at` uses the existing versioned issuer-event
reader for source bytes, issuer evidence, relation versions and document/review
availability. Its review table has the exact `REVIEW_FIELDS` schema and one
immutable row per issuer link. Each row attests to the full visible primary:
start zero, exact normalized text length and SHA256, full relation evidence,
and an exact observed excerpt. These checks bind the reviewer statement to its
scope; they cannot independently establish the statement's semantic truth.

`no_current_authorization_notice_in_primary` only excludes a new issuer-equity
repurchase authorization notice in those bytes. It does not establish that
there was no other news, that linked exhibits contain no authorization, that
an existing authorization is unaffected, or that purchases/redemptions actually
occurred. Debt terms, preferred-stock restrictions, ASR arrangements, personnel
updates and distribution announcements require explicit scope and topic.
Unresolved classifications cannot exclude a notice. Review clocks cannot
precede the issuer relation; actual future review cannot clear past uncertainty.
New unreviewed document versions invalidate earlier reviews.

`repurchase_notice_calendar(..., source_review_ledger=...)` accepts explicit
`documents`, `relations`, and `reviews` frames. In the separately declared
counterfactual mode only, copied relation and review clocks become the exact
source availability. Actual review rows remain unchanged. A scoped exclusion
must match the source feed's issuer and original clocks, and cannot contradict
an existing positive authorization notice. All other uncertain sources remain
uncertain; no absent row is interpreted as zero news. The optional argument's
default preserves the previous calendar output.

The owning source-document parser separately accepts internal whitespace in
an observed `Item 8. 01` heading after validating the original exact 8-K/8.01
header. It does not accept Item 8.02/8.010. This format correction does not read
linked exhibits, modify old failures or create historical review availability.

Reviews, source validation and a prepared calendar do not prove returns. Any
strategy still requires the actual native hypothesis/configuration/SignalEngine
backtest, successful linking and bench readback under its declared contract.
