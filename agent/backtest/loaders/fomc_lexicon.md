# Source FOMC lexical-tone inputs

This local extension uses Gorodnichenko/Pham/Talavera's June14,2022draft,
AppendixD1(paperp72/PDFp73). It is not the authors' BERT model, audio model,
code implementation or a trading strategy. Published word lists and pairing
direction remain literal,including the `decelarat` stem and the limited PanelC
negations. Contextually odd classifications are not corrected after outcomes.

`lexical_statement_tone` normalizes NFKC/case/apostrophes/hyphens and splits
parts at punctuation/newlines. It matches component token prefixes,longest
token-span first within each panel,then earliest/nonoverlapping occurrences.
All within-part occurrence pairs count. A PanelC presence swaps the part's
dovish/hawkish counts once. These explicit token/part/count conventions are
local adaptations where the paper does not provide executable detail.
The source ratio is(dovish-hawkish)/(dovish+hawkish);no pairs is unknown.
This deterministic measure is not certified semantic ground truth.

`released_statement_tones` consumes original statement text admitted by the
unchanged `fomc_text.statement_text` owner,which excludes votes and boilerplate.
Source bytes,identity,release time and modeled release+1h remain evidence
requirements. `monthly_tone_shift_states` chooses the latest released and
immediately previous statements at actual XNYS month-end close,including DST
and early closes. Missing/zero-pair latest observations cannot revive older
scores. The latest statement expires after90calendar days. Exact rational
differences avoid false sign changes from rounded display scores.

The native source study has38known statements,42known states(9negative shifts,
33nonnegative),31related tests and independent regex/fraction readback.
Four actual native cash accounts/initial benches are complete and disabled;
the local negative-shift50%/otherwise100%budget hypothesis fails50%/25%.
Keep its37.83%CAGR/19.83%DD and matched full-control38.68%/22.81% distinct.
No stock Registry definition or cross-sectional IC is inferred from common tone.
