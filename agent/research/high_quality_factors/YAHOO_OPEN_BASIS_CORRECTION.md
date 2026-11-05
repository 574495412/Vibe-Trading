# Correction: neutral split factors in the source table

After the first source-basis calculation, an independent reviewer found that
the input's `stock_splits` field contains many `1.0` values. The initial
implementation included these no-effect factors in `later_split_count`, and
therefore its `with_later_split` and `without_observed_later_split` strata
were incorrect. The initial receipt is retained as
[YAHOO_OPEN_BASIS_INITIAL_RECEIPT.json](YAHOO_OPEN_BASIS_INITIAL_RECEIPT.json).

A multiplicative factor of exactly `1.0` has no price effect, so the
corrected code excludes it from the observed **non-unit factor** count; zero
or null likewise provides no observed factor and does not prove no event.
This is a correction to labeling/counting in the original protocol, not proof
about why the provider emitted any particular value. Boolean and complex
values are rejected as invalid even if numerically equal to zero or one.
All fixed source inputs, dates, tolerance, observed outputs and the candidate
formula remain unchanged. The arithmetic product is unchanged by dropping
ones, so the overall before/after agreement and disagreement counts are the
same; the split strata in the initial receipt must not be used.

The corrected [receipt](YAHOO_OPEN_BASIS_RECEIPT.json) includes corrected
strata and the current script hash. Neither version validates action
completeness, security identity, or execution; missing provider events and
nulls remain unknown. This correction was made after inspecting the first
result and must not be treated as an independently preregistered subgroup
discovery. The original, pre-comparison protocol remains unedited.

The field name `stock_splits` does not establish that every non-unit value is
a share split. A further reviewer noted that the source has an AXP value of
approximately 1.142465 on 2005-10-03; an [SEC filing](https://www.sec.gov/Archives/edgar/data/820027/000110465906015078/a06-5951_1ex13.htm)
describes the contemporaneous Ameriprise spin-off. This does not prove why
the source recorded that number; it demonstrates why the field's individual
values need event-level reconciliation. The corrected strata are counts of
non-unit source values, not verified counts of share splits. Neither those
values nor this price comparison authorize treating them as changes to
account shares or receivables.
