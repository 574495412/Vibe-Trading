from common import HERE,ROOT,save,sha,read
from datetime import datetime,timezone
from backtest.loaders.sec_insider import official_quarter_urls
prior=HERE.parent/'us_insider_inputs_native_20261112_v1'
urls=official_quarter_urls((prior/'runtime/reference/sec_listing.html').read_text())
assert not (HERE/'input_protocol.json').exists()
paths=[prior/n for n in ['evidence_manifest.json','classification_source_notes.json','paper_primary_receipt.json','runtime/reference/harvard_primary_classification.pdf','runtime/reference/harvard_primary_classification.txt','runtime/reference/sec_listing.html']]+[ROOT/'AGENTS.md',ROOT/'agent/backtest/loaders/sec_insider.py']
plan=dict(frozen_at=datetime.now(timezone.utc).isoformat(),before_new_actor_states_factors_labels_or_accounts=True,
 study='Local coded-P/S reporting-entity rolling-pattern count;not exact open-market/person/paper replication',
 primary_source='https://dash.harvard.edu/server/api/core/bitstreams/7312037e-2b77-6bd4-e053-0100007fdf3b/content',source_sections=['II.Data','footnote11','AppendixTableA1','ExhibitA1'],
 classification_variant='Appendix rolling three preceding calendar years;reclassify only when each year active;otherwise retain previously observed classification;initial unknown;not main absorbing variant or trade-level same-month variant',
 initial_state='Unknown before first complete three-year observed history;do not infer lifetime past routine status',history_start='2019-01-01',classification_years=[2022,2023,2024,2025,2026],
 eligibility='Original Form4 nonderivative codedP acquiredA or S disposedD,positive quantity,known transaction date no later than filing,date>=2019-01-01,single reporting CIK;all issuers in captured archives,not selected-price-universe history',
 actor_identity='Canonical reporting CIK across issuers;CIK may be organization,not certified individual-person identity;one joint transaction never becomes independent owner bets',
 timing='Classification frozen Jan1 00:00 America/New_York from history available by that instant;filing-date EOD+1h reconstruction,not acceptance/firstseen;current purchase uses transaction-year classification',
 taint='Any known Form4/A indefinitely quarantines all its reporting actors because original mapping unresolved;any invalid/joint codedP/S row similarly quarantines its actors. Apply knowledge as of each annual classification and actual later decision;never retroactively taint earlier states. Amendment without owner quarantines its issuer. Current filing-window amendments quarantine issuer even during signal-execution lag.',
 missing='No eligible current P rows gives0 only under complete quarterly source coverage;any P row with uncertain identity/date/quantity/joint ownership or unclassified/tainted actor makes that issuer-window unknown. No zero fill of unknown. Late filings with transaction-year before2022 remain unknown.',
 windows='Prior calendar month end minus3calendar months plus1day through prior month end,inclusive filing dates;actual prior decision close for knowledge cutoff;same42monthly decisions and fixed495price cohort',
 characteristic='log1p(unique original single-reporting CIK coded-P buyers classified nonroutine),positive direction;ablation same-input-eligible classified buyers including routine. Monetary values unused;no USD/currency/price precision assumptions needed.',
 prospective_economics='Freeze full policy/account protocol before any factor diagnostics:baseline,classified-all-buyer control,nonroutine-buyer source and75%baseline/25%nonroutine rank blend,unknown contribution uses baseline rank. Source/control share same finite mask. Same original adaptive budget/Top10/dropout1/monthly/capital/cost/window. Do not tune this contract after outcomes.',
 limitations=['CodedP/S includes private purchases/sales;not source open-market filter','CIK entities not authenticated natural persons','Nonderivative security titles not fully mapped to common-share classes','Joint/invalid/amendment quarantine discards potentially usable information rather than resolving it','Current-vintage quarter extracts and modeled filing clocks,not historical vendor snapshots','Observed rolling state begins2019,not lifetime record','No independent out-of-sample history'],
 additional_original_archives={f'2019q{q}':urls[f'2019q{q}'] for q in range(1,5)},dependencies={str(p):sha(p) for p in paths},new_returns_computed=False,goal_complete=False)
save(HERE/'input_protocol.json',plan);print('FROZEN_PATTERN_INPUT_RULES',flush=True)
