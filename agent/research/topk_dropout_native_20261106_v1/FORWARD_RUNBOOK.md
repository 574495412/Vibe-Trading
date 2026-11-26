# 财报申报反应组合的隔离模拟入口

组合账户和 12–1 对照共用隔离的原生 SQLite 账本，各以 10,000 模拟美元起账。两边沿用已验收的现金、费用、持股及更换规则。交易和结算时钟分别受交易所日历与结算日期约束。按现有日历，首个信号在美东 2026-11-30 收盘后生成，2026-12-01 开盘进入模拟撮合。

## 数据到决策

从仓库根目录运行以下命令。每次捕获使用新批次。原始响应、HTTP 结果、真实取得时点和 SHA-256 均保留；同日补抓可用 `--resume-from` 指定原批次。收到的原始报价是候选输入，须核对价格单位、证券身份、分红与公司行动后才能构建账户数据。

```sh
d=agent/research/topk_dropout_native_20261106_v1
.venv/bin/python "$d/capture_forward_sources.py" --through 2026-11-30 --batch forward_20261130
r="$d/runtime/forward_20261130"
.venv/bin/python "$d/preflight_forward_sources.py" --through 2026-11-30 --capture-dir "$r" --output "$r/readiness.json"
.venv/bin/python "$d/review_forward_gaps.py" "$r/readiness.json" "$r/gap_review.json" --check-archive
.venv/bin/python "$d/prepare_forward_signals.py" "$r/gap_review.json" "$r/signals"
```

原生 Registry 从同一日期和资格掩码生成两组分数。开盘后才收到的月末输入只能用于回放。按发行人、证券和生效日复核公司行动。普通分红保留其应收及公布支付日，未知到账日的应收不能用于买入。价格调整比例不能替代真实分派比例。到账日、分派条款或证券身份资料不足时保留待审记录。

`capture_forward_material.py` 取得待审 SEC 原件，范围包括并购、普通股权利变更、转板或终止线索。核查原件里的证券类别和条款，填写有原件散列的 `material_review.json`。对分红先用 Nasdaq 历史，再用 `--nasdaq-review` 补查仍缺的记录。公布支付日为模拟结算输入，实际托管到账另核验。

```sh
.venv/bin/python "$d/capture_forward_material.py" --inventory "$r/readiness.json" --output "$r/material"
.venv/bin/python "$d/audit_forward_dividends.py" --inventory "$r/readiness.json" --output "$r/dividends_nasdaq"
.venv/bin/python "$d/audit_forward_dividends.py" --inventory "$r/readiness.json" \
  --nasdaq-review "$r/dividends_nasdaq/review.json" --output "$r/dividends_checked"
.venv/bin/python "$d/compile_forward_actions.py" --inventory "$r/readiness.json" \
  --material "$r/material/material_review.json" --dividends "$r/dividends_checked/review.json" \
  --output "$r/actions.json"
```

`actions.json` 提供审核覆盖日、原始采集回执散列、审核时点、源文件散列、原生账户事件及未解决清单。当期间有新增交割证券时，`delivery_bars` 指向已审的原始单位报价。现有结算日期文件覆盖至 2026 年底，之后按实际 DTC 公告续接。

```sh
.venv/bin/python "$d/assemble_forward_bundle.py" --stage decision \
  --bars "$r/signals" --signal "$r/signals" --actions "$r/actions.json" \
  --settlement "$d/runtime/forward_settlement_2026_v2/settlement.json" --output "$r/decision_bundle"
.venv/bin/python "$d/forward_paper.py" seal --bundle "$r/decision_bundle" --session 2026-11-30
```

目标封存要求美东月末收盘已过且下一交易日尚未开盘。后续每月先把账本推进至信号日收盘并核对持仓，再封存当月目标。历史演练使用独立账本与回放时钟。

## 已完成交易日撮合

执行日收盘后另抓数据，走同一预检及公司行动审核。对执行日的输入调用 `prepare_forward_signals.py --bars-only`。使用已封存的各月信号快照，以及执行日的新报价和新审核回执组装执行包。

接续已有快照时，给 `prepare_forward_signals.py` 加 `--previous 旧快照目录`，给 `compile_forward_actions.py` 加 `--previous 旧动作回执`。原始 OHLCV 必须与旧快照完全一致。复权值仅接受百万分之一以内的相对舍入差异，保留旧数值并从最后重叠点续接。公司行动继续沿用原经济条款和源文件，资料更新可新增源文件。改变历史条款或原始行情时暂停推进以供审核。

```sh
e="$d/runtime/forward_20261201"
.venv/bin/python "$d/assemble_forward_bundle.py" --stage execution \
  --bars "$e/bars" --signal "$r/signals" --actions "$e/actions.json" \
  --settlement "$d/runtime/forward_settlement_2026_v2/settlement.json" --output "$e/execution_bundle"
.venv/bin/python "$d/forward_paper.py" advance --bundle "$e/execution_bundle" --session 2026-12-01
```

原生引擎按次日开盘、冻结成本与已结算现金生成整股成交，使用日收盘估值。封存日期之前的本地行情、资格、分数、事件和结算日期必须一致。当天的数据包和决策散列在首次提交前入档。如果一边成功而另一边中断，用同一包重跑；已提交的一边不重复入账。该入口目前按命令运行，实际的月末捕获和向前成交回执待后续日期验证。

两边账本均提交至同一天后，从只读 SQLite 快照验收。验收器检查版本和日期连续性、决策时钟、输入散列与封存目标，并从原始开盘和收盘行情、成交和公司行动重新对账。不发起模拟委托、不推进账本。

```sh
.venv/bin/python "$d/audit_forward_ledger.py" --bundle "$e/execution_bundle" --session 2026-12-01 \
  --output "$e/ledger_audit.json"
```

验收记录须为隔离向前范围，且两个账户首个执行日均有已核验成交，才记录首轮向前成交通过。使用历史演练账本运行相同验收命令时，显式传入其 `--ledger-root`，回执会标为历史演练。验收程序已在双月演练上核对 35 笔成交和两边合计 90 条日估值，另从副本检出改写的手续费。

向前观察自 2026-12-01 首个执行日开始，按目前的 NYSE 日历，估值覆盖至 2027-11-30 收盘。原冻结的 12 个调仓窗口保持不变，最后一次调仓后继续估值到月末。到期前只记录已完整观察的月份。最终在两个账户均核验首轮成交、12 个月账本连续对账且所有预定信号都有开盘前封存回执时，验收器另报净收益、最大日收盘回撤、成交、费用、换手金额及现金差异。2027 年的结算输入仍需随 DTC 公告补齐。

- [观察期边界核验](runtime/forward_observation_boundary_v1.json)、[NYSE 日历](https://www.nyse.com/trade/hours-calendars)

## 当前回执

- [11 月 5 日完整采集](runtime/forward_live_capture_nov05_v2/capture.json)、[报价预检](runtime/nov05_forward_bars_preflight_v1/snapshot_preflight.json)
- [10 月的原生信号桥核验](runtime/october_native_bridge_preflight_v1/verification.json)
- [历史双账户封存、逐笔对账与重启演练](runtime/forward_pair_rehearsal_v5/rehearsal.json)
- [2026 年剩余结算日期](runtime/forward_settlement_2026_v2/settlement.json)
- [公司行动原件队列](runtime/forward_live_capture_nov05_v2/material_action_sources_v2/queue.json)、[HLT 转板后两源报价核对](runtime/forward_live_capture_nov05_v2/material_action_sources_v2/HLT_identity_and_quote_review.json)

11 月 5 日批次的 75 条分红线索均有金额相符的公布支付日记录，其中 11 条来自 Nasdaq，64 条来自 Stock Analysis。26 份相关申报逐一核对，编译出 78 条起账前账户事件。QRVO 混合收购的交割和碎股现金继续保留为未知，只有该股已持有时才会阻断原生现金账户。WBD 的并购到账时点仍未知。HLT 的供应商仍标记 NYSE，Nasdaq 通告确认同一普通股转板。两源当日开盘、最高及收盘价误差小于 0.0001 美元，最低价差约 0.005 美元，成交量相差 222 股。这一批数据早于向前账户起算日。

双账户历史演练已覆盖两个调仓月。第二月先按已有仓位完成日收盘估值，然后封存新分数并次日撮合。逐笔对照整股、滑点、费用、出售应收与收盘估值，重启后推进并重跑未重复入账。该演练用历史数据及回放时钟。

- 实际 10 月与 11 月快照的接续预检保留 10,384 行重叠原始行情。44 个复权值有非零差异，最大相对差约 (6.43\times10^{-8})。两组原生输入在 10 月末的前缀散列相同。修改原始报价或放大复权偏差会被拒绝。
- 在独立回放账本注入了明确标记为虚构的调仓日分派。子股由原生账户处理并按原规则处置。开盘实际持仓可包含不参与排序的子股，合格持仓和目标须与封存结果一致。决策与执行绑定回执以原子文件操作发布，避免进程中断留下半份回执。封存计算跨过开盘时刻的测试被拒绝。

- [公司行动复核](runtime/forward_live_capture_nov05_v2/material_action_sources_v4/material_review_nov05.json)、[分红核对](runtime/forward_dividend_audit_nov05_v2/review.json)、[起账前事件合同](runtime/forward_live_capture_nov05_v2/actions_pre_inception_v2.json)
- [两个月的原生账本演练](runtime/forward_two_month_rehearsal_v2/two_month_rehearsal.json)、[Nasdaq 转板公告](https://www.nasdaqtrader.com/TraderNews.aspx?id=DTN2026-24)
- [真实行情的追加预检](runtime/rolling_native_bridge_preflight_v1/verification.json)、[虚构同日分派演练](runtime/forward_opening_distribution_fixture_v3/two_month_rehearsal.json)、[封存时钟核验](runtime/forward_opening_distribution_fixture_v3/rehearsal.json)
- [只读账本验收演练](runtime/forward_opening_distribution_fixture_v3/independent_ledger_audit_v2.json)、[手续费改写测试](runtime/audit_ledger_corruption_fixture_v1/verification.json)

用真实行情对 10 月 30 日信号和 11 月 2 日开盘做了事后原生执行预检。两边都从 469 只合格股票选出 10 个目标，原生引擎各形成 8 笔整股成交。分别从行情复核开盘价、费用、现金、持仓与 11 月 5 日收盘净值。由于原始输入在执行开盘之后取得，预检回执标记为事后技术验证，未写入向前账本。[原生执行预检](runtime/post_cutoff_native_execution_preflight_v1/verification.json)
