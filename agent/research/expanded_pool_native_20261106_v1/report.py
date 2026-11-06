"""Canonical evidence report across preserved and corrected native batches."""

from pathlib import Path
import json
import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from common import HERE, ROOT, R, read, save, sha


def main():
    names = [
        "expanded_pool_native_20261106_v1",
        "expanded_asset_mix_native_20261106_v1",
        "expanded_hk_pool_native_20261106_v1",
        "expanded_us_acm_native_20261106_v1",
    ]
    batches = {n: read(R / n / "verification.json") for n in names}
    canonical = [
        {**x, "batch": n}
        for n, v in batches.items()
        for x in v["accounts"]
        if (n == names[2] and x["market"] == "HK")
        or (n == names[3] and x["key"].startswith("US_ACM_"))
        or (n in names[:2] and x["market"] == "US" and x["name"] != "ACM")
    ]
    assert len(canonical) == 96 and len({x["key"] for x in canonical}) == 96
    idx = {(x["market"], x["name"], x["cost"], x["claim"]): x for x in canonical}
    decisions = {}
    for n, v in batches.items():
        for k, d in v["decisions"].items():
            if (k.startswith("US_") and n in names[:2] and k != "US_ACM") or n in names[2:]:
                decisions[k] = d
    assert len(decisions) == 18
    correlations = {}
    navs = {}
    annual = {}
    for market in ["US", "HK"]:
        frames = {}
        for x in canonical:
            if x["market"] == market and x["complete"] and x["cost"] == "standard" and x["claim"] == "gross":
                series = pd.read_csv(Path(x["run_dir"]) / "artifacts/equity.csv", index_col=0, parse_dates=True).equity
                frames[x["name"]] = series / (10000 if market == "US" else 100000)
        nav = pd.DataFrame(frames)
        navs[market] = nav
        returns = nav.pct_change(fill_method=None)
        returns.iloc[0] = nav.iloc[0] - 1
        corr = returns.corr()
        correlations[market] = json.loads(corr.to_json())
        nav.to_csv(HERE / (market + "_canonical_nav.csv"), index_label="date")
        corr.to_csv(HERE / (market + "_correlation.csv"), index_label="strategy")
        annual[market] = {}
        for year in sorted(set(nav.index.year)):
            days = nav.index[nav.index.year == year]
            startloc = nav.index.get_loc(days[0])
            base = nav.iloc[startloc - 1] if startloc else pd.Series(1.0, index=nav.columns)
            annual[market][str(year)] = (nav.loc[days[-1]] / base - 1).to_dict()
    summary = {
        "canonical_accounts": canonical,
        "decisions": decisions,
        "canonical_count": 96,
        "complete": sum(x["complete"] for x in canonical),
        "unknown": sum(not x["complete"] for x in canonical),
        "native_attempts": sum(v["native_runs"] for v in batches.values()),
        "actual_benches_all_versions": sum(v["bench_rows"] for v in batches.values()),
        "canonical_nav_rows": sum(x.get("equity_rows", 0) for x in canonical),
        "canonical_fills": sum(x.get("fill_count", 0) for x in canonical),
        "correlations_standard_gross_daily_native_NAV": correlations,
        "within_account_year_returns_not_fresh_accounts": annual,
        "orders_submitted": 0,
        "production_eligible": False,
        "report_inputs": {str(R / n / "verification.json"): sha(R / n / "verification.json") for n in names},
    }
    save(HERE / "canonical_results.json", summary)
    fig, axs = plt.subplots(
        2, 1, figsize=(11, 7), sharex=True, gridspec_kw={"height_ratios": [2, 1]}, layout="constrained"
    )
    for name in ["QQQ", "INCUMBENT", "GOLD", "ACM", "EQ3"]:
        s = navs["US"][name]
        axs[0].plot(s.index, s, label=name, lw=1.5)
        axs[1].plot(s.index, 100 * (s / np.maximum.accumulate(np.r_[1, s])[1:] - 1), lw=1.2)
    axs[0].set(title="Expanded pool | native cash accounts | USD 10,000", ylabel="NAV / initial capital")
    axs[0].legend(ncol=5, fontsize=9)
    axs[1].set(ylabel="Drawdown (%)", xlabel="2023-11-01 to 2026-09-30")
    for ax in axs:
        ax.grid(alpha=0.2)
    fig.savefig(HERE / "comparison.png", dpi=170)
    plt.close(fig)
    labels = {
        "REV": "短期反转（多头适配）",
        "GOLD": "黄金10月趋势",
        "BOND": "债券10月趋势",
        "ACM": "12月跨资产轮动",
        "EQ5": "五策略等权",
        "REGIME": "五策略趋势切换",
        "EQ3": "股/金/债固定等权",
        "TREND3": "股/金/债各自趋势",
        "SWITCH3": "股票趋势＋防守切换",
        "MOM": "原个股动量",
        "HIGH": "原52周高点",
        "INCUMBENT": "当前组合",
        "QQQ": "QQQ",
        "2800": "2800",
    }
    lines = [
        "# 扩大策略池：原生研究结果",
        "",
        "**新增方案尚未达到目标。** 新增短期反转、黄金趋势、债券趋势和跨资产轮动，并比较五策略组合及ETF等权/阶段切换。没有把黄金和债券两个同类趋势袖套宣称为两项独立alpha发现。",
        "",
        f"共执行 {summary['native_attempts']} 次原生账户回测，保留 {summary['actual_benches_all_versions']} 条实际bench。校正输入后采用96个同口径场景：{summary['complete']}个完整、{summary['unknown']}个UNKNOWN。没有订单或部署。",
        "",
        "历史门槛沿用此前冻结定义：标准/压力成本 × 未知股息应收毛额/零估值四种情景，日历净CAGR均高于当前组合和QQQ（美股）或2800（港股）至少5个百分点；最大日收盘回撤≤35%。不要求前向或独立OOS盈利。UNKNOWN不记为零收益，也不能通过门槛。",
        "",
        "## 美股：已增加低相关收益来源，但没有提升到目标收益",
        "",
        "USD10,000，2023-11-01—2026-09-30。下表为毛额应收情景；未知股息未支付前不能用于买入。成本已计入。",
        "",
        "|策略|标准净CAGR|压力净CAGR|标准最大回撤|与当前组合日收益相关系数|",
        "|---|---:|---:|---:|---:|",
    ]
    order = ["GOLD", "BOND", "ACM", "EQ3", "TREND3", "SWITCH3", "REV", "EQ5", "REGIME", "MOM", "INCUMBENT", "QQQ"]
    for name in order:
        a, b = idx["US", name, "standard", "gross"], idx["US", name, "stress", "gross"]
        if not a["complete"] or not b["complete"]:
            lines.append(f"|{labels[name]}|UNKNOWN|UNKNOWN|UNKNOWN|UNKNOWN|")
            continue
        cr = correlations["US"]["INCUMBENT"].get(name)
        lines.append(
            f"|{labels[name]}|{a['calendar_cagr']:.2%}|{b['calendar_cagr']:.2%}|{abs(a['max_drawdown']):.2%}|{cr:.3f}|"
        )
    lines += [
        "",
        f"黄金/债券趋势与当前组合的实际账户日收益相关系数分别为 {correlations['US']['INCUMBENT']['GOLD']:.3f}/{correlations['US']['INCUMBENT']['BOND']:.3f}。它们增加了分散化来源，但不等于新增超额收益。股/金/债固定等权回撤下降至9.50%，年化只有19.74%；校正后的跨资产轮动年化29.06%，比当前组合高1.97个百分点，比QQQ高0.07个百分点，压力成本下落后QQQ 0.32个百分点。标准回撤13.46%。阶段切换未超过基准。这里只是本窗口的实现相关性，不保证将来维持低相关。",
        "",
        "![原生净值与回撤](comparison.png)",
        "",
        "## 港股：完成反转与部分跨资产账户；流动性缺口保留",
        "",
        "HKD100,000，2025-08-01—2026-09-30，与同期开仓的2800及现有组合比较。HKD账户未与USD的QQQ混为同币种收益；尚未声称港股跑赢QQQ。",
        "",
        "|策略|标准毛额CAGR|压力毛额CAGR|标准最大回撤|四情景完整数|",
        "|---|---:|---:|---:|---:|",
    ]
    for name in [
        "REV",
        "ACM",
        "SWITCH3",
        "GOLD",
        "BOND",
        "EQ5",
        "REGIME",
        "EQ3",
        "TREND3",
        "HIGH",
        "INCUMBENT",
        "2800",
    ]:
        a, b = idx["HK", name, "standard", "gross"], idx["HK", name, "stress", "gross"]
        n = sum(idx["HK", name, c, q]["complete"] for c in ["standard", "stress"] for q in ["gross", "zero"])

        def pct(x, key):
            return f"{abs(x[key]) if key == 'max_drawdown' else x[key]:.2%}" if x["complete"] else "UNKNOWN"

        lines.append(
            f"|{labels[name]}|{pct(a, 'calendar_cagr')}|{pct(b, 'calendar_cagr')}|{pct(a, 'max_drawdown')}|{n}/4|"
        )
    lines += [
        "",
        "跨资产轮动标准/压力毛额年化5.47%/4.48%，相对2800的超额尚不足5个百分点；且标准成本/零应收估值场景发生容量失败，因此不合格。股票趋势切换标准毛额为−6.88%，也不合格。原HIGH对照在这段短窗口四情景达到数值门槛，但不是这次的新方案；此前2025年1月起的较长窗口压力成本输给2800的失败仍保留。",
        "",
        "具体缺口：2840首笔需要41股，前一交易日成交量×0.1%只容许26.455股；2819首笔遇到零成交量。其他场景还出现100股一手而容量仅6.2股的情况。没有提高参与率、替换债券、删除不利日期，也没有将无法成交的影子收益计入组合。仅裁剪买入会漏掉卖出、结算和末日清仓约束，本轮未把这种不完整改动冒称为可执行部分成交模型。",
        "",
        "## 来源、方法与适配边界",
        "",
        "- [QuantConnect短期反转](https://www.quantconnect.com/research/15367/short-term-reversal/p1)：原方案含流动性/市值筛选及多空腿。本地复用原生academic_strev注册因子，21日反转、多头、固定495只美股/10只港股、月度前10/3；不是原20股多空策略收益复现。",
        "- [Faber原作者趋势规则](https://mebfaber.com/timing-model/)：10个完成月末的总回报价格均线、次日执行。增加GLD/AGG和2840/2819；本批是可交易ETF子集适配，现金零利息，与原五资产及现金利率设定不同。",
        "- [QuantConnect固定提交的跨资产方法](https://github.com/QuantConnect/Tutorials/tree/4a341890296f7e79e095508f06170c72ccaa629c/04%20Strategy%20Library/13%20Asset%20Class%20Momentum)：源码仓库方法文为12月动量、五选三。本地三选二、12自然月总回报；算法HTML是嵌入回测iframe，没有取得完整算法正文，不声称逐行复现其MOM实现。",
        "- 五策略等权与阶段切换是明确标记的本地组合。阶段由当时已完成的指数10月趋势确定；没有事后牛熊标签、未来数据或全样本状态概率。ETF子集对照在看过初批结果后追加并重新冻结，属于已见样本的后续检验，没有伪装为事前独立发现。",
        "",
        "来源池另扩到[AQR多资产期货趋势](https://www.aqr.com/Insights/Research/Journal-Article/Time-Series-Momentum)、[Cboe备兑策略方法](https://cdn.cboe.com/api/global/us_indices/governance/BXM_Methodology.pdf)、[NBER配对交易](https://www.nber.org/papers/w7032)、[QuantConnect PCA/配对示例](https://www.quantconnect.com/docs/v2/research-environment/applying-research/pca-and-pairs-trading)。原始页面/方法文件已捕获，尚未复现；分别需要期货换月保证金、期权报价行权、可借券与融资费用。RSI2、日内反转、HMM也保留来源与缺口，不能把论文聚合收益或做空腿直接塞进当前股票现金账户。详见source_queue.json/source_catalog.json。",
        "",
        "## 数据、失败和原生核验",
        "",
        "- 完整链条：hypothesis → config → scaffolded SignalEngine → run_backtest → link → 实际SQLite bench读回；新模块multi_asset_strategies.py只产生信号，账户利润由原生引擎计算，未拼接独立策略净值。",
        "- 标准/压力：美股费用30/60bp、最低1/2美元、滑点10/20bp；港股全包费用50/100bp、最低15/30港元、滑点10/20bp，容量上限前日量0.1%。整股/整手、卖出结算、非可花用应收及末日有成本清仓保留。无杠杆。美国股票容量未认证。AGG恢复税前毛股息以与当前组合一致，非美国投资者税后结果未在本批宣称。",
        "- 新黄金和港股债券来自公开原始行情及发行人身份/分红资料；港股以腾讯未复权报价为主，Yahoo作交叉核验。零量/缺失报价保留来源差异，不前填成交价格。2840在2025-06-30从5股改1股，本轮港股交易从8月开始；2819每手100股使用历史发行人KFS，非连续历史整手认证。",
        "- 初次适配误用了旧高点研究对非股票对照设置的常数总回报列，影响港股2800的阶段/动量信号。已以原已核验ETF序列纠正，断言信号列与来源一致，并完整重跑48个港股场景。所有原始48个HK尝试及bench保留、生命周期标为被新输入版本替代，未覆盖任何旧输入文件。",
        "- 美股轮动首期只读到10个月末，早期目标误为现金。用原数据补足13个连续月末后重跑四种费用和应收场景，评价窗口及规则沿用冻结协议。旧版本四条bench保留，采用校正版本比较。见[美股预热修复](../expanded_us_acm_native_20261106_v1/protocol.json)。",
        "- 美国反转/五策略组合的首次阻断为DISH合并未建模；预审还发现ILMN、LEN公司行动缺口。查到DISH每股换0.350877股SATS、ILMN六换一GRAL等官方线索，但子股价格、时间和LEN事件口径尚未完整入账，本轮保留UNKNOWN。未剔除这些持仓或使用价格调整系数充当股数。",
        "- 原生factor_analysis完成：反转US平均IC−0.02439（35个月），HK−0.18442（14个月）；这是选股诊断，非可交易多空收益，也不替代账户准入。没有因为IC为负就事后反转因子方向。",
        "- 12项单元测试通过；完整池独立标量核对1,930,680个目标单元及98个旧对照月度目标，ETF对照14,598个目标，校正港股106,548个目标及28个旧对照月度目标，美股轮动预热校正2,946个目标。原生前缀重放核验未来数据不改写过去信号；整池筛选后只去除所有方案始终为零的股票列，裁剪前后逐日目标一致。",
        f"- 采用的96个场景核对{summary['canonical_nav_rows']:,}行完整净值和{summary['canonical_fills']:,}笔成交；全部版本直接核对{summary['actual_benches_all_versions']}条bench。年化统一365.25/(末日−首日)，不与原生252-bar年化混用。新原生模块/测试Ruff通过，旧模拟盘服务未改动。",
        "",
        "## 本轮结论与继续方向",
        "",
        "低相关扩池已落地，但降低相关性主要降低了回撤，尚未增加足够收益。继续研究应优先补齐可执行的独立收益来源及其数据：现金账户中的均值回归完整公司行动、港股流动性可支持的防守资产，再分别复现期货趋势/配对/期权策略所需原生账户；不能继续靠这批权重的小幅搜索宣称找到最优。",
        "",
        "证据：[canonical_results.json](canonical_results.json)、[冻结协议](protocol.json)、[来源](source_catalog.json)、[新增来源队列](source_queue.json)、[输入校正记录](../expanded_hk_pool_native_20261106_v1/protocol.json)、[完整港股结果](../expanded_hk_pool_native_20261106_v1/verification.json)、[ETF配置对照](../expanded_asset_mix_native_20261106_v1/verification.json)。",
        "",
        "复现：保留冻结数据，运行各目录run_native.py --batch 新名称；验证脚本默认main_v1。各目录seal.json绑定本轮证据。研究限制和未通过目标均保留，不声称工程全部策略历史最优。",
    ]
    (HERE / "README.md").write_text("\n".join(lines) + "\n")
    for name in names[1:]:
        (R / name / "README.md").write_text(
            "# 原生扩池研究子批次\n\n最终跨批次报告见[扩池结果](../expanded_pool_native_20261106_v1/README.md)。\n\n本目录保留独立协议、输入、原生运行、实际bench、核验和生命周期。"
            + (
                "本批旧港股结果已由expanded_hk_pool_native_20261106_v1替代。"
                if name == names[1]
                else "本批为纠正2800总回报信号后的港股结果。"
                if name == names[2]
                else "本批采用完整12个月预热，四个美股轮动账户纳入最终比较。"
            )
            + "\n"
        )
    print(
        {
            k: summary[k]
            for k in [
                "canonical_count",
                "complete",
                "unknown",
                "native_attempts",
                "actual_benches_all_versions",
                "canonical_nav_rows",
                "canonical_fills",
            ]
        }
    )
    print("US correlations", correlations["US"]["INCUMBENT"])


if __name__ == "__main__":
    main()
