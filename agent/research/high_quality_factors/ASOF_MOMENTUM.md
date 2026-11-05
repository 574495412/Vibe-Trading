# Version-aware momentum research component

`asof_momentum.py` is an experimental, separate implementation of the frozen
252/21-bar ranking formula. It is connected to a separate
[version-aware account fixture](ASOF_RESEARCH_RUNNER.md) and
[versioned input bundle](ASOF_INPUT_BUNDLE.md), with independent signal and
score-conditional order audits. It is not a data or economic admission gate.
The tests use invented records; they do not establish a valid vendor source,
reproducible real account results or profitability.

Each version names a permanent security ID, the exact session close whose price
is described, a timezone-aware `known_at` instant, a revision ID, a state and
an adjusted close. An already causally derived membership mask is supplied
separately. For each signal close T, the component selects the latest record
available by T for that security's T, T−21 and T−252 observations. It requires
each price version to be available no earlier than its own session close.
The component accepts explicitly supplied calendar sessions; the caller must
separately enforce the frozen monthly signal schedule and complete calendar.
Absent data, a latest `missing` or `withdrawn` record, an invalid value, and
multiple latest records at the same instant remain unavailable; the component
does not fall back to an older value. A later unique record may resolve an
earlier timestamp conflict for a later signal. Every endpoint's selected
revision, availability and reason is returned separately from the scores.
Conflicting latest revisions are listed in a dedicated JSON string field;
there is no selected revision for that endpoint.

An append-only version table and timestamps are **caller assertions**. A
provider must independently establish publication and actual availability,
complete revision history (including deletions), security identity, and the
method and vintage of price adjustments. Selecting independently recorded
endpoints does not by itself prove that their adjustments form a coherent
snapshot: if a provider republishes historical prices together, its complete
snapshot or verified event stream must be reconstructed for each T. Sparse
revision rows cannot be assumed to imply unchanged values unless the source's
semantics and continuity establish that. A later stock split may scale both
endpoints equally, but arbitrary corrections and action revisions need not.

The prototype validates every input version, indexes only dates needed by the
signals, and loops over signals, IDs and endpoints in Python. The bounded
[synthetic endpoint benchmark](ASOF_ENDPOINT_BENCHMARK.md) does not demonstrate
full-US capacity. Full-US historical memory, capacity and runtime have **not** been
measured or validated. `asof_signal_audit.py` independently reconstructs the
signal-time selections and scores from the supplied version rows; if distinct
raw values collapse to an indistinguishable score tie, it retains an UNKNOWN
conformance outcome. A passing reconstruction still does not verify source
identity, timestamps or revision completeness. A future real-data adapter must
produce and verify the version stream and membership states against source
records. The separate fixture consumes signal-indexed scores, while its order
audit remains conditional on those scores. Execution prices, corporate-action entitlements,
delistings, cash accounting and the original research gates still require
independent source and ledger evidence.
