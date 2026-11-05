# OpenSourceAP Mom12m publisher portfolio arithmetic

Arithmetic check: **PASS**. Monthly figures are publisher-reported aggregate percentage returns; this is not the project's factor or account backtest.

| Window | Months PASS / UNKNOWN / FAIL | Low 01 | High 10 | LS | Wide LS |
|---|---:|---:|---:|---:|---:|
| 2005-2017 | 156 / 0 / 0 | 1.6280% (156/156) | 7.2172% (156/156) | 5.5892% (156/156) | 5.5892% (156/156) |
| 2018-2021 | 48 / 0 / 0 | 19.4829% (48/48) | 21.7033% (48/48) | 2.2204% (48/48) | 2.2204% (48/48) |
| 2022-2025 | 48 / 0 / 0 | -36.7065% (48/48) | 7.0084% (48/48) | 43.7149% (48/48) | 43.7149% (48/48) |
| 2005 | 12 / 0 / 0 | -20.1714% (12/12) | 12.9619% (12/12) | 33.1333% (12/12) | 33.1333% (12/12) |
| 2006 | 12 / 0 / 0 | 15.9269% (12/12) | 11.8344% (12/12) | -4.0925% (12/12) | -4.0925% (12/12) |
| 2007 | 12 / 0 / 0 | -30.0467% (12/12) | 7.5408% (12/12) | 37.5875% (12/12) | 37.5875% (12/12) |
| 2008 | 12 / 0 / 0 | -89.5928% (12/12) | -62.2859% (12/12) | 27.3069% (12/12) | 27.3069% (12/12) |
| 2009 | 12 / 0 / 0 | 140.7980% (12/12) | 13.7811% (12/12) | -127.0169% (12/12) | -127.0169% (12/12) |
| 2010 | 12 / 0 / 0 | 18.3918% (12/12) | 34.3293% (12/12) | 15.9375% (12/12) | 15.9375% (12/12) |
| 2011 | 12 / 0 / 0 | -46.1188% (12/12) | -11.3390% (12/12) | 34.7798% (12/12) | 34.7798% (12/12) |
| 2012 | 12 / 0 / 0 | 13.2084% (12/12) | 21.5158% (12/12) | 8.3074% (12/12) | 8.3074% (12/12) |
| 2013 | 12 / 0 / 0 | 33.6665% (12/12) | 45.4630% (12/12) | 11.7965% (12/12) | 11.7965% (12/12) |
| 2014 | 12 / 0 / 0 | -12.3107% (12/12) | -2.0577% (12/12) | 10.2530% (12/12) | 10.2530% (12/12) |
| 2015 | 12 / 0 / 0 | -27.6836% (12/12) | -4.7093% (12/12) | 22.9743% (12/12) | 22.9743% (12/12) |
| 2016 | 12 / 0 / 0 | 16.2120% (12/12) | 7.5007% (12/12) | -8.7114% (12/12) | -8.7114% (12/12) |
| 2017 | 12 / 0 / 0 | 8.8843% (12/12) | 19.2878% (12/12) | 10.4035% (12/12) | 10.4035% (12/12) |
| 2018 | 12 / 0 / 0 | -44.9094% (12/12) | -9.2796% (12/12) | 35.6298% (12/12) | 35.6298% (12/12) |
| 2019 | 12 / 0 / 0 | 17.1061% (12/12) | 25.6517% (12/12) | 8.5456% (12/12) | 8.5456% (12/12) |
| 2020 | 12 / 0 / 0 | 93.7520% (12/12) | 49.5093% (12/12) | -44.2427% (12/12) | -44.2427% (12/12) |
| 2021 | 12 / 0 / 0 | 11.9830% (12/12) | 20.9319% (12/12) | 8.9488% (12/12) | 8.9488% (12/12) |
| 2022 | 12 / 0 / 0 | -81.4979% (12/12) | -13.0068% (12/12) | 68.4911% (12/12) | 68.4911% (12/12) |
| 2023 | 12 / 0 / 0 | -21.1628% (12/12) | 11.1055% (12/12) | 32.2683% (12/12) | 32.2683% (12/12) |
| 2024 | 12 / 0 / 0 | -16.8815% (12/12) | 14.1548% (12/12) | 31.0364% (12/12) | 31.0364% (12/12) |
| 2025 | 12 / 0 / 0 | -27.2837% (12/12) | 15.7801% (12/12) | 43.0639% (12/12) | 43.0639% (12/12) |

Table entries are 12 times the observed monthly arithmetic mean, with observed/expected month counts. The 2022–2025 figure is an annualized arithmetic long-short spread, not an account return, and cannot be compared directly to the project's long-only cash account. Transaction and borrow costs are not supplied here: net returns are unknown. No compounding or fill model is implied. See the JSON receipt for every month, mismatches, missing inputs, sources and hashes. Both files are generated from the same publisher pipeline; agreement is not independent replication.

Reproduce offline with pandas and pyarrow pinned in `open_source_ap_portfolio_requirements.txt`: `python agent/research/high_quality_factors/open_source_ap_portfolio_reference.py`. The independent check is `python agent/research/high_quality_factors/open_source_ap_portfolio_crosscheck.py`. Inputs are hash-checked before calculation. The protocol and limitations are in [OPEN_SOURCE_AP_PORTFOLIO_PROTOCOL.md](OPEN_SOURCE_AP_PORTFOLIO_PROTOCOL.md).
