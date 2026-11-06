"""Report actual pooled-account results; do not splice shadow account NAVs."""

from pathlib import Path
from common import HERE, ROOT, read, save, sha


def main():
    v = read(HERE / "verification.json")
    p = read(HERE / "protocol.json")
    iv = read(HERE / "input_verification.json")
    idx = {(r["market"], r["name"], r["cost"], r["claim"]): r for r in v["accounts"]}
    winners = [k for k, x in v["decisions"].items() if x == "HISTORICAL_MODEL_THRESHOLD_PASS"]
    lines = [
        "# 多策略组合与阶段配置：原生研究",
        "",
        ("本批满足冻结历史门槛的方案：" + ",".join(winners))
        if winners
        else "本批五种新配置没有同时满足冻结的全部历史门槛，整体目标尚未达成。港股已有52周高点单策略对照在本次较短窗口四种情景均达到数值门槛，另行披露，不能冒充新配置成功。",
        "",
        f"实际执行{v['native_runs']}次原生回测：{v['complete']}个完成、{v['unknown']}个未知；真实bench为{v['bench_rows']}条。固定组合与动态配置均作为新的共同现金账户执行，不拼接旧策略收益。",
        "",
        "冻结门槛沿用上批：标准/压力成本、未知股息应收毛额/零估值四种情景，日历净CAGR均比当前组合及QQQ（美股）或2800（港股）至少高5个百分点，日收盘最大回撤均≤35%。动态方案另列相对固定等权的差值。没有IC、前向盈利或独立OOS门槛。",
        "",
        "## 同账户结果",
        "",
        "下表为未知股息应收毛额估值情景，股息未实际支付前不能用于买入。压力成本和零估值四情景均参与判断，完整账户与比较差值见verification.json。最大回撤及平均仓位取标准成本；港元与美元账户不横向排名。",
    ]
    labels = {
        "EQ": "固定三策略等权",
        "IV60": "三策略60日逆波动率",
        "MOM6": "六个月动量选前两套、等权",
        "AAA": "六个月动量选优＋逆波动率",
        "FAA": "四个月动量/波动/相关性联合排名",
        "MOM": "个股12–1动量单策略",
        "HIGH": "52周高点单策略",
        "QQQ": "QQQ",
        "2800": "2800",
    }
    for market, c in p["markets"].items():
        lines += [
            "",
            f"### {market}：本金{c['initial_cash']:,}{'USD' if market == 'US' else 'HKD'}；{c['start']}—{c['end']}",
            "",
            "| 配置 | 标准净CAGR | 压力净CAGR | 最大回撤 | 平均股票仓位 | 标准CAGR相对固定组合 |",
            "|---|---:|---:|---:|---:|---:|",
        ]
        for name in c["names"]:
            label = labels.get(name, "现有QUAL/MTUM各50%" if market == "US" else "现有十股风险动量")
            a, b = idx[(market, name, "standard", "gross")], idx[(market, name, "stress", "gross")]
            if not a["complete"] or not b["complete"]:
                lines.append(f"| {label} | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN |")
                continue
            lines.append(
                f"| {label} | {a['calendar_cagr']:.2%} | {b['calendar_cagr']:.2%} | {abs(a['max_drawdown']):.2%} | {a['average_gross']:.2%} | {100 * a['cagr_vs_fixed']:+.2f}个百分点 |"
            )
    lines += [
        "",
        "美股动量选策略等权标准成本年化26.26%，仅比固定等权25.87%高0.39个百分点，低于当前组合27.10%与QQQ28.99%；压力成本23.88%，还低于固定等权24.60%。港股AAA标准/压力年化3.88%/2.85%，高于固定等权1.36%/0.37%，但相对2800仅约2.57/2.45个百分点，未达到5个百分点门槛。",
        "",
        "港股HIGH单策略对照：标准毛额/零估值年化10.96%/9.03%，压力毛额/零估值7.67%/6.08%，相应回撤3.57%/4.93%/4.68%/5.35%。四种情景相对当前组合与2800都超过5个百分点，是该短窗口的合格历史对照。它此前2025年1月起的更长窗口在压力成本下落后2800，相关失败仍保留；本次起点由预热决定，不是为了挑选它获胜的区间。",
        "",
        "两个窗口由六个月预热决定：美股参考净值从2023年4月开始，第一笔组合交易为2023年11月；港股参考净值从2025年1月开始，第一笔为2025年8月。所有独立策略和基准都在同一新起点、同一本金重新建仓，预热不计利润。不能把这些CAGR与上批2023年4月/2025年1月起算的数字直接比较。港股有效窗口约14个月，不能据此宣称长期全市场最优。",
        "",
        "## 学习来源与冻结适配",
        "",
        "- [ReSolve原始Primer](https://investresolve.com/inc/uploads/pdf/ReSolve-Adaptive-Asset-Allocation-A-Primer.pdf)：Exhibit2为60个交易日波动率配置；Exhibit3加入六个月动量，十类资产选前五。本批使用其逆波动率和动量选优算子，三套股票策略选前两套，不声称复现原全球多资产指数收益，也没有把逆波动率称为完整协方差最小方差优化。原生read_document提取16页，方法页核对。",
        "- [Ilya Kipnis发布的FAA修正版](https://quantstrattrader.wordpress.com/2014/11/25/an-update-on-flexible-asset-allocation/)：四个月回报、波动和相关性排名，权重1/0.5/0.5；先排名后排除负动量。保留并列边界和现金余额。该文引用Keller/van Putten论文，不能冒称读取了完整原论文。本批bestN从源码默认3适配为三策略中的2，现金零利息；posted R只阅读未执行/复制，公式本地实现。",
        "- [QuantConnect HMM官方示例](https://www.quantconnect.com/docs/v2/research-environment/applying-research/hidden-markov-models)完成研究/算法示例审查，未进入本批：研究部分全样本平滑概率不能回填历史交易状态；算法部分还需审查历史截止时间及数值状态标签与波动大小的对应。没有把其示意图当作可实现的阶段切换收益。",
        "- KDA金丝雀资产和GEM也登记筛查；前者缺本批所需多资产输入，后者原作者公开页面没有完整书中规则。来源缺口保留，不根据搜索摘要编造完整策略。",
        "",
        "五种配置全部在新收益出现前冻结：固定等权；全体60日逆波动率；六个月动量前两套等权；动量前两套按60日逆波动率；FAA联合排名。它们含消融对照与相关变体，不计为五项独立alpha发现。原有策略参数未优化，未根据本批结果调整窗口、权重或阈值。",
        "",
        "美股三套组成策略是个股动量、QQQ、现有QUAL/MTUM组合；港股为52周高点、2800、现有十股风险动量。全部来自上批完成并核对的原生账户，选择用于检验上一轮提出的阶段变化假设；此前收益已经看过，没有独立样本外。",
        "",
        "## 原生实现和时间因果",
        "",
        "新增本地原生模块src/quantlib/strategy_allocation.py，由支持的SignalEngine调用。它只决定策略权重，不计算账户收益。每日参考净值是之前原生标准成本/毛额情景的虚拟账户轨迹；所有新成本情景共用相同参考轨迹。调仓日只读取截止该日的数据，之后才能产生下一开盘目标。阶段体现为历史动量排名、波动和相关性驱动的权重变化，没有事后牛熊标签。",
        "",
        "最终每只股票的目标权重等于各策略权重乘其底层目标后相加，重叠持仓先合并；再由原生现金引擎按本次本金、整股/整手、卖出结算、费用、滑点和公司行动实际成交。参考账户本金与分配到该策略的资金不同，因此参考净值不能当作新组合实际收益。三个虚拟账户的收益没有被直接加权拼接成结果。",
        "",
        "US佣金30/60bp、最低1/2美元，滑点10/20bp；HK全包研究费用50/100bp、最低15/30港元，滑点10/20bp。不借贷、现金零利息、仅使用已结算现金、月度调仓、末日有成本清仓。港股保留前日成交量0.1%阻断与显式整手约束。美股容量未认证；港股整手/股息付款历史仍是条件性数据。",
        "",
        "## 失败、未知与核验",
        "",
        "港股现有组合在部分历史区间持有现金，2025-11-28其过去60日净值波动为0。全体逆波动率分支分母无定义，四种情景原生回测失败并跳过bench。未加epsilon、未删策略、未改成事后现金回退来补救。AAA只对被选中的两套策略使用波动率，输入要求与全体逆波动率不同。",
        "",
        "原生factor_analysis要求每日至少五个对象；三条策略参考净值不足，因此八项配置特征IC诊断明确返回样本不足，没有伪造统计通过。底层选股因子沿用已经原生注册/分析的实现；本批新对象是配置策略。初次main_v1在该诊断处停止，没有账户收益；main_v2保留错误回执并按完整策略流程继续，不把IC诊断当作历史账户准入条件。",
        "",
        f"独立标量实现核对{iv['scalar_weight_cells']}个配置权重单元、{iv['daily_native_target_cells']:,}个逐日目标单元。9项测试覆盖未来数据扰动不变性、自然月动量、波动率定义、负动量留现金、缺失值与零波动输入。",
        "",
        f"实际账户另核对{v['nav_rows']:,}行净值、{v['fills']:,}笔成交及可用现金、整手、费用滑点、公司行动和调仓目标；直接读取SQLite核对{v['bench_rows']}条bench指标。收益年化用365.25/(末日−首日)，原生252交易日年化另存。Ruff和diff检查通过。",
        "",
        "原始失败和日志保留，具体技术修正见technical_notes.json。没有改写上一批证据，没有修改运行中的模拟服务，没有下单或部署。",
        "",
        "审阅：[冻结协议](protocol.json)、[来源筛查](source_catalog.json)、[输入核验](input_verification.json)、[完整账户结果](verification.json)、[生命周期](lifecycle_summary.json)、[散列清单](seal.json)。",
        "",
        "复现（冻结数据仍在本地，新batch名必须未存在）：",
        "",
        "```sh",
        ".venv/bin/python agent/research/multi_strategy_native_20261106_v1/run_native.py --batch replication_v1",
        "```",
        "",
        "verify.py固定核验main_v2；重跑不自动替换本报告。输入、来源及运行目录因体积被Git忽略，但由协议和prepared清单绑定并保留。",
    ]
    (HERE / "README.md").write_text("\n".join(lines) + "\n")
    paths = [f for f in HERE.iterdir() if f.is_file() and f.name != "seal.json"] + [
        ROOT / "agent/src/quantlib/strategy_allocation.py",
        ROOT / "agent/tests/test_strategy_allocation.py",
    ]
    for batch in ["main_v1", "main_v2"]:
        paths += [f for f in (HERE / "runtime" / batch).iterdir() if f.is_file()]
    for row in v["accounts"]:
        run = Path(row["run_dir"])
        for name in [
            "config.json",
            "research_provenance.json",
            "data_bridge.yaml",
            "code/signal_engine.py",
            "backtest_tool_receipt.json",
            "bench_readback.json",
            "artifacts/equity.csv",
            "artifacts/metrics.csv",
            "artifacts/target_positions.csv",
            "artifacts/fills.jsonl",
            "artifacts/corporate_action_journal.json",
            "artifacts/cash_account_journal.json",
            "artifacts/cash_receivables.json",
        ]:
            f = run / name
            if f.exists():
                paths.append(f)
    save(
        HERE / "seal.json",
        {
            "sha256": {str(f): sha(f) for f in sorted(set(paths))},
            "source_and_input_hashes_bound_in_protocol_and_prepared": True,
            "new_allocation_threshold_winners": winners,
            "short_window_control_threshold_winner": "HK_HIGH",
            "overall_goal_achieved": False,
            "orders_submitted": 0,
        },
    )
    print("report sealed", len(set(paths)), "modelthresholdwinners", winners)


if __name__ == "__main__":
    main()
