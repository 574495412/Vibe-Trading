"""Seal native source-wide Ridge predictive rejection, not account returns."""
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def read(p):
    return json.loads(Path(p).read_text())


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def save(p,value):
    Path(p).write_text(json.dumps(value,indent=2,ensure_ascii=False,allow_nan=False)+"\n")


def main():
    destination = HERE / "evidence_manifest.json"
    assert not destination.exists()
    protocol,frozen = read(HERE / "protocol.json"),read(HERE / "implementation_freeze.json")
    dependencies = {**protocol["inputs"],**frozen["hashes"]}
    for name,digest in dependencies.items():
        assert sha(name)==digest,name
    results = read(HERE / "results.json")
    independent = read(HERE / "independent_verification.json")
    causal = read(HERE / "runtime/models/causal_verification.json")
    assert not results["predictive_and_dedup_passed"] and not results["duplicate"]
    assert results["actual_primary_models"]==42 and results["additional_independent_refits"]==3
    assert results["actual_new_native_factor_analysis_calls"]==3 and results["reused_same_input_baseline_diagnostics"]==3
    assert independent["primary_prediction_cells"]==20379 and independent["actual_new_native_group_NAV_cells"]==420
    assert independent["max_absolute_independent_prediction_error"] < 2.1e-9
    assert causal["dataset_and_normalizer_constructions"]==130
    assert "27 passed" in (HERE / "tests.log").read_text()
    save(HERE / "final_status.json",dict(status="rejected_frozen_wide_ridge_predictive_gates",
         actual_primary_models=42,independent_real_refits=3,actual_new_factor_analysis_calls=3,reused_control_diagnostics=3,
         new_registry_definitions=0,new_accepted_independent_alphas=0,combinations_computed=0,
         native_account_attempts=0,actual_initial_benches=0,funded_calendar_CAGR=None,funded_max_drawdown=None,
         old_three_factor_Ridge_failure_preserved=True,old_XGBoost_failure_preserved=True,
         source_benchmark_CSI300_reproduced=False,raw_unknown_data_not_imputed=True,
         no_parameter_or_direction_rescue=True,goal_complete=False,independent_oos=False,production_eligible=False))
    lines = [
        "# 来源宽特征Ridge：原生月度预测未通过", "",
        "完成42个原生滚动模型、3次独立真实重训及3次实际factor_analysis；同输入的3组基准诊断直接复用，不重复计为新调用。预测门槛失败，没有组合或账户backtest／bench，没有新扣费年化及回撤。原34.40%／19.98%基准保留，50%／25%目标尚未完成。", "",
        "## 与旧失败的边界", "",
        "已有us_pre2021_causal_ridge_native_20261111_v1只在原M/A/F三因子加缺失指示上借用Ridge思想；其后期完整账户年化22.58%等失败记录保持原样。旧池、起止日期、预算与本目标合同不同，不能按收益标题横比。没有改旧模型正则、权重、方向、窗口或持仓规则。", "",
        "本次检验[Qlib@54355232的宽特征线性配置](https://github.com/microsoft/qlib/blob/54355232463878d2eebb91fe0ee5fa7fa1f5976c/examples/benchmarks_dynamic/baseline/workflow_config_linear_Alpha158.yaml)及[LinearModel](https://github.com/microsoft/qlib/blob/54355232463878d2eebb91fe0ee5fa7fa1f5976c/qlib/contrib/model/linear.py)规定的预处理。源码原字节和MIT声明均复用已有固定版本，没有新金融数据下载或新依赖安装。这是更多既有特征参与的组合方法，不是新增信息源或独立alpha。", "",
        "## 原生输入与方法", "",
        "精确引用上一轮已核验的68个月、495股、158列模型输入：154个已有Registry视图加四个价格比例原始字段。只有157列有实际观察，原始VWAP0仍全UNKNOWN；两个原有合格股票月份缺所有模型输入，预测继续UNKNOWN。本轮没有重新生成缓存、修补原始数据或用典型价冒充VWAP，core库存仍89。", "",
        "原生src.quantlib.source_wide_ridge扩展monthly_model_scores支持的统计回调：每个实际训练月内，用全部合格特征行拟合中位数和MAD，包含标签未知但特征已知的训练行；尺度为(MAD+1e-12)*1.4826，再裁剪±3。不得用验证／实时／未来行拟合标准化。", "",
        "来源Fillna0仅发生在变换后的模型矩阵，原始UNKNOWN没有改写成已观测值。全缺失VWAP列因而在模型内部为常数0、系数0，不是有效新增特征。目标按来源CSRankNorm处理：当月已知标签的百分位排名减0.5后乘3.46，区别于XGBoost来源的CSZScore。", "",
        "模型固定Ridge alpha0.05、无截距、include_valid=False、auto求解器；不搜索正则、特征或标准化参数。原生时钟保留24个月窗口、末6个月验证、至少12训练月、成熟标签及边界清理；验证标签不拟合系数。42期都真实训练，没有评估暖机回退。滚动窗口、月度标签、native154运算／缺口约定、缺VWAP及美国股票池均区别于来源CSI300固定训练日频账户，不能冒充上游收益复现。", "",
        "## 实际预测与判定", "",
        "| 分段 | IC均值 | IR | 正IC比例 |",
        "|---|---:|---:|---:|",
    ]
    for split,label in [("all","完整42月"),("first_half","前21月"),("second_half","后21月")]:
        stats = read(HERE / "runtime/models/diagnostics" / split / "analysis/ic_summary.json")
        lines.append(f"| {label} | {stats['ic_mean']:.6f} | {stats['ir']:.4f} | {stats['ic_positive_ratio']:.2%} |")
    lines += [
        "", "冻结门槛为全窗口IC>0.03、IR>0.5、正IC比例>55%，须全部通过；三项均失败。不依据后半段或某个单项选择有利结果，不反向或调整正则／clip／填补规则／窗口重试。预测失败不代表0%资金收益，也不反证原来源模型在其他合同下无效。", "",
        "与158个输入、原基准及44个预先固定缓存同行面板比较，192个面板满足至少20个共同日期且每日至少30个共同股票的支持要求。最大平均绝对Pearson约0.3361，对应上一轮XGBoost，没有>.99重复。其余支持不足保持未判定；低相关不能证明独立alpha，不声称穷尽全部历史定义。去重在账户派发前完成。", "",
        "## 验证与证据", "",
        "27项相关检查通过（7个新预处理／模型合同案例，20个已有学习时钟检查）。实际未来特征、未成熟标签扰动及历史截断共130次native数据集和标准化输入哈希核对，覆盖全部42主模型；3次独立真实重训与主预测精确一致，不计新候选。", "",
        "独立重建13,188个中位数／尺度标量，并以带sqrt(alpha)单位阵增广的SVD解独立核对42组系数：系数最大差低于2.9e-8，20,379条独立预测最大差低于2.1e-9。已保存系数直接预测误差为0。SVD只作审计，主信号始终是原生sklearn模型输出，未替换主系数或另造账户。3次实际新FA的IC与420个分组NAV点独立重算，最大NAV差低于1.6e-15。", "",
        "来源基准的三个factor／return输入经逐单元精确比对，复用上一轮已完成的同掩码控制；不重复算6次新FA，也不重复计此前3,754,080个源输入前缀单元为本轮新核验。当前研究不含hypothesis/config/SignalEngine/backtest/bench收益链，因为候选未通过进入账户的冻结门槛。", "",
        "本地项目0.1.18加明确原生扩展，sklearn1.9.1；HEAD915f2713e2d5476a26663c69f32c5a9a1d4bea64。既有条件历史价格／成交股数、修订及首次可得时点限制保留；当前窗口和股票池已多次观察，不是整个研究独立样本外。旧Ridge和XGBoost失败均未覆盖，没有新增行情、SEC、分红或公司行动采集、下单、部署、提交推送或运行服务变更。", "",
        "[冻结协议](protocol.json) · [实现与输入冻结](implementation_freeze.json) · [来源原字节](source_receipts.json) · [42次拟合及标准化范围](runtime/models/fit_records.json) · [因果核验与重训](runtime/models/causal_verification.json) · [3次真实FA](runtime/models/factor_receipts.json) · [3组精确复用控制](runtime/models/reused_baseline_diagnostics.json) · [独立系数及诊断核对](independent_verification.json) · [最终状态](final_status.json) · [证据清单](evidence_manifest.json)", "",
    ]
    (HERE / "README.md").write_text("\n".join(lines))
    owners = ["agent/src/quantlib/source_wide_ridge.py","agent/src/quantlib/factor_learning.py","agent/src/quantlib/annual_forest.py",
              "agent/src/tools/factor_analysis_tool.py","agent/src/factors/factor_analysis_core.py","agent/tests/test_source_wide_ridge.py",
              "agent/tests/test_factor_learning.py","agent/src/skills/factor-research/SKILL.md","agent/src/skills/strategy-dev-manager/SKILL.md"]
    archived = []
    target = HERE / "owner_sources"
    target.mkdir()
    for name in owners:
        source = ROOT / name
        dest = target / (sha(source)+"_"+source.name)
        shutil.copyfile(source,dest)
        assert sha(source)==sha(dest)
        archived.append(dict(original_path=str(source),archived_path=str(dest),sha256=sha(source)))
    files = {str(p):sha(p) for p in HERE.rglob("*") if p.is_file() and p!=destination and "__pycache__" not in p.parts}
    assert sum(Path(p).stat().st_size for p in files) < 64*1024**2
    save(destination,dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,dependencies=dependencies,native_owner_versions=archived,
         repository_head=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),
         primary_statistical_models=42,actual_independent_statistical_refits=3,actual_new_native_factor_analysis_calls=3,
         reused_same_input_diagnostics=3,native_accounts=0,actual_initial_benches=0,new_registry_definitions=0,goal_complete=False))
    for p,digest in read(destination)["files"].items():
        assert sha(p)==digest,p
    print("SEALED_AND_VERIFIED_WIDE_RIDGE_REJECTION",len(files),"files;42models/3refits/3newFA;0accounts/benches")


if __name__ == "__main__":
    main()
