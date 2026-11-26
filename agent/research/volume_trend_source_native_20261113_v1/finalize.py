"""Seal a rejected predictive candidate, without creating economic evidence."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def read(p):
    return json.loads(Path(p).read_text())


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def save(p, value):
    Path(p).write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


def main():
    assert not (HERE / "evidence_manifest.json").exists()
    protocol, freeze = read(HERE / "protocol.json"), read(HERE / "implementation_freeze.json")
    for path, digest in {**protocol["inputs"], **freeze["hashes"]}.items():
        assert sha(path) == digest, path
    for receipt in read(HERE / "source_receipts.json"):
        assert receipt["status"] == 200 and sha(receipt["path"]) == receipt["sha256"]
    results = read(HERE / "screen_results.json")
    stats = results["raw_ic_summary"]
    gate = (stats["ic_mean"] > .03 and stats["ir"] > .5 and stats["ic_positive_ratio"] > .55)
    assert not gate and not results["shared_support_duplicate"]
    assert min(results["known_by_decision"].values()) >= 50
    verification = read(HERE / "independent_diagnostic_verification.json")
    assert verification["native_group_nav_points"] == 420
    assert "19 passed" in (HERE / "tests.log").read_text()
    save(HERE / "final_status.json", dict(
        status="rejected_local_monthly_predictive_stability",
        coverage_gate=True, cached_peer_dedup_gate=True, all_registered_peers_checked=False,
        mean_IC_gate=stats["ic_mean"] > .03, IR_gate=stats["ir"] > .5,
        positive_IC_fraction_gate=stats["ic_positive_ratio"] > .55,
        combined_predictive_gate=gate, actual_factor_analysis_calls=3,
        combinations_computed=0, native_account_attempts=0, actual_initial_benches=0,
        new_registry_research_definitions=1, new_accepted_independent_alphas=0,
        funded_CAGR=None, funded_max_drawdown=None, goal_complete=False,
        original_source_paper_falsified=False, original_NumEarnIncrease_input_contract_admitted=False,
        no_post_result_retuning=True, production_eligible=False,
    ))
    lines = [
        "# 多年成交量趋势：原生预测评估未通过", "",
        "新增本地研究定义core_neg_monthly_volume_trend，完成Registry计算和3次真实factor_analysis；未通过预先冻结的IR门槛，止于预测评估。没有组合、账户尝试、实际账户bench或新策略收益；不将缺失收益写成0，也不计为新增有效alpha。50%年化／25%回撤目标仍未完成。", "",
        "## 来源与因果改编", "",
        "固定[OpenSourceAP/CrossSection提交9f053398](https://github.com/OpenSourceAP/CrossSection/tree/9f053398c4995651d822e90d81526d0644c6f3e5)，阅读VolumeTrend、NumEarnIncrease及三个相关工具，5次HTTP200原文及SHA均保留。GPL参考只作阅读，没有导入或执行源代码和工具。元数据将VolumeTrend关联Haugen/Baker1996，Sign=-1、PortfolioPeriod=12；原论文不是本账户规则，未声称完整论文复现。", "",
        "原数学特征是月度成交股数对时间趋势的带截距OLS斜率，除以同窗口均值，60个月／至少30个有效月。源码按整个样本裁剪1%和99%尾部，阈值会依赖未来样本；本地在每个已完成月份的原有可选股票截面计算线性分位数，严格超出尾部置UNKNOWN。时间范围与线性插值都属明确的本地因果改编，不冒充逐字节源码复现。日历不压缩，不把缺失成交量填0，真实0成交量保留；均值0的窗口UNKNOWN。", "",
        "复用已有原生monthly_share_volume输入的81个完整日历月、495股名义成交股数汇总，不新取行情。该输入是重构的条件股数口径，不认证CRSP或原始成交记录；常数股数单位缩放不影响比值，窗口内真实股数口径变化仍保留既有条件限制。源12个月多空组合与这里下一月价格回报标签、固定股票池都不同。", "",
        "## 实际预测结果", "",
        "| 样本 | 月度观察 | IC均值 | IR | IC为正比例 |",
        "|---|---:|---:|---:|---:|",
    ]
    for split, label in [("all", "完整42月"), ("first_half", "前21月"), ("second_half", "后21月")]:
        d = read(HERE / "runtime" / split / "analysis/ic_summary.json")
        lines.append(f"| {label} | {d['ic_count']} | {d['ic_mean']:.6f} | {d['ir']:.4f} | {d['ic_positive_ratio']:.2%} |")
    lines += [
        "", "冻结门槛为IC>0.03、IR>0.5、正IC比例>55%，必须同时通过。全窗口IR0.3496失败，两个分段也未通过稳定性门槛；不反转符号、改窗口、提高权重或进入账户试错。这只拒绝本地月度改编，不反证原论文12个月组合。", "",
        "42个原决策各459–482股、共19,937个有限因子值。预先固定38个缓存原始信号文件，其中28个具有至少20个匹配日期且每日至少30个共同股票；最大平均绝对Pearson约0.3003，没有>.99重复。其余10个缺足够匹配支持，明确保留；不声称已经覆盖全部88个Registry定义。去重在任何账户派发前完成。", "",
        "19项检查通过（10个新输入／因子案例、9个已有Registry检查），初次缺少全库测试fixture的2个失败原样保留，随后修复测试输入，未更改金融协议。独立标量和最小二乘公式核对20,759个OLS源状态，实际未来量价输入扰动／截断过去前缀精确不变；另独立核对3次原生诊断的IC和420个分组NAV单元。分组NAV不是 funded账户收益。", "",
        "## 连续盈利增长候选未通过来源准入", "",
        "同次阅读的NumEarnIncrease源码把缺失同比盈利变化当作正增长；恰好8个正增长要以第9个非正值截断，9个或更多正增长则保持默认0，与注释的简单上限8不同。元数据亦明确它不是Loh/Warachka分析师盈利意外连续性的精确复制。不能把一个常见的截断计数器声称为此固定代码的复现。", "",
        "只读扫描498个已缓存发行人：NetIncomeLoss标签494家、直接季度492家，稀释EPS标签495家；两个持续经营损益标签有257／227家，其中直接季度243／213家。标签曾出现不是完整历史季度序列，也不认证Compustat ibq单位和定义，更不是分析师预期。故此候选来源准入失败，不替换成净利润／EPS代理、不把缺失记为盈利增长；0注册／0FA／0账户／0bench。", "",
        "## 原生归属与证据", "",
        "本地0.1.18加原生扩展；HEAD915f2713e2d5476a26663c69f32c5a9a1d4bea64。计算归src.quantlib.monthly_volume_trend和Registry研究定义，预测诊断来自实际FactorAnalysisTool。当前core88=3upstream+79research+6validatedcrypto，是定义库存而不是88个有效股票因子。此前34.40%／19.98%基准、所有失败和未知均保留。", "",
        "[冻结协议](protocol.json) · [运行前实现与输入哈希](implementation_freeze.json) · [真实FA回执](runtime/factor_receipts.json) · [筛选结果](screen_results.json) · [独立诊断核对](independent_diagnostic_verification.json) · [去重](runtime/deduplication.json) · [盈利来源准入](earnings_streak_source_admission.json) · [最终状态](final_status.json) · [证据清单](evidence_manifest.json)", "",
        "历史股票池和窗口已多次观察，不是独立样本外。当前来源文件哈希不认证历史首次可得；不新增分红或公司行动数据，不下单、不部署、不改运行服务。", "",
    ]
    (HERE / "README.md").write_text("\n".join(lines))
    files = {str(p): sha(p) for p in HERE.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.name != "evidence_manifest.json"}
    owners = {str(ROOT / path): sha(ROOT / path) for path in [
        "agent/src/quantlib/monthly_volume_trend.py", "agent/src/factors/zoo/core/neg_monthly_volume_trend.py",
        "agent/tests/factors/test_monthly_volume_trend.py", "agent/tests/factors/test_core_registry.py",
        "agent/src/skills/factor-research/SKILL.md", "agent/src/skills/strategy-dev-manager/SKILL.md"]}
    save(HERE / "evidence_manifest.json", dict(
        sealed_at=datetime.now(timezone.utc).isoformat(), files=files, native_owner_hashes=owners,
        dependencies={**protocol["inputs"], **freeze["hashes"]},
        source_income_inventory_hashes=read(HERE / "earnings_streak_source_admission.json")["source_file_hashes"],
        repository_head=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        actual_factor_analysis_calls=3, actual_native_accounts=0, actual_initial_benches=0,
        independent_oos=False, goal_complete=False, no_post_result_tuning=True,
    ))
    print("SEALED_PREDICTIVE_REJECTION", len(files), "files;3FA;0accounts/benches")


if __name__ == "__main__":
    main()
