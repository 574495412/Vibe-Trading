# SEC insider input and source-method checkpoint

This checkpoint adds and validates a local native input path for a different information source. It produces **no new factor registration,predictive test,return label,account or bench**. The50%net calendar CAGR/25%drawdown goal remains active;the34.40%/19.98%baseline and all earlier failures remain unchanged.

## Captured evidence

27original SECquarterly ZIPs cover2020Q1—2026Q3. The primary16quarter collection spans2022Q4—2026Q3and supports the original42monthly decision windows from March2023through August2026. Eleven additional quarters stage the missing2020—2022actor-history warmup. They have archive/schema/key/foreign-key checks;the combined27quarter actor history has not yet been reconciled or classified.

| Detailed primary16quarter audit | Count |
|---|---:|
| Submissions |782746|
| Reporting-owner rows |845614|
| Non-derivative transaction rows |1171077|
| Original Form4codeProws |95051|
| Form4/Aamendments |11608|
| Prows with joint reporting owners |16123|
| Prows with uncertain acquisition,quantity,date or owner |582|
| Prows with unknown extracted quantity×price |3771|
| Prows in the linked fixed2022issuer collection |3669|
| Cohort-linked Form4/Aamendments |1105|

The native source join is many-to-one between transaction and filing tables. Owner sets remain separate;the same transaction is never multiplied by the number of joint reporting owners. Distinct owner IDs are reporting entities,not proof of independent economic bets. CIKnormalization does not infer price/security identity or rewrite ticker histories. Four cohort-linked Prows retain uncertainty:three acquisition/disposition contradictions and one unknown/future transaction date.

An independent stdlib TSVimplementation checks2799437primary source rows,all family counts,3669cohort row states/owner sets,3665exact extracted-value products and42filing windows. This is independent implementation verification of the same source bytes,not independent-source authentication. The initial all-market uncertainty count differed by two:Python's broad calendar accepted source year0024while the native nanosecond-date contract kept it unknown. The verifier now uses the same explicit timestamp support;the original rows and native states remain unchanged. Neither date was guessed to2024.

## Original-file checks and limits

Two deterministic samples were selected before original XML inspection. Issuer,owner and nonnumeric transaction fields match. Both prices differ from the more precise XMLvalue within the published two-decimal extract scale. For example,the selected sample reports187.5967in XMLand187.6in the extract;another transaction in that filing reports139.1238versus139.12. The second selected filing has50.2067versus50.21. The initial exact-numeric check failure,original receipts and unchanged sample selection are preserved. These checks do not authenticate every original filing or certify exact original-dollar values. Extract currency and complete common-share/class semantics remain uncertified.

[SEC's dataset and update notes](https://www.sec.gov/data-research/sec-markets-data/insider-transactions-data-sets) and its captured documentation explain the original-quarter files and table schema. CodePincludes open-market **or private** purchases;it is not a pure open-market flag. Amendments remain separate and unresolved,not silently added as new purchases or used to overwrite historical originals. Subsequent-quarter spillovers are retained through adjacent source coverage. The2023—2025extracts were revised in July2025to add a field;current bytes do not certify historical dataset vintage.

The modeled clock is the filing date's NewYork end-of-day plus one hour. It is deliberately not labeled SECacceptance or historical first-seen. The retrospective monthly audit uses prior-calendar-month-end,then subtracts3calendar months and adds1day for an inclusive filing-date window. The first window is2022-11-29through2023-02-28;the last is2026-05-01through2026-07-31. No transaction date is substituted for publication availability. Future amendment handling must consider all information known by the actual decision,including during the execution lag.

## Owning implementation and reference rules

The new owner is `agent/backtest/loaders/sec_insider.py`,a local extension to checkout0.1.18at recorded HEAD,not upstream official Vibe strategy functionality. Its APIs are `SECInsiderArchiveClient.fetch`,`read_quarter` and `admitted_family`. Streaming limits,immutable receipt/hash checks,flat ZIP/CRC validation,schema/keys/foreign keys and explicit uncertain states are covered by14targeted tests,including the unchanged shared HTTPstreaming interface. Raw data remain local and ignored.

[Quiver's monthly insider tutorial](https://www.quiverquant.com/tutorial/insiderbuyingstrategy/) and GitHubscript are pinned at`b3e629a0dfac943952535357e267bda0f60babc3`;the retained source is MITlicensed and is not executed. It ranks three-month filing windows,uses a one-month target lag and up to10equal-weight holdings. Its calendar-month execution at a price close differs from the project's native prior-decision/next-open contract. Its private API,price feed,dynamic membership,capital and costs do not establish results for this fixed495stock/USD10000account. No publisher return is registered as a native result.

The [primary Harvard-hosted paper](https://dash.harvard.edu/server/api/core/bitstreams/7312037e-2b77-6bd4-e053-0100007fdf3b/content) is captured and method sections/ExhibitA1reviewed;not all82pages are claimed read. It requires a trade in each preceding year before trader-level classification. Main-table routine status is absorbing;the rolling appendix variant differs. Insufficient history is unclassified. The failed NBERfetch remains alongside the successful primary institutional copy. `classification_source_notes.json` records the definitions and unresolved eligibility/public-clock/pre-sample questions.

## Next required research

Reconcile the combined actor history and confirm eligible trade types/public clocks,then freeze the selected main/appendix method,initial state,amendment handling and joint-filing interpretation. Do not choose a simplified classification merely because it is easier to compute,or infer nonroutine behavior from missing history. Monetary ranking additionally needs an explicit currency/precision contract. Only then implement/evaluate the characteristic through native Registry/factor_analysis and supported SignalEngine,hypothesis/config/backtest/actual SQLiteinitial-bench chain with the same capital,window,cost and baseline controls.

No market-price or dividend data were requested,no orders were submitted and no running service was changed. Dataset readiness,source learning,factor validity,historical net performance and deployment remain separate.

Evidence: [input_quality.json](input_quality.json), [independent_verification.json](independent_verification.json), [original_filing_checks.json](original_filing_checks.json), [classification_source_notes.json](classification_source_notes.json), [workflow_owners.json](workflow_owners.json), [evidence_manifest.json](evidence_manifest.json).
