# Local same-annual source gross profitability inputs

The pinned [OpenSourceAP GP kernel](https://github.com/OpenSourceAP/CrossSection/blob/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/Predictors/GP.py)
defines positive `(revt-cogs)/at` for SIC<6000 or SIC>=7000.
Python/Stata, metadata and GPL2 were read through native DocReader without
executing reference code. The Novy-Marx2013 full paper was not read or its
portfolios replicated. Source metadata specifies June/12month/value-weighted
quintiles; monthly price-only diagnostics are an explicit local adaptation.

`index_annual_operating_filings` remains the native annual identity/clock owner.
The new `index_annual_gross_profit_facts` and `annual_gross_profit_snapshot`
admit original same-accession/form/filed/current fiscal-end sales, COGS and
instant Assets. Sales and COGS must share one330..400day annual interval;
USD aliases must agree. SG&A, net income and literal GrossProfit are not used
to select, veto or replace these inputs. Missing costs are not reported zero.
Signed sales/costs and explicit zeros remain data. Finite positive assets are
a disclosed local downstream guard, absent from the source's bare division.

Select the latest known fiscal end, then annual version by available_at and
accession, using acceptance+1h and550day age from availability. A new missing,
conflicting or unsupported annual does not fall back to a previous version.
Future facts cannot change a past missing/known state. Comparative prior-year
columns, Q4 synthesis, quarterly-to-annual sums and unreported components are
unsupported. Actual raw values, units, identities and reasons remain in proofs.

`admitted_source_sic` requires the exact dated anchored issuer header. It never
substitutes today's company profile or another co-registrant's classification.
The fixed2022header is a local historical proxy, not dynamic annual CompustatSIC.
Financial codes6000..6999inclusive and unknown classification are excluded in
Registry `core_source_gross_profitability`. Original SEC headers have Eastern
acceptance clocks; CompanyFacts/submissions retain their supplied clocks.
Neither current bytes nor modeled availability certify original feed arrival.

Native Registry owns the GP formula/filter and native factor_analysis owns
predictive/group-return diagnostics. Funded strategies, if admitted, must use
supported SignalEngine/hypothesis/config/backtest/actual bench workflow.
Old literal-GrossProfit/Assets G screens remain auxiliary historical evidence;
their existence does not constitute a native replication of this source ratio.

Completed monthly-adaptation evidence is retained under
`agent/research/gross_profitability_source_native_20261117_v1/`.
