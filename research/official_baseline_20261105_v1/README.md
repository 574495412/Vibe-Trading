# 官方基线接入与工程环境

本轮完成工程内环境、官方研究工具链接入，以及BTC/ETH既有三种规则的官方引擎回测。
固定上游 `HKUDS/Vibe-Trading` 提交 `bff6e7625fd479d78db81aa5fbf4f317f6bef416`，
从Git对象导出源码，不使用工作区修改后的引擎。不升级或替换正在使用的旧研究账户。

## 已完成的路径

`CreateHypothesisTool → GenerateBacktestConfigTool → ScaffoldSignalEngineTool → SdmRegisterTool
→ backtest.runner.main → 官方RunStateStore/SDM bench → LinkAutopilotBacktestTool`。

本地代码只负责加载器配置路径、信号接口适配和独立核验。全部账户、交易、费用、
净值、指标及运行卡片由封存的官方引擎产生。官方SDM保持研究登记状态，未设为approved。

正式结果是 `results_v2/`。三个账户各669日，2025-01-01—2026-10-31，初始1000 USDT；
95次固定周一形成／周三执行。每边手续费20bp、不利滑点6bp，1倍多头、零资金费。

| 既有规则 | 官方模型累计收益 | 官方最大日回撤 | 旧模型累计收益 |
|---|---:|---:|---:|
| BTC/ETH 28日趋势 | 40.08% | 33.26% | 40.26% |
| 同目标总仓位等权 | 39.40% | 31.96% | 39.56% |
| 固定80%等权 | -16.63% | 51.20% | -16.68% |

旧模型列用于定位迁移差异，不是同账户排名。趋势相对同仓位对照仍只有约0.68个百分点
累计领先，不能视作新的稳定超额证明。所有历史已经查看，不能称独立样本外。

## 发现并处理的官方配置边界

1. 官方 `W-WED` 实际使用周分组首日；改用显式95个周三日期。原始95次决策全部逐项核对。
2. `source=local` 会给24/7行情采用252日年化。保留第一版 `results_v1/`，正式第二版用官方
   `source=auto` 加强制 `local:BTCUSDT`／`local:ETHUSDT` 前缀，数据仍只来自本地，年化正确为365。
   两版每日净值相同；没有修改官方年化函数或择优选择经济结果。
3. 官方runner对 `artifact_id/bench_type` 提示不参与引擎计算；它们用于官方SDM登记。
   官方模型作者/训练截止未知警告保留，不伪造模型训练信息。

## 不等价的执行条件

- 相同信号与周三开盘日期；官方按执行日开盘净值/价格计算数量，旧模型按周日收盘冻结数量。
- 官方数量保留6位小数；旧模型使用不同币种步长、5 USDT最低名义额及前日成交量0.1%容量。
- 官方期末强制平仓并扣费/滑点；旧模型保留持仓并另列退出手续费准备。
- 官方CryptoEngine面向永续，这里以1倍多头、零资金费作为现货行情研究代理；没有认证现货交易所规则。
- 官方内置等权价格参考不是完整含成本账户，对照应看实际运行的另外两个账户。

## 环境与复现

工程根目录 `.venv` 使用Python 3.11，官方完整依赖按根目录 `requirements-lock.txt` 哈希安装，
工程editable安装，另有开发工具、`exchange_calendars==4.13.2` 和 `pyarrow==26.0.0`。
`environment.json` 与 `environment-resolved.txt` 保存实际版本。这里未沿用旧研究环境
额外指定的pydantic版本，而是遵守官方运行锁；既有31项研究检查已在本环境通过。

```sh
bash scripts/setup-research-env.sh
.venv/bin/python research/official_baseline_20261105_v1/run.py --output research/official_baseline_20261105_v1/reproduction_001
.venv/bin/python research/official_baseline_20261105_v1/verify.py --output research/official_baseline_20261105_v1/reproduction_001
```

输出目录必须不存在；复跑不覆盖已封存结果。运行不需要LLM、行情网络或交易凭据。
进程禁止网络连接，三个官方存储目录均隔离在该结果目录内。

验证入口：`results_v2/execution.json`、`results_v2/comparison_review.json`、
`results_v2/source_receipt.json`、各账户 `workflow_receipts.json` 与 `artifacts/`。
独立验证器只使用原始CSV与成交记录，以Decimal现金/持仓核算复原442笔成交、2007日净值，
最大差异低于 `9e-13 USDT`。官方工作流与信号检查93项、既有研究检查31项均通过。
最终工程验收见 `acceptance.json`；它记录工程接入成功，不改变任何策略晋级状态。
已有113份受保护代码、政策和事件前缀未变，动态观察器允许正常追加事件。

美股、港股和ETF尚不具备与旧完整现金账户等价的官方执行契约，继续保留其原证据和缺口。
本轮完成的是官方基线与环境接入，没有完成全市场执行等价迁移或盈利晋级。
