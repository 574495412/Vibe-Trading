# Backtest Run Card

Generated: 2026-11-07T11:14:34.021393Z
Run directory: `/Users/chrise/GitHub/Vibe-Trading/agent/research/hk_horizon_paper_activation_20261107_v1/native_validation/runs/autopilot_623d8c559ebb`

## Backtest Summary
- codes: ['0939.HK', '0005.HK', '1299.HK', '2318.HK', '1398.HK', '0388.HK', '0011.HK', '2388.HK', '3988.HK', '3328.HK', '2628.HK', '0003.HK', '0002.HK', '1038.HK', '0006.HK', '0016.HK', '0688.HK', '1109.HK', '2007.HK', '1113.HK', '0012.HK', '1997.HK', '0017.HK', '0083.HK', '0101.HK', '0823.HK', '0700.HK', '0941.HK', '0883.HK', '1928.HK', '0267.HK', '0001.HK', '0066.HK', '0027.HK', '0762.HK', '2313.HK', '2382.HK', '0175.HK', '1177.HK', '2319.HK', '0386.HK', '0288.HK', '0669.HK', '1093.HK', '0151.HK', '0857.HK', '2018.HK', '1044.HK', '0019.HK', '1088.HK', '2800.HK', '9618.HK', '3690.HK']
- start_date: 2020-12-31
- end_date: 2026-09-30
- interval: 1D
- initial_cash: 100000
- source: local

## Reproducibility
- config_hash: `8d512aa0cbede9c937287dfa76f70abbfc90bcd5cff5ffc67d107cfcf614a6a5`
- strategy_hash: `80c82d5cb98002e735858cee630bde22036e4a2d01b43183b5d7153a3e9a6f7e`

## Model provenance
- config.json: Unknown
- code/signal_engine.py: Unknown
- Training cutoff: Unknown

## Data Sources
- local

## Metrics
- final_value: 135656.7728000001
- total_return: 0.356567728000001
- annual_return: 0.0559342211989573
- max_drawdown: -0.06409266149046614
- sharpe: 0.9500494090839745
- calmar: 0.8727
- sortino: 1.3792
- win_rate: 0.7333333333333333
- profit_loss_ratio: 0.9343
- profit_factor: 2.5693
- max_consecutive_loss: 2
- avg_holding_days: 90.7
- trade_count: 30
- benchmark_return: 0.099011
- excess_return: 0.257556
- information_ratio: 0.1209
- tracking_error: 0.166074
- benchmark_beta: 0.1868
- avg_turnover: 0.002858
- total_turnover: 4.035663
- unfilled_plan_rejections: 71
- rebalance_bars_executed: 23
- target_change_count: 21
- rebalance_executed_bars: 1
- rebalance_executed_fills: 1
- rebalance_realized_turnover: 0.012858055152809194
- rebalance_turnover_mean: 0.48
- rebalance_turnover_max: 0.8
- position_adjustment: rebalance
- rebalance_tolerance: 0.0
- dropped_target_adjustment_count: 0
- risk_xray_hhi: 0.13978030421351728
- risk_xray_effective_n: 7.154083728938517
- risk_xray_annualized_vol: 0.16728146266588412
- risk_xray_max_drawdown: -0.26862240942446103
- risk_xray_avg_invested: 0.2643496466613497

## Structured metrics

Non-scalar metrics, which the `metrics` block cannot hold - carried so they can be inspected by key instead of only as a flattened count.

- unfilled_plan_rejections_by_symbol: {"0001.HK": {"zero_size": 1}, "0002.HK": {"zero_size": 11}, "0005.HK": {"zero_size": 10}, "0006.HK": {"zero_size": 12}, "0012.HK": {"zero_size": 1}, "0016.HK": {"zero_size": 3}, "0019.HK": {"zero_size": 2}, "0066.HK": {"zero_size": 4}, "0083.HK": {"zero_size": 1}, "0101.HK": {"zero_size": 1}, "0388.HK": {"zero_size": 2}, "0941.HK": {"zero_size": 14}, "1038.HK": {"zero_size": 5}, "1044.HK": {"zero_size": 1}, "1113.HK": {"zero_size": 1}, "2318.HK": {"zero_size": 1}, "2388.HK": {"zero_size": 1}}
- rebalance_mask: ["2021-01-04", "2021-04-08", "2021-07-09", "2021-10-08", "2022-01-10", "2022-04-13", "2022-07-19", "2022-10-18", "2023-01-18", "2023-04-25", "2023-07-27", "2023-10-30", "2024-01-30", "2024-05-06", "2024-08-06", "2024-11-07", "2025-02-12", "2025-05-19", "2025-08-15", "2025-11-17", "2026-02-20", "2026-05-27", "2026-08-26"]
- by_symbol: {"0003.HK": {"avg_pnl": -521.44, "count": 3, "total_pnl": -1564.31, "win_rate": 0.6667}, "0011.HK": {"avg_pnl": 730.26, "count": 2, "total_pnl": 1460.52, "win_rate": 1.0}, "0066.HK": {"avg_pnl": -3057.57, "count": 1, "total_pnl": -3057.57, "win_rate": 0.0}, "0267.HK": {"avg_pnl": -1128.03, "count": 1, "total_pnl": -1128.03, "win_rate": 0.0}, "0288.HK": {"avg_pnl": -2757.92, "count": 1, "total_pnl": -2757.92, "win_rate": 0.0}, "0386.HK": {"avg_pnl": 4363.2, "count": 1, "total_pnl": 4363.2, "win_rate": 1.0}, "0669.HK": {"avg_pnl": 2075.48, "count": 1, "total_pnl": 2075.48, "win_rate": 1.0}, "0762.HK": {"avg_pnl": 934.99, "count": 2, "total_pnl": 1869.98, "win_rate": 0.5}, "0883.HK": {"avg_pnl": 1876.98, "count": 1, "total_pnl": 1876.98, "win_rate": 1.0}, "0939.HK": {"avg_pnl": 1352.52, "count": 3, "total_pnl": 4057.56, "win_rate": 1.0}, "1044.HK": {"avg_pnl": -3285.98, "count": 1, "total_pnl": -3285.98, "win_rate": 0.0}, "1398.HK": {"avg_pnl": 1171.54, "count": 3, "total_pnl": 3514.61, "win_rate": 0.6667}, "2388.HK": {"avg_pnl": 2782.88, "count": 4, "total_pnl": 11131.53, "win_rate": 0.75}, "3328.HK": {"avg_pnl": 2149.89, "count": 1, "total_pnl": 2149.89, "win_rate": 1.0}, "3988.HK": {"avg_pnl": 1610.14, "count": 5, "total_pnl": 8050.69, "win_rate": 1.0}}
- by_exit_reason: {"signal": {"count": 30, "total_pnl": 28756.62}}
- dropped_target_adjustments: []

## Validation
- Not present.

## Warnings
- Unrecognized config keys were silently ignored: 'artifact_id'; 'bench_type'; 'hk_corporate_actions'; 'hk_settlement_dates' (did you mean 'hk_settlement', or 'vn_settlement_bars'?); 'hk_unknown_cash_claim_value' (did you mean 'hk_bonus_claim_value'?). The run proceeded on defaults for anything they were meant to set.
- No strategy model provenance was recorded for config.json; writer identity is unknown.
- No strategy model provenance was recorded for code/signal_engine.py; writer identity is unknown.
- Training cutoff for unknown model is unknown; assume results may reflect what the model remembers.

## Execution records
- backtest (ok): 2026-11-07T11:14:30.925395Z → 2026-11-07T11:14:34.021026Z; args sha256 `ad78661ad9441e971eb01a1045f89bdbdceb73c291eb081863a84b7d7b82b086`, result sha256 `732661509bc4e2bb3595fd16f7d97cc3440d19b1485a110a4b0b321412d2b4b1`

## Metric evidence
- final_value: `artifacts/metrics.csv`, column `final_value`, data row 1, sha256 `fbf35baef0c31b9e86ca8cae879395c99950a70abd83a25cd6d0f2e28d292978`
- total_return: `artifacts/metrics.csv`, column `total_return`, data row 1, sha256 `fbf35baef0c31b9e86ca8cae879395c99950a70abd83a25cd6d0f2e28d292978`
- annual_return: `artifacts/metrics.csv`, column `annual_return`, data row 1, sha256 `fbf35baef0c31b9e86ca8cae879395c99950a70abd83a25cd6d0f2e28d292978`
- max_drawdown: `artifacts/metrics.csv`, column `max_drawdown`, data row 1, sha256 `fbf35baef0c31b9e86ca8cae879395c99950a70abd83a25cd6d0f2e28d292978`
- sharpe: `artifacts/metrics.csv`, column `sharpe`, data row 1, sha256 `fbf35baef0c31b9e86ca8cae879395c99950a70abd83a25cd6d0f2e28d292978`
- calmar: `artifacts/metrics.csv`, column `calmar`, data row 1, sha256 `fbf35baef0c31b9e86ca8cae879395c99950a70abd83a25cd6d0f2e28d292978`
- sortino: `artifacts/metrics.csv`, column `sortino`, data row 1, sha256 `fbf35baef0c31b9e86ca8cae879395c99950a70abd83a25cd6d0f2e28d292978`
- win_rate: `artifacts/metrics.csv`, column `win_rate`, data row 1, sha256 `fbf35baef0c31b9e86ca8cae879395c99950a70abd83a25cd6d0f2e28d292978`
- profit_loss_ratio: `artifacts/metrics.csv`, column `profit_loss_ratio`, data row 1, sha256 `fbf35baef0c31b9e86ca8cae879395c99950a70abd83a25cd6d0f2e28d292978`
- profit_factor: `artifacts/metrics.csv`, column `profit_factor`, data row 1, sha256 `fbf35baef0c31b9e86ca8cae879395c99950a70abd83a25cd6d0f2e28d292978`
- max_consecutive_loss: `artifacts/metrics.csv`, column `max_consecutive_loss`, data row 1, sha256 `fbf35baef0c31b9e86ca8cae879395c99950a70abd83a25cd6d0f2e28d292978`
- avg_holding_days: `artifacts/metrics.csv`, column `avg_holding_days`, data row 1, sha256 `fbf35baef0c31b9e86ca8cae879395c99950a70abd83a25cd6d0f2e28d292978`
- trade_count: `artifacts/metrics.csv`, column `trade_count`, data row 1, sha256 `fbf35baef0c31b9e86ca8cae879395c99950a70abd83a25cd6d0f2e28d292978`
- benchmark_return: `artifacts/metrics.csv`, column `benchmark_return`, data row 1, sha256 `fbf35baef0c31b9e86ca8cae879395c99950a70abd83a25cd6d0f2e28d292978`
- excess_return: `artifacts/metrics.csv`, column `excess_return`, data row 1, sha256 `fbf35baef0c31b9e86ca8cae879395c99950a70abd83a25cd6d0f2e28d292978`
- information_ratio: `artifacts/metrics.csv`, column `information_ratio`, data row 1, sha256 `fbf35baef0c31b9e86ca8cae879395c99950a70abd83a25cd6d0f2e28d292978`
- tracking_error: `artifacts/metrics.csv`, column `tracking_error`, data row 1, sha256 `fbf35baef0c31b9e86ca8cae879395c99950a70abd83a25cd6d0f2e28d292978`
- benchmark_beta: `artifacts/metrics.csv`, column `benchmark_beta`, data row 1, sha256 `fbf35baef0c31b9e86ca8cae879395c99950a70abd83a25cd6d0f2e28d292978`
- avg_turnover: `artifacts/metrics.csv`, column `avg_turnover`, data row 1, sha256 `fbf35baef0c31b9e86ca8cae879395c99950a70abd83a25cd6d0f2e28d292978`
- total_turnover: `artifacts/metrics.csv`, column `total_turnover`, data row 1, sha256 `fbf35baef0c31b9e86ca8cae879395c99950a70abd83a25cd6d0f2e28d292978`
- unfilled_plan_rejections: `artifacts/metrics.csv`, column `unfilled_plan_rejections`, data row 1, sha256 `fbf35baef0c31b9e86ca8cae879395c99950a70abd83a25cd6d0f2e28d292978`
- rebalance_bars_executed: `artifacts/metrics.csv`, column `rebalance_bars_executed`, data row 1, sha256 `fbf35baef0c31b9e86ca8cae879395c99950a70abd83a25cd6d0f2e28d292978`
- target_change_count: `artifacts/metrics.csv`, column `target_change_count`, data row 1, sha256 `fbf35baef0c31b9e86ca8cae879395c99950a70abd83a25cd6d0f2e28d292978`
- rebalance_executed_bars: `artifacts/metrics.csv`, column `rebalance_executed_bars`, data row 1, sha256 `fbf35baef0c31b9e86ca8cae879395c99950a70abd83a25cd6d0f2e28d292978`
- rebalance_executed_fills: `artifacts/metrics.csv`, column `rebalance_executed_fills`, data row 1, sha256 `fbf35baef0c31b9e86ca8cae879395c99950a70abd83a25cd6d0f2e28d292978`
- rebalance_realized_turnover: `artifacts/metrics.csv`, column `rebalance_realized_turnover`, data row 1, sha256 `fbf35baef0c31b9e86ca8cae879395c99950a70abd83a25cd6d0f2e28d292978`
- rebalance_turnover_mean: `artifacts/metrics.csv`, column `rebalance_turnover_mean`, data row 1, sha256 `fbf35baef0c31b9e86ca8cae879395c99950a70abd83a25cd6d0f2e28d292978`
- rebalance_turnover_max: `artifacts/metrics.csv`, column `rebalance_turnover_max`, data row 1, sha256 `fbf35baef0c31b9e86ca8cae879395c99950a70abd83a25cd6d0f2e28d292978`
- position_adjustment: `artifacts/metrics.csv`, column `position_adjustment`, data row 1, sha256 `fbf35baef0c31b9e86ca8cae879395c99950a70abd83a25cd6d0f2e28d292978`
- rebalance_tolerance: `artifacts/metrics.csv`, column `rebalance_tolerance`, data row 1, sha256 `fbf35baef0c31b9e86ca8cae879395c99950a70abd83a25cd6d0f2e28d292978`
- dropped_target_adjustment_count: `artifacts/metrics.csv`, column `dropped_target_adjustment_count`, data row 1, sha256 `fbf35baef0c31b9e86ca8cae879395c99950a70abd83a25cd6d0f2e28d292978`
- risk_xray_hhi: `artifacts/metrics.csv`, column `risk_xray_hhi`, data row 1, sha256 `fbf35baef0c31b9e86ca8cae879395c99950a70abd83a25cd6d0f2e28d292978`
- risk_xray_effective_n: `artifacts/metrics.csv`, column `risk_xray_effective_n`, data row 1, sha256 `fbf35baef0c31b9e86ca8cae879395c99950a70abd83a25cd6d0f2e28d292978`
- risk_xray_annualized_vol: `artifacts/metrics.csv`, column `risk_xray_annualized_vol`, data row 1, sha256 `fbf35baef0c31b9e86ca8cae879395c99950a70abd83a25cd6d0f2e28d292978`
- risk_xray_max_drawdown: `artifacts/metrics.csv`, column `risk_xray_max_drawdown`, data row 1, sha256 `fbf35baef0c31b9e86ca8cae879395c99950a70abd83a25cd6d0f2e28d292978`
- risk_xray_avg_invested: `artifacts/metrics.csv`, column `risk_xray_avg_invested`, data row 1, sha256 `fbf35baef0c31b9e86ca8cae879395c99950a70abd83a25cd6d0f2e28d292978`

## Artifacts
- `artifacts/bonus_claim_journal.json` (2 bytes, sha256 `4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945`)
- `artifacts/bonus_claims.json` (2 bytes, sha256 `4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945`)
- `artifacts/capacity_decisions.json` (17217 bytes, sha256 `1a9f9eb0cd0221ecb786be2abf4c6276ffc9eeff8eab065c2ff183fb520115aa`)
- `artifacts/cash_account_journal.json` (231937 bytes, sha256 `fa9a9aa9097252ce373400fdfd5be8a65dcb7d45417c931764c039dd2c3e8d87`)
- `artifacts/cash_receivables.json` (5254 bytes, sha256 `8d3ea743291fb087e315914dfb6de4c951f5d9a480045ca9f73f868d9bcaf1f7`)
- `artifacts/corporate_action_journal.json` (7642 bytes, sha256 `3f5054e8f9843729be49475c359e473030525c02b74cdf726312833e64de1b5d`)
- `artifacts/equity.csv` (153756 bytes, sha256 `d53e9cb457b7aa5c62c77b6dc888b0bc99c5775190d2d9c3c49d9ad1389047a0`)
- `artifacts/fills.jsonl` (15824 bytes, sha256 `3f7f59bd5b7e24d814b513b07fcef9d7533d7ca9f72d5bebb3c326550733ad80`)
- `artifacts/metrics.csv` (1382 bytes, sha256 `fbf35baef0c31b9e86ca8cae879395c99950a70abd83a25cd6d0f2e28d292978`)
- `artifacts/ohlcv_0001.HK.csv` (233214 bytes, sha256 `395f8cd5ce7816ea11f76961fdce06c47626e35c495d43aceac685c9a6a23622`)
- `artifacts/ohlcv_0002.HK.csv` (230803 bytes, sha256 `83244b3896560b825f7bf91117d2924c7edb84ab1d429f6d2af6249a0bd0ea71`)
- `artifacts/ohlcv_0003.HK.csv` (230760 bytes, sha256 `b11d6ee10ed8c4eb13a53d7262738b669313999e6b7578795abcfa1ee9860e08`)
- `artifacts/ohlcv_0005.HK.csv` (233296 bytes, sha256 `345db92efb3a7d5ed6c8391ebcd3769e49cafa405f1e1fd0a9da53e54ad96554`)
- `artifacts/ohlcv_0006.HK.csv` (230995 bytes, sha256 `d31725f69006cd5cd3bca163880e39c88fafe7888d0768b6eaff27236a513f91`)
- `artifacts/ohlcv_0011.HK.csv` (204096 bytes, sha256 `ad8e57f220f2bc20f671e59223e4ac9188ecb5e3a2d0c383f23799e775e63897`)
- `artifacts/ohlcv_0012.HK.csv` (231156 bytes, sha256 `05b5dba45c9886ca0d4e357fb8431628cc8f660e56be701a460a1f407380bab5`)
- `artifacts/ohlcv_0016.HK.csv` (233845 bytes, sha256 `46d5a6c418a8550b363c63d4c7f23a38b6ae0e7eaef517777f12f556e677cbe0`)
- `artifacts/ohlcv_0017.HK.csv` (223302 bytes, sha256 `f6dd1ea91a367e631b09b3d6c08e7edb67c011274ebe2bce40197495f69aa6ec`)
- `artifacts/ohlcv_0019.HK.csv` (230328 bytes, sha256 `d443e13c271b2bcf2dcb1cb7bf092f237cbbaa192c07818b3ef969fa7ef95eb6`)
- `artifacts/ohlcv_0027.HK.csv` (232442 bytes, sha256 `2aa641248c5e0fee0bb5160b5163ff35beaf7c59faf7e642b435c6175ae39ef3`)
- `artifacts/ohlcv_0066.HK.csv` (232614 bytes, sha256 `bcae534bf0a93d81e7f83e0efe590015b7302511153a33d78b9ce481bbb0d5eb`)
- `artifacts/ohlcv_0083.HK.csv` (232993 bytes, sha256 `c72872b1518c49b355d1ec9807a26c919d7cddf37d14a1e649ca4af9c0a51399`)
- `artifacts/ohlcv_0101.HK.csv` (230960 bytes, sha256 `02a9f026176daeacac33342e3e596712f6d165c5ffa1c7e9f30872151ce372d8`)
- `artifacts/ohlcv_0151.HK.csv` (229496 bytes, sha256 `c28f473bd34e8237e0059919c816eb5be61a2adafffa497301d5d5664bb28520`)
- `artifacts/ohlcv_0175.HK.csv` (232471 bytes, sha256 `b6cec2e210bce82d05ede275dd4c28d0780a406d2f7b6262f326711a18cdbae6`)
- `artifacts/ohlcv_0267.HK.csv` (231407 bytes, sha256 `0db83673602694ac498e26619ff7ed6f27efa8f2073f171a2c3287b682b645f1`)
- `artifacts/ohlcv_0288.HK.csv` (229947 bytes, sha256 `d56f900cbbb29a51c5e514a8614911418c229e5c3bf6ccdb107c07b617c61bd6`)
- `artifacts/ohlcv_0386.HK.csv` (232041 bytes, sha256 `456eef9ad9f6efa84f11896633e3d5f0a732055e538fd2858ae7f58a0c9564a7`)
- `artifacts/ohlcv_0388.HK.csv` (234213 bytes, sha256 `0c900c7846de4d89c29f6826e8112e9c1c4cc3d24c7c985fbde0ff6878f82fc4`)
- `artifacts/ohlcv_0669.HK.csv` (232988 bytes, sha256 `b417134224ff7519304890c12e9f7b56eb0e648860739988cec92b377105b655`)
- `artifacts/ohlcv_0688.HK.csv` (234441 bytes, sha256 `730d541de75a8a3a6cce06fc6b26b89d83091cdb8887387f50832fda841317b7`)
- `artifacts/ohlcv_0700.HK.csv` (235398 bytes, sha256 `60a6b4d69880d7c8188b1efe3dfef15cf88ff62648b6420c64e54d83887dd68e`)
- `artifacts/ohlcv_0762.HK.csv` (230147 bytes, sha256 `f2fc77d3d2f03d9511cce51708ee24d3d2607170b3a96cfc9ed9ee7c30d87281`)
- `artifacts/ohlcv_0823.HK.csv` (228067 bytes, sha256 `5a70554d26ac82e9d841eed43d7a8fa3275c0750c2d4f006c68b1ce96a515cf0`)
- `artifacts/ohlcv_0857.HK.csv` (230020 bytes, sha256 `5c6c6e2639d439b4c07641f824669b601934275d4b0354fc7ae7ccc48a768671`)
- `artifacts/ohlcv_0883.HK.csv` (233042 bytes, sha256 `a3904d51157c9cf3ed2b271d53c2589dc80025224b2748ea2782695cd8947e44`)
- `artifacts/ohlcv_0939.HK.csv` (232690 bytes, sha256 `7e8637ab22a92e47e33c8534920574a671d38bef1efe821c0fe9b2d339b9bbb9`)
- `artifacts/ohlcv_0941.HK.csv` (231557 bytes, sha256 `84fb2e4da599c46bf73a90506e32dd549a29ad3b80fe89f189bf763fd1b3c58f`)
- `artifacts/ohlcv_1038.HK.csv` (232512 bytes, sha256 `24da79e50b40310d9dc64755667836e1d332a6e133b2c47bbcb40a69e8d66cd0`)
- `artifacts/ohlcv_1044.HK.csv` (232368 bytes, sha256 `a13b03b2a3b66bb278800e157d8defaabf34e1fb4c29a856ea5d3a0030cf8736`)
- `artifacts/ohlcv_1088.HK.csv` (232741 bytes, sha256 `ad50b46178362edd807d4d8a88fe376338859178998f25d3c8a45b5aec4a4271`)
- `artifacts/ohlcv_1093.HK.csv` (230782 bytes, sha256 `0cc580a145db118d66efd6141569715c257bf38fcfe27094cb917ab46bfde462`)
- `artifacts/ohlcv_1109.HK.csv` (233344 bytes, sha256 `d01153b75e3f709f5f3b17ffbabe965b61cd9c7d18c561bdd400e63dfce4ba9b`)
- `artifacts/ohlcv_1113.HK.csv` (232975 bytes, sha256 `09fee71df42f7969296d81475f88c8e12774d7f84da5977f53569e94cd49c17b`)
- `artifacts/ohlcv_1177.HK.csv` (229789 bytes, sha256 `8c295b4fa449a1fbb4ec6cde411c6513f9ff42ee94bdeb5a7f0745ef526371a2`)
- `artifacts/ohlcv_1299.HK.csv` (232974 bytes, sha256 `1467bb152178e161fb1efeb1213fbcecd8becefa23318abb90654286a656a8cd`)
- `artifacts/ohlcv_1398.HK.csv` (232876 bytes, sha256 `9eb97f4f383de505c62470de852a149c08b752e69a3bbb2bc0c8d47c48d2bd53`)
- `artifacts/ohlcv_1928.HK.csv` (234195 bytes, sha256 `1f5e7975c0e808a33a72f815a03e863eeafab7a476548fbbf2aaa65ccb626c35`)
- `artifacts/ohlcv_1997.HK.csv` (232339 bytes, sha256 `c27fb4cf2ba5cc04b4de9ac01b6684b80cf938b9a7ecb5051ef5ee45d548a167`)
- `artifacts/ohlcv_2007.HK.csv` (178684 bytes, sha256 `25f72cbc7f8a104e56193c802568d36e1a5fd392986b145b8f1884c67cef50af`)
- `artifacts/ohlcv_2018.HK.csv` (231778 bytes, sha256 `b37d8456e5e60bc8bc1d184c501d38c53b6e8babcb942edba6c73ef7d65b65b1`)
- `artifacts/ohlcv_2313.HK.csv` (232567 bytes, sha256 `19446b455e81cb55978fd3d3d00caf9b2867bf1fc82f31ac4b7c43f6b8ec39d3`)
- `artifacts/ohlcv_2318.HK.csv` (232992 bytes, sha256 `7aec23aa8cc02bb3cd12d84556e4c6697dfb5421f4a78bf132e7b286e024fa14`)
- `artifacts/ohlcv_2319.HK.csv` (233838 bytes, sha256 `18881f9f014817e9fde7384286202a0835e10ffe93cf05147ae31b9501dda0a3`)
- `artifacts/ohlcv_2382.HK.csv` (232918 bytes, sha256 `0cea084bea493918cb0a90f3519966ae448bcad84ed294bf9c8c8f55b8838db7`)
- `artifacts/ohlcv_2388.HK.csv` (234137 bytes, sha256 `7e4b8cdfba8520a72354c1a0e7203a2a8a6faeb75a2ba40f91ac32afe79eaa86`)
- `artifacts/ohlcv_2628.HK.csv` (233858 bytes, sha256 `f0ae8aaf2752ee8df4f991d8597250ce8b9bb8647a2c50fcbcc7fd0dcb852eec`)
- `artifacts/ohlcv_2800.HK.csv` (150406 bytes, sha256 `45bafc2b08a9b72fb70ebabfdc37d0f580b77faad9e995c2d0e322591914e82b`)
- `artifacts/ohlcv_3328.HK.csv` (231017 bytes, sha256 `c208adb1b65e20df93a908a80f8af56863c49e8b4583a9810d88a8158075417d`)
- `artifacts/ohlcv_3690.HK.csv` (199242 bytes, sha256 `f9a11f3dc8e0dcdf98946e4eba5b6f57dabe32edad0bc77f908bf19cadd035b8`)
- `artifacts/ohlcv_3988.HK.csv` (231130 bytes, sha256 `4f6df61ea5db814f4bfa2d8ad07dece39f95215430dfa2ce2d1258aa7d998846`)
- `artifacts/ohlcv_9618.HK.csv` (199692 bytes, sha256 `69701416a27e5ab8b1350be8b9680093e03e999c9896beda2cd299fc6a95159b`)
- `artifacts/positions.csv` (358942 bytes, sha256 `f9e54e8c41b22a6b5cd938ccc487f150575e587378e3c05b1820a3422d1ab276`)
- `artifacts/rebalance_notes.json` (24781 bytes, sha256 `d196e6102fbb683f12e00caf381b5aad647e7df4d4522cf3996246663103cf58`)
- `artifacts/rebalance_notes.md` (6192 bytes, sha256 `e0780aa8e10e903f21c6b5771b454c97c8ffcf9d16221c2b54618717de206631`)
- `artifacts/risk_xray.json` (2046 bytes, sha256 `87713d7af71929b031ac35164609a84d84d3dbff3f3e1ef0192fe0d830dae8a8`)
- `artifacts/risk_xray.md` (407 bytes, sha256 `7e36b5d5f47e4eda910435666ac0b346ac9b633d35be14fc9ac068524516e00a`)
- `artifacts/suspension_journal.json` (2 bytes, sha256 `4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945`)
- `artifacts/target_positions.csv` (322370 bytes, sha256 `f8f103f0db6878de4af0755a0518650f10ef65c90d9995995bc62a3a4ae6e0d7`)
- `artifacts/trades.csv` (4338 bytes, sha256 `47872b7ab39cb1c9e85bf19a5f65748f7be234abafe088d8b651262139d63d6f`)
- `code/signal_engine.py` (1697 bytes, sha256 `80c82d5cb98002e735858cee630bde22036e4a2d01b43183b5d7153a3e9a6f7e`)
- `config.json` (303619 bytes, sha256 `8d512aa0cbede9c937287dfa76f70abbfc90bcd5cff5ffc67d107cfcf614a6a5`)
