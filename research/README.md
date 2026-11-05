# 量化研究入口

2026-11-05起，新研究优先使用固定版本的 Vibe-Trading 官方工作流：
`Hypothesis → SDM → config/SignalEngine → official backtest → bench/link → 核验`。

工程环境已准备在根目录 `.venv`；完整官方 Python 依赖按 `requirements-lock.txt`
校验哈希安装，工程以 editable 模式安装，另有开发工具、交易日历和 Parquet 依赖。
不依赖 `/tmp` 中的旧研究环境。环境复建入口：

```sh
bash scripts/setup-research-env.sh
.venv/bin/python -m pip check
.venv/bin/vibe-trading --version
```

已完成的首条官方基线是 BTC/ETH 固定28日信号及两个既有对照：
[说明、结果与差异](official_baseline_20261105_v1/README.md)。

```sh
# 复跑基线；必须使用新的输出目录，不能覆盖封存结果。
.venv/bin/python research/official_baseline_20261105_v1/run.py \
  --output research/official_baseline_20261105_v1/reproduction_001
.venv/bin/python research/official_baseline_20261105_v1/verify.py \
  --output research/official_baseline_20261105_v1/reproduction_001
```

## 官方与本地代码边界

| 环节 | 默认实现 |
|---|---|
| 假设、策略登记、结果索引 | 官方 HypothesisRegistry、SDM、Autopilot 工具 |
| 行情加载、账户计算、成交、指标、运行卡片 | 固定提交的官方源码，不修改引擎 |
| 原规则接入 | 薄 SignalEngine 适配，仅产生信号与执行日期 |
| 独立复核 | 本地只读验证器，不产生策略成交或替代回测引擎 |

先记录官方能力缺口，再决定是否需要专用适配。不能为对齐旧收益，继续复制完整账户引擎。
已有研究目录和失败结果是封存证据，不能覆盖；新增公式/参数需要另行登记，不能继承旧资格。

## 尚未等价迁移的部分

- 美股和港股原研究中的历史结算、整手、分红支付、并购应收与官方日线模型不同。
- ETF含税分红现金账户不能用官方原始OHLC价格回测冒充总回报复现。
- 官方加密引擎用1倍多头、零资金费接收现货行情，仍只是研究代理，并非交易所现货执行认证。
- 现有七个前瞻研究账户继续原冻结规则；本次没有替换或重启。

官方基线执行完成，不等于独立样本外盈利、实盘准入或整个旧研究体系已经等价迁移。
