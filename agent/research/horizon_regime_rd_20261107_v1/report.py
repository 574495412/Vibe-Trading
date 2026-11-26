"""Render the reviewed native research evidence in the repository's report format."""

import argparse
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
import numpy as np
import pandas as pd

from common import HERE, ROOT, read, save, sha

LABELS = {
    "core_equity_reversal_5": "5d reversal", "academic_strev": "21d reversal",
    "core_equity_momentum_63_5": "63-5 momentum", "core_recent_momentum_126_21": "126-21 momentum",
    "core_intermediate_momentum_12_7": "12-7 month momentum", "core_momentum_252_21": "252-21 momentum",
    "core_momentum_acceleration_231_21": "Momentum acceleration",
    "core_risk_adjusted_momentum_252_21": "Risk-adjusted momentum", "core_low_volatility_63": "Low volatility 63d",
    "core_path_efficiency_63": "Path efficiency 63d", "academic_high52w": "52-week high",
    "fixed": "Fixed horizon blend", "stage": "Fixed stage switch", "learned": "Causal IC stage blend",
}


def pct(value):
    return f"{value * 100:.2f}%"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--prepared", default="main_v1")
    parser.add_argument("--batch", default="accounts_v3")
    parser.add_argument("--screen-only", action="store_true")
    args = parser.parse_args()
    prep_dir = HERE / "runtime" / args.prepared
    protocol = read(prep_dir / "protocol.json")
    receipts = read(prep_dir / "factor_receipts.json")
    primary = [x for x in receipts if x["offset"] == 0 and x["split"] == "all"]
    names = protocol["factor_ids"] + list(protocol["policies"])
    fig, axes = plt.subplots(1, 2, figsize=(15, 8.4), sharey=True)
    fig.patch.set_facecolor("#ffffff")
    cmap = LinearSegmentedColormap.from_list("signed_ic", ["#b96527", "#faf8f4", "#225a8e"])
    chart_rows = []
    for ax, market in zip(axes, ("US", "HK"), strict=True):
        values = np.zeros((len(names), len(protocol["horizons"])))
        counts = np.zeros_like(values, dtype=int)
        for i, name in enumerate(names):
            for j, horizon in enumerate(protocol["horizons"]):
                (row,) = [r for r in primary if r["market"] == market and r["horizon"] == horizon and r["factor"] == name]
                values[i, j] = row["result"]["ic_mean"]
                counts[i, j] = row["result"]["ic_count"]
                chart_rows.append({"market": market, "factor": name, "horizon": horizon, "mean_rank_ic": values[i, j],
                                   "nonoverlap_observations": int(counts[i, j])})
        image = ax.imshow(values, cmap=cmap, vmin=-0.35, vmax=0.35, aspect="auto")
        ax.set_xticks(range(5), [f"{h} sessions\nn={counts[0, j]}" for j, h in enumerate(protocol["horizons"])], fontsize=10)
        ax.set_yticks(range(len(names)), [LABELS[n] for n in names], fontsize=10)
        ax.tick_params(length=0, pad=8)
        for spine in ax.spines.values():
            spine.set_visible(False)
        for i in range(len(names)):
            for j in range(5):
                label = f"{values[i, j]:+.3f}" + ("*" if counts[i, j] < 12 else "")
                ax.text(j, i, label, ha="center", va="center", fontsize=9,
                        color="white" if abs(values[i, j]) > 0.23 else "#262e36")
        period = "2023-04 to 2026-09 | 495-stock fixed cohort" if market == "US" else "2025-08 to 2026-09 | 10-stock fixed pool"
        ax.set_title(f"{market}: mean cross-sectional Rank IC\n{period}", fontsize=12, pad=15)
        ax.axhline(10.5, color="#57636d", linewidth=1)
    fig.subplots_adjust(left=0.20, right=0.92, bottom=0.16, top=0.88, wspace=0.18)
    cb = fig.colorbar(image, ax=axes, fraction=0.027, pad=0.025)
    cb.set_label("Mean Rank IC (diagnostic, before trading costs)")
    fig.text(0.20, 0.04, "* Fewer than 12 nonoverlapping observations: insufficient. Historical replay is not independent OOS.\n"
             "Labels run from observed close to close t+h; these values are not executable account returns.", fontsize=10, color="#46535e")
    fig.savefig(HERE / "factor_horizon_ic.png", dpi=170, facecolor="white")
    plt.close(fig)
    save(HERE / "chart_data.json", chart_rows)
    if args.screen_only:
        return
    evidence = read(HERE / "runtime" / args.batch / "verification.json")
    rows = evidence["accounts"]
    followup = read(HERE / "hk_acceleration_results.json")["accounts"]
    stability = read(HERE / "stability.json")
    search_risk = read(HERE / "selection_risk.json")
    lifecycle = read(HERE / "lifecycle.json")
    df = pd.DataFrame([{k: v for k, v in r.items() if k != "segments"} for r in rows + followup])
    df.to_csv(HERE / "account_summary.csv", index=False)
    diagnostics = read(HERE / "diagnostic_verification.json")
    training = {}
    for market in protocol["markets"]:
        training[market] = {}
        for horizon in protocol["horizons"]:
            log = pd.read_csv(prep_dir / market / str(horizon) / "learning_log.csv")
            training[market][str(horizon)] = {"decisions": len(log), "fallback_fraction": float(log.reason.str.startswith("fixed_fallback").mean()),
                                              "max_matured_observations": int(log.samples.max()), "state_fit_decisions": int(log.reason.eq("state_shrunk_ic").sum())}
    save(HERE / "learning_summary.json", training)
    lines = [
        "# 港美股因子、持有周期与行情阶段：原生研发第一轮", "",
        f"完成 {diagnostics['native_requests']:,} 次原生 factor_analysis 请求，{diagnostics['successful_artifacts']:,} 次有效、"
        f"{diagnostics['insufficient_preserved']} 次样本不足；{evidence['native_attempts']} 个原生账户尝试中 "
        f"{evidence['completed']} 个完整完成并核对实际 SQLite bench，{evidence['unknown']} 个保持 UNKNOWN。", "",
        "另对两个采样偏移均通过描述性门槛的港股 21 日加速度，追加 4 个原生账户并完成目标、成交、账本和实际 bench 核对。"
        "这是看过筛选结果后的实验，不是独立样本外验证。", "",
        "预测周期与账户调仓周期现在分别记录。5/21/63 日账户在真实交易日历按对应间隔换仓；10/42 日本轮只做预测诊断。"
        "固定周期组合、固定行情切换和只使用已结束标签的 IC 学习组合都通过支持的 SignalEngine 接口进入原生账户。"
        "研发完成不代表因子、历史超额、独立验证或部署资格通过。", "",
        "## 同口径原生账户", "",
        "US：USD 10,000，2023-04-03 至 2026-09-30；HK：HKD 100,000，2025-08-01 至 2026-09-30。"
        "毛额未知应收计净值但不能花用；零估值另保留。净 CAGR 统一 365.25 / 日历跨度，原生 252-bar 年化另列。"
        "美国整股、香港整手、结算现金、公司行动、期末扣费清仓均由原生账户执行。", "",
        "|市场|调仓交易日|方法|标准/毛额净 CAGR|压力/毛额净 CAGR|标准/毛额最大回撤|四情景完整数|",
        "|---|---:|---|---:|---:|---:|---:|",
    ]
    for market in protocol["markets"]:
        for horizon in protocol["native_account_horizons"]:
            for policy in protocol["policies"]:
                group = [r for r in rows if (r["market"], r["horizon"], r["policy"]) == (market, horizon, policy)]
                (standard,) = [r for r in group if r["cost"] == "standard" and r["claim"] == "gross"]
                (stress,) = [r for r in group if r["cost"] == "stress" and r["claim"] == "gross"]
                lines.append(f"|{market}|{horizon}|{policy}|{pct(standard['calendar_cagr']) if standard['complete'] else 'UNKNOWN'}|"
                             f"{pct(stress['calendar_cagr']) if stress['complete'] else 'UNKNOWN'}|"
                             f"{pct(-standard['max_drawdown']) if standard['complete'] else 'UNKNOWN'}|{sum(r['complete'] for r in group)}/4|")
    pairs = []
    for candidate in rows:
        if candidate["policy"] == "fixed":
            continue
        (base,) = [r for r in rows if r["policy"] == "fixed" and all(r[k] == candidate[k] for k in ("market", "horizon", "cost", "claim"))]
        pair = {"key": candidate["key"], "complete": candidate["complete"] and base["complete"]}
        if pair["complete"]:
            pair.update(cagr_delta=candidate["calendar_cagr"] - base["calendar_cagr"],
                        drawdown_delta=candidate["max_drawdown"] - base["max_drawdown"])
            pair["both_improve"] = pair["cagr_delta"] > 0 and pair["drawdown_delta"] > 0
        pairs.append(pair)
    save(HERE / "paired_comparisons.json", pairs)
    robust = []
    for market in protocol["markets"]:
        for horizon in protocol["native_account_horizons"]:
            for policy in ("stage", "learned"):
                matching = [r for r in pairs if r["key"].startswith(f"{market}_{horizon}_{policy}_")]
                if len(matching) == 4 and all(r.get("both_improve", False) for r in matching):
                    robust.append(f"{market}/{horizon}/{policy}")
    lines += ["", "逐情景对比固定组合，四情景同时提高净 CAGR 且减浅回撤的观察结果："
              + ("、".join(robust) if robust else "没有") + "。这只是已观察历史中的描述性比较，未作多重检验校正，不是显著超额或最优策略证明。", "",
              "## 因子与预测周期", "", "![两个市场的预测周期 IC](factor_horizon_ic.png)", "",
              "图中是同样本、非重叠观测的原生 Rank IC；分组曲线是标签产品，不是含成本净值。"
              "港股 42/63 日主偏移只有 6/4 个有效观测，高 IC 不满足样本门槛。"
              "美国中段动量在 42/63 日、风险调整与 12–1 动量在 63 日的主偏移满足描述性门槛；"
              "港股加速度在 21 日主偏移满足门槛。第二偏移、状态切片和按时间重放均保留，不以主偏移排名宣布因子有效。", "",
              f"进一步对 {stability['factor_horizon_state_checks']} 个因子/周期/全样本或阶段组合核对两个采样偏移，"
              "只有港股加速度/21 日/全样本在两偏移均满足门槛；行情阶段切片没有一个同时通过。"
              "两个偏移仍有历史区间重叠，不是独立复验。完整结果见 stage_horizon_stability.csv。", "",
              "## 追加候选：港股加速度，21 日实际调仓", "",
              "沿用共同资格、前三等权、80% 目标预算、整手、结算、容量限制、公司行动和清仓。"
              "下表与同周期 fixed 组合逐情景配对，不因收益结果调参数。", "",
              "|成本|未知应收估值|fixed 净 CAGR|加速度净 CAGR|加速度最大回撤|加速度实际平均股票敞口|",
              "|---|---|---:|---:|---:|---:|"]
    followup_pairs = []
    for candidate in followup:
        (base,) = [r for r in rows if (r["market"], r["horizon"], r["policy"], r["cost"], r["claim"]) ==
                   ("HK", 21, "fixed", candidate["cost"], candidate["claim"])]
        lines.append(f"|{candidate['cost']}|{candidate['claim']}|{pct(base['calendar_cagr']) if base['complete'] else 'UNKNOWN'}|"
                     f"{pct(candidate['calendar_cagr']) if candidate['complete'] else 'UNKNOWN'}|"
                     f"{pct(-candidate['max_drawdown']) if candidate['complete'] else 'UNKNOWN'}|"
                     f"{pct(candidate['average_gross_exposure']) if candidate['complete'] else 'UNKNOWN'}|")
        comparison = {"key": candidate["key"], "complete": candidate["complete"] and base["complete"]}
        if comparison["complete"]:
            comparison.update(cagr_delta=candidate["calendar_cagr"] - base["calendar_cagr"],
                              drawdown_delta=candidate["max_drawdown"] - base["max_drawdown"])
        followup_pairs.append(comparison)
    save(HERE / "hk_followup_comparisons.json", followup_pairs)
    lines += ["", "这为港股小池的 21 日加速度留下后续研究候选，但窗口仅 14 个月、选取发生在批量检验之后，"
              "且实际敞口远低于目标预算。该结果不证明长期稳定超额，也不推及全港股或真实成交容量。", "",
              "## 批量筛选的统计风险", "",
              f"使用原生 quantlib.multipletesting.benjamini_hochberg 对本轮 {search_risk['tests']:,} 个 IC 检验作补充修正，"
              f"FDR 设为 5%，通过数为 {search_risk['bh_rejections']}。港股加速度/21 日两个偏移的未修正双侧 t 检验 p 值分别为 "
              f"{search_risk['selected_followup'][0]['two_sided_t_p']:.4f} / {search_risk['selected_followup'][1]['two_sided_t_p']:.4f}，"
              "本轮 BH 调整后均为 1.0。描述性 IC/IR 门槛通过不能称为统计确认。", "",
              "这是筛选完成后的风险诊断，未以它重新挑选账户规则。t 检验采用非重叠 IC 独立性的简化假设，"
              "残余序列相关会影响 p 值，BH 也依赖相应相关性条件；因此不保证实际 FDR 已受控，更不认证账户收益。"
              "本轮之前的全项目搜索未纳入该统计家族。", "",
              "## 学习时钟与行情阶段", "",
              "状态来自各自市场 SPY / 2800 的 200 日均线、21 日方向和波动，缺少预热保持未知。"
              "学习器在每个决策 t 只读取 s+h<t 的标签，以 h 间隔采样，最近 504 个交易日，至少 6 条才学习；"
              "同状态少于 4 条时退回全局 IC，足够时以 n/(n+12) 收缩。负 IC 权重截零，不事后反转因子。", "",
              "|市场|预测周期|决策数|回退比例|最多成熟历史标签|状态拟合决策数|", "|---|---:|---:|---:|---:|---:|"]
    for market, horizons in training.items():
        for horizon, record in horizons.items():
            lines.append(f"|{market}|{horizon}|{record['decisions']}|{pct(record['fallback_fraction'])}|{record['max_matured_observations']}|{record['state_fit_decisions']}|")
    lines += ["", "港股 42/63 日全程回退固定组合；不能称为训练完成的阶段学习。调仓间隔不是逐笔实际持有天数，"
              "后者由成交决定，在 account_summary.csv 中单列。", "", "## 数据与失败", "",
              "固定美股 495 只历史队列、港股 10 只小池。US 总回报面板 7,652 个价格单元缺失，保持未知；"
              "不以端点比率跨过内部缺失价格。最近已观察月末资格延续到下一次观察，不向过去补资格。"
              "美国原始输入大量成交量为零，容量未经认证；香港沿用前日量 0.1% 容量上限与当日非零量。"
              "供应商历史修订、固定队列、财报/公司行动覆盖及小样本限制仍在。", ""]
    for row in rows:
        if not row["complete"]:
            lines.append(f"- `{row['key']}`：{row['failure_reason']}")
    lines += ["", "## 来源与实现边界", "",
              "Vibe-Trading 0.1.18 的 Registry、factor_analysis、假设、配置、SignalEngine、回测、关联和真实 bench 构成原生证据链。"
              "horizon_research.py、阶段规则、跨市场迁移及既有现金账户行为是本地扩展，不因位于仓库内就成为上游功能。"
              "原元数据只列美股的因子在港股试用属于未验证迁移假设。", "",
              "[Momentum Crashes](https://www.nber.org/papers/w20439) 与 "
              "[Volatility Managed Portfolios](https://www.nber.org/papers/w22208) 仅支持研究行情/风险条件的动机；"
              "本地阈值、组合和学习方法不声称复现论文策略。", "",
              "## 核验与隔离修复", "",
              f"主批次与追加实验合计核对 {evidence['equity_rows'] + sum(r.get('equity_rows', 0) for r in followup):,} 行净值、"
              f"{evidence['fills_checked'] + sum(r.get('fill_count', 0) for r in followup):,} 笔原生成交、"
              f"{evidence['target_cells_checked'] + sum(r.get('target_cells_checked', 0) for r in followup):,} 个目标权重单元；最大净值/现金重建误差分别 "
              f"{max([evidence['max_nav_error']] + [r.get('max_nav_error', 0) for r in followup]):.3g}/"
              f"{max([evidence['max_cash_error']] + [r.get('max_cash_error', 0) for r in followup]):.3g}。"
              f"独立 SciPy 抽核 {diagnostics['independent_scipy_ic_samples']:,} 个 IC，全部诊断的轴、非重叠间隔、输入与产物已核对。", "",
              f"188 项相关测试通过、2 项跳过。按本地 SDM 历史最小门槛（Sharpe>0.5、最大回撤<30%）评估，"
              f"{sum(r['status'] == 'benching' for r in lifecycle['decisions'])} 个场景保留为 benching，"
              f"{sum(r['status'] == 'disabled' for r in lifecycle['decisions'])} 个禁用；全部 bench 历史保留。"
              "这是场景数量，不是独立策略数量；没有任何场景取得独立验证或部署资格。", "",
              "首个账户批次因导入顺序让缓存配置早于隔离环境生效，38 条本批登记进入新建默认研究库。"
              "发现后已停止进程，确认默认库全部记录均属本批，将 38 条假设/策略及 37 条完成 bench 完整迁入隔离恢复目录，"
              "清理本批写入后默认研究库/假设文件不存在。原批保留且不计入本报告主结果；"
              "一个在途账户中止。修复为标准库启动、先设置环境并重置配置，再导入工具；增加路径断言和导入回归测试。"
              f"{args.batch} 的独立 SQLite 路径及默认注册库缺席已检查。未发订单、未部署、未改变运行服务。", "",
              "第二批独立目标核验又发现 US 5 日阶段策略在 2026-04-08 将报价结束的 HOLX 旧信号前填，"
              "10 只目标被归一化成 11 只。这批结果同样保留并废止为主结果。原生 BaseEngine 新增可选的完整目标面板接口，"
              "在共同交易日历只移位一次、明确置零消失成分；保留旧接口默认行为，单一市场且无优化器才可使用。"
              "accounts_v3 在同样冻结因子、费用、资格和周期下全量重跑，逐日核对完整目标；详见 alignment_correction.json。", "",
              "## 复现与证据", "",
              "```sh", ".venv/bin/python agent/research/horizon_regime_rd_20261107_v1/prepare.py --batch 新输入批次",
              ".venv/bin/python agent/research/horizon_regime_rd_20261107_v1/verify_diagnostics.py --batch 新输入批次",
              ".venv/bin/python agent/research/horizon_regime_rd_20261107_v1/run_native.py --prepared 新输入批次 --batch 新账户批次",
              ".venv/bin/python agent/research/horizon_regime_rd_20261107_v1/verify.py --prepared 新输入批次 --batch 新账户批次", "```", "",
              "[冻结协议](protocol.json) · [因子汇总](screen_summary.json) · [诊断核验](diagnostic_verification.json) · "
              "[账户与失败记录](results.json) · [配对增量](paired_comparisons.json) · [学习覆盖](learning_summary.json) · "
              "[账户指标表](account_summary.csv)。大体积冻结行情、每次工具回执、原生 run_dir、账本和 SQLite 保存在 runtime 下。", ""]
    (HERE / "README.md").write_text("\n".join(lines))
    save(HERE / "evidence_seal.json", {
        "files": {str(p.relative_to(ROOT)): sha(p) for p in sorted(HERE.glob("*")) if p.is_file() and p.name not in {"evidence_seal.json"} and p.suffix not in {".log"}},
        "prepared_sha256": sha(prep_dir / "prepared.json"),
        "verification_sha256": sha(HERE / "runtime" / args.batch / "verification.json"),
        "independent_oos": False,
    })


if __name__ == "__main__":
    main()
