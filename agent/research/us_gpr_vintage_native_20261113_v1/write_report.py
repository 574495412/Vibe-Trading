"""Render a durable report from completed native evidence only."""
from common import HERE, read


def main():
    result = read(HERE / "results.json")
    audit = read(HERE / "native_exposure_audit.json")
    assert result["actual_successful_native_accounts"] == result["actual_initial_bench_rows"] == 6
    rows = {(a["policy"], a["cost"]): a for a in result["accounts"]}
    names = {"baseline": "原adaptive基准", "gpr_switch": "GPR风险状态仓位切换", "full_control": "同可得掩码固定预算对照"}
    table = []
    for policy, name in names.items():
        standard, stress = rows[policy, "standard"], rows[policy, "stress"]
        table.append(f"| {name} | {standard['calendar_cagr']:.2%} | {-standard['max_drawdown']:.2%} | {stress['calendar_cagr']:.2%} | {-stress['max_drawdown']:.2%} |")
    switch = rows["gpr_switch", "standard"]
    passed = switch["meets_50_25"]
    report = f'''# GPR地缘政治新闻风险：历史版本原生研究

新增原生历史版本接口，完成42个决策的输入与6个完整账户／6条真实SQLite初始bench。GPR规则标准成本扣费日历年化{switch['calendar_cagr']:.2%}、最大回撤{-switch['max_drawdown']:.2%}；本批{'达到历史目标，仍须独立验证' if passed else '未达到50%年化／25%回撤目标，保留冻结失败'}。

| 冻结规则 | 标准成本年化 | 最大回撤 | 双倍成本年化 | 最大回撤 |
|---|---:|---:|---:|---:|
{chr(10).join(table)}

同口径2023-04-03至2026-09-30、固定2022美国495股、初始USD10,000、无杠杆、整数股、原生现金结算，全部现金分红排除。股票分数、资格、42次月度执行、Top10/drop1不变。标准单边佣金30bp／最低$1加10bp滑点，压力全部加倍。原生252交易日年化与这里实际日历天数年化分开保留。两个原基准完整净值、持仓、目标逐单元精确复现。

## 来源、历史版本和规则

[Caldara和Iacoviello作者页面](https://www.matteoiacoviello.com/gpr.htm)及[历史版本目录](https://github.com/iacoviel/iacoviel.github.io/tree/51b21358186b14f4134322716e779458e1c48120/gpr_archive_files)提供Recent daily GPR。固定Git提交51b21358186b14f4134322716e779458e1c48120；完整目录715条、日度DTA版本297个，选42个版本，42次HTTP200，共64,091,112原始字节。未重试、未请求新行情／SEC／分红／公司行动。只读取原始GPRD，保留源float32数值；不把源表MA列、威胁、实际事件分项当成新因子。

GPR衡量10家报纸不利地缘政治事件及风险的新闻频率，包含威胁和实际事件；不是目标公司情绪、市场一致预期差或逐笔新闻冲击。作者每周一更新。选择完整目录中严格早于原决策时钟可用的最新具名版本；可用时点模型为版本日纽约日末加一小时，最老不超过14个日历日。文件缺失／无效不得向较老成功文件或当前序列回退。

每个版本仅用版本日期前一日结束的395个完整日历观察，避免使用版本日不完整新闻；最近30日均值严格高于此前365日均值时预算0.5，否则1.0。缺失、非有限、负GPR、非正或非整数文章数均为UNKNOWN，沿用原adaptive。零GPR是有效观察，均值相等属于非高状态。42次全已知，26高／16非高，因此同掩码对照在本窗口全部为1.0预算。

在完整42个文件、状态及条件收益前冻结[协议](protocol.json)与[下载计划](download_plan.json)。两个2022年预检版本的共同13763天中17个GPRD值不同；不是无修订数据。作者2024年日志还报告恢复2021年以来缺失文章。GitHub API曾返回限流403，原响应保留且没有API重试；作者链接的公共GitHub目录HTTP200提供提交身份。完整原生研究与小样本[来源预检](../geopolitical_vintage_probe_native_20261113_v1/README.md)分开计数。

## 原生实现与验证

本地原生`backtest.loaders.gpr_vintages`拥有DTA身份／单位／双日期／完整日历／哈希准入、版本选择和风险状态。12项测试通过；实际42版本均通过，另以原始二进制数值的Decimal算术核对16,590个源单元，并逐决策删除未来版本、扰动窗口后观察，42次过去状态精确不变。共同状态没有横截面差异，所以没有新增Registry定义或伪造factor_analysis／IC。

原生SignalEngine消费冻结预算，实际执行CreateHypothesis→GenerateBacktestConfig→ScaffoldSignalEngine→SdmRegister→backtest子进程→LinkAutopilotBacktest→SQLite初始bench读回。隔离数据库6个策略均禁用。源码归档、执行状态、配置和真实账户见[results.json](results.json)。独立只读核对{audit['exposure_decisions_checked']}个实际原生SignalEngine预算常量及{audit['target_cells_independently_checked']:,}个目标单元；最大目标差{audit['max_target_error']:.3g}、NAV残差${audit['max_nav_error']:.3g}、现金残差${audit['max_cash_error']:.3g}。支持脚本没有另建账户模拟器提供收益。

## 结论和边界

降仓降低了观察期回撤，同时损失收益；固定预算对照必须一起看，不能把减少风险暴露本身称为新闻选股alpha。规则为本地预注册研究扩展，不是作者论文的交易策略或上游官方获利策略。未按结果调整阈值、窗口、权重、符号、时滞、股票池、成本或账户期间。

文件名是作者的历史版本声明，当前Git身份和哈希不认证历史Git首次出现或用户当时收到数据的时钟。当前股票池／窗口已经多次观察，不是独立样本外。原生未知持仓事件、条件化价格来源等既有限制继续保留。

宏观／新闻覆盖还包括既有FOMC、CPI／就业发布、VIX、EPU历史版本、公司公告与财报文本；不能把那些失败算成新有效因子。贸易政策TPU目前只确认作者最新表，未确认历史版本；CPI／就业真正预期差仍缺公布前一致预期；连续公司新闻仍需当时实体映射、发布时间及去重。这些缺口没有被最新数据或模型预测替代。

[原生预算审计](native_exposure_audit.json) · [数据校验](screen_summary.json) · [测试回执](test_receipt.json) · [来源回执](source_receipts.json) · [真实bench读回](final_bench_readback.json) · [证据清单](evidence_manifest.json)
'''
    (HERE / "README.md").write_text(report)
    print("WROTE_NATIVE_GPR_REPORT", flush=True)


if __name__ == "__main__":
    main()
