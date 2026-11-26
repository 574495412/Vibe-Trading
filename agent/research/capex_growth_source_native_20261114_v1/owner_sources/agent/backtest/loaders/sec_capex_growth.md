# Reported two-fiscal-year capital expenditure growth

`index_reported_capex_facts` indexes only the literal USD-compatible source tag
`PaymentsToAcquirePropertyPlantAndEquipment`. `admit_annual_capex_growth` binds
it to the owning annual snapshot's selected accession, form, 330–400 day annual
duration, available time and maximum 550 day availability age.

The current annual span is exact. Two prior annual spans must exist in that
same selected filing, each ending precisely the day before the next one's
start. The intermediate year's reported value and duration are required to
prove the fiscal chain, even though only current and year-minus-two values
enter the factor. Leap years and 52/53-week fiscal calendars do not need a
guessed calendar-date offset.

Conflicting values, ambiguous spans, late facts, wrong units, missing fields,
negative payment values and nonrepresentable numbers remain unknown. Current
reported zero is admitted; a nonpositive year-minus-two denominator is not.
No missing-as-zero, PPE-change proxy, component substitution, stale annual
fallback or alternate accession is used.

This is a strict reported branch of pinned OpenSourceAP grcapx. Its source
conditionally imputes missing capex from annual PPE changes for sufficiently
old firms and uses 24-month-lagged Compustat snapshots. The local same-filing
comparative-year input does not reproduce those choices or its paper
portfolio. CompanyFacts captures and modeled acceptance clocks cannot
certify historical first-seen or unrevised values. The reader supplies no
stock-selection score, label, portfolio or deployment approval.
