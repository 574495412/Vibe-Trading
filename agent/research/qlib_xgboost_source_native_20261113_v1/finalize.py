"""Seal completed native statistical rejection, not funded return evidence."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform
import shutil
import subprocess

import numpy as np
import pandas as pd
import scipy

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def read(p):
    return json.loads(Path(p).read_text())


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def save(p, value):
    Path(p).write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


def main():
    destination = HERE / "evidence_manifest.json"
    assert not destination.exists()
    protocol, implementation, prediction = [read(HERE / name) for name in ["protocol.json", "implementation_freeze.json", "prediction_freeze.json"]]
    dependencies = {**protocol["inputs"], **implementation["hashes"], **prediction["hashes"]}
    for p,digest in dependencies.items():
        assert sha(p) == digest, p
    for p,digest in read(HERE / "feature_preparation_receipt.json")["outputs"].items():
        assert sha(p) == digest, p
    result = read(HERE / "results.json")
    independent = read(HERE / "independent_statistics_verification.json")
    metadata = read(HERE / "runtime/features/metadata.json")
    causal = read(HERE / "runtime/models/causal_dataset_and_replay_verification.json")
    assert not result["predictive_and_dedup_passed"] and not result["duplicate"]
    assert result["actual_primary_statistical_models"] == 42 and result["additional_real_refits_for_verification"] == 3
    assert result["actual_native_factor_analysis_calls"] == 6
    assert independent["primary_prediction_cells_traversed"] == 20379 and independent["max_absolute_independent_tree_prediction_error"] == 0
    assert independent["actual_native_group_NAV_points_checked"] == 840
    assert causal["native_fold_constructions_with_equal_data_hashes"] == 130
    assert "28 passed" in (HERE / "tests_current_owner.log").read_text()
    assert metadata["all_missing_fields"] == ["VWAP0"] and metadata["qualified_stockmonths_without_any_model_field"] == 2
    save(HERE / "final_status.json", dict(
        status="rejected_frozen_monthly_predictive_gates", actual_primary_statistical_models=42,
        independent_refits=3, actual_native_factor_analysis_calls=6,
        new_registry_definitions=0, new_accepted_independent_alphas=0,
        combinations_computed=0, native_account_attempts=0, actual_initial_benches=0,
        funded_calendar_CAGR=None, funded_max_drawdown=None, goal_complete=False,
        original_LightGBM_failure_preserved=True, source_benchmark_environment_reproduced=False,
        original_source_CSI300_portfolio_reproduced=False, VWAP_missing_not_imputed=True,
        no_parameter_feature_sign_or_round_rescue=True, independent_oos=False, production_eligible=False,
    ))
    save(HERE / "runtime_environment.json", dict(python=platform.python_version(), platform=platform.platform(),
        numpy=np.__version__, pandas=pd.__version__, scipy=scipy.__version__, xgboost="2.1.4isolatedtarget",
        shared_project_venv_modified=False, environment_change_scope="PYTHONPATH/DYLD_LIBRARY_PATH in research subprocesses only"))
    lines = [
        "# 宽特征XGBoost：原生月度预测门槛未通过", "",
        "新增一个成熟来源的非线性组合方法，完成42个原生学习时钟下的滚动模型、3次独立真实重训及6次实际factor_analysis。预测门槛失败，止于统计研究；没有组合账户、hypothesis/config/backtest或实际账户bench，没有新扣费年化／回撤。原34.40%／19.98%基准及全部失败保留，50%／25%目标尚未完成。", "",
        "## 来源、输入与明确的本地改编", "",
        "固定[Microsoft Qlib@54355232](https://github.com/microsoft/qlib/tree/54355232463878d2eebb91fe0ee5fa7fa1f5976c)，读取XGBoost配置、包装器、handler／loader及标签标准化工具；MIT原文与来源字节留存。原论文／CSI300日频账户、原Top50/drop5和原2008–2020训练期间不是本地账户，本研究不声称复现它们。旧multifactor_50_rd_20261111_v1的LightGBM恒定预测失败保持冻结，未改其参数或重跑。", "",
        "原配置n_estimators=647被传入底层train参数，并不设置训练轮数；包装器实际最多1000轮、50轮早停，预测使用全部保留树。这里保留该行为，逐模型记录best_iteration和actual_boosted_rounds，不偷换成最优迭代前缀，也不说每个模型647棵树。独立读回全部模型共3855棵树，实际预测与逐树遍历完全一致。", "",
        "来源要求XGBoost1.2.1／NumPy1.21.0／pandas1.1.2，公开Mac轮子为x86；本机ARM／Python3.11采用明确隔离的XGBoost2.1.4兼容改编，保留来源统计参数，显式CPU exact、base_score0.5和两线程。不是原环境逐位复现。没有改共享venv、安装依赖到运行服务或重启服务；轮子来自PyPI且核对原SHA。", "",
        "输入由新原生backtest.loaders.alpha158_model_inputs拥有：既有154个Registry Qlib派生视图，加OPEN0/HIGH0/LOW0/VWAP0四个原始价格比例字段。原目录原本有意不把四个原始输入算alpha，此处仍不新增Registry定义，core89与qlib154库存不变。模型矩阵158列，只有157列有真实观察；VWAP0全为UNKNOWN，没有用典型价或成交量代理。既有native154运算及严格完整窗口等本地约定，不冒充上游表达式引擎逐位结果。", "",
        "复用1695个2020–2026缓存XNYS会话和495股：名义OHLC缩放至继承的因果拆股单位价格；正价／一致K线、非负真实成交股数、无缺口所需窗口、差分所需额外滞后，以及不跨非普通事件边界。没有新行情、SEC、分红或公司行动请求。输出68个月度历史（2021Jan–2026Aug），原42个评估决策不缩短。", "",
        "原基准评估分数逐单元不变，两个原有合格股票月份因无任何模型字段而保持未知。初始准备日志末尾误写live mask exact；同次metadata原已正确记录False，另在首次股票预测前保留独立更正回执。协议原已规定只有来源未知时组合可回退原基准、必须同掩码中性对照；本轮未运行组合或使用回退掩盖训练失败。", "",
        "## 训练时钟、标签与诊断", "",
        "使用项目已有monthly_model_scores／matured_monthly_split接口和新source_xgboost统计回调，不另建账户引擎。每期固定24个月历史、末6个月验证、至少12训练月，训练／验证标签须在决策时成熟并清理边界重叠；42期均真实拟合，无评估期warmup回退。标签是继承拆股单位价格的下一月回报，要求整个区间价格可用且不跨非普通事件，再按当月已知股票均值和样本标准差做来源CSZScoreNorm。特征不做额外排名；这与旧试验的12个排名输入、标签百分位和LightGBM是不同的已冻结方法。", "",
        "| 分段 | XGBoost IC | IR | 正IC比例 | 同掩码原基准IC |",
        "|---|---:|---:|---:|---:|",
    ]
    for split,label in [("all","完整42月"),("first_half","前21月"),("second_half","后21月")]:
        a = read(HERE / "runtime/models/diagnostics" / split / "model/analysis/ic_summary.json")
        b = read(HERE / "runtime/models/diagnostics" / split / "same_mask_baseline/analysis/ic_summary.json")
        lines.append(f"| {label} | {a['ic_mean']:.6f} | {a['ir']:.4f} | {a['ic_positive_ratio']:.2%} | {b['ic_mean']:.6f} |")
    lines += [
        "", "冻结门槛为全窗口IC>0.03、IR>0.5、正IC比例>55%，须同时通过。模型三项均失败；不反向、不重调参数／特征集合／树数／训练窗口，不因第一段结果改选另一段。这些是月度预测结果，不能将IC或分组NAV解释为账户年化，更不能宣称原论文或上游XGBoost普遍无效。", "",
        "与158个输入、原基准及预先固定的42份缓存同行信号比较，190个面板具有至少20个共同日期且每天至少30只共同股票；其余支持不足未作判定。最大平均绝对Pearson约0.2012，无>.99重复。去重完成于任何账户派发前；不把低相关当成新有效alpha，也不声称覆盖全部历史定义。", "",
        "## 独立核对与封存", "",
        "28项输入／模型／既有学习时钟检查通过，当前owner复测仍28项，不重复计为56项。实际原始量价／事件未来扰动和历史截断比较3,754,080个特征单元（包含未知值）。在首／中／末三个锚点分别扰动未来尚未成熟标签及特征、截短历史，130次native数据集构造的训练／验证／实时数组哈希均匹配，覆盖全部42主模型；3次独立真实重训的预测精确一致，重复不计新候选。", "",
        "独立解压42个已保存JSON模型，遍历3855棵树，逐个核对20,379条实时预测，误差为0；核对42组训练成熟性及6次FA的IC和840个分组NAV单元，NAV最大差低于1.4e-15。分组NAV不是资金账户，核对脚本没有生成仓位、成交或扣费收益。", "",
        "本地项目0.1.18加明确原生扩展，HEAD915f2713e2d5476a26663c69f32c5a9a1d4bea64。来源价格、股数、历史修正与首次可得时点仍有限制；当前窗口与股票池已多次观察，滚动训练不把整个研究变成独立样本外。研究没有下单、部署、提交推送或改变运行服务。", "",
        "[冻结协议](protocol.json) · [来源回执](source_receipts.json) · [兼容依赖准入](dependency_source_preflight.json) · [实现冻结](implementation_freeze.json) · [首次股票预测前冻结](prediction_freeze.json) · [准备回执](feature_preparation_receipt.json) · [初始日志文字更正](feature_live_mask_stdout_correction.json) · [42次真实拟合记录](runtime/models/fit_records.json) · [数据集与独立重训](runtime/models/causal_dataset_and_replay_verification.json) · [6次原生FA回执](runtime/models/factor_receipts.json) · [独立模型／诊断核对](independent_statistics_verification.json) · [最终状态](final_status.json) · [证据清单](evidence_manifest.json)", "",
    ]
    (HERE / "README.md").write_text("\n".join(lines))
    owner_paths = [ROOT / p for p in ["agent/backtest/loaders/alpha158_model_inputs.py", "agent/src/quantlib/source_xgboost.py",
         "agent/src/quantlib/factor_learning.py", "agent/src/quantlib/annual_forest.py", "agent/src/factors/base.py",
         "agent/src/factors/registry.py", "agent/src/tools/factor_analysis_tool.py", "agent/src/factors/factor_analysis_core.py",
         "agent/tests/test_alpha158_model_inputs.py", "agent/tests/test_source_xgboost.py", "agent/tests/test_factor_learning.py",
         "agent/src/skills/factor-research/SKILL.md", "agent/src/skills/strategy-dev-manager/SKILL.md"]]
    owner_paths += list((ROOT / "agent/src/factors/zoo/qlib158").glob("*.py"))
    archived = []
    target = HERE / "owner_sources"
    target.mkdir()
    shutil.copyfile(HERE / "references/LICENSE.txt", target / "QLIB_MIT_LICENSE.txt")
    for p in owner_paths:
        dest = target / (sha(p) + "_" + p.name)
        shutil.copyfile(p,dest)
        assert sha(p) == sha(dest)
        archived.append(dict(original_path=str(p),archived_path=str(dest),sha256=sha(p)))
    save(HERE / "owner_source_archive.json", archived)
    files = {str(p):sha(p) for p in HERE.rglob("*") if p.is_file() and p != destination and "__pycache__" not in p.parts}
    save(destination,dict(sealed_at=datetime.now(timezone.utc).isoformat(), files=files,
        dependencies=dependencies, native_owner_versions=archived,
        repository_head=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),
        primary_statistical_models=42,actual_independent_statistical_refits=3,actual_native_factor_analysis_calls=6,
        native_accounts=0,actual_initial_benches=0,new_registry_definitions=0,goal_complete=False,independent_oos=False))
    for p,digest in read(destination)["files"].items():
        assert sha(p) == digest,p
    print("SEALED_AND_VERIFIED_XGBOOST_REJECTION",len(files),"files;42models/3refits/6FA;0accounts/benches")


if __name__ == "__main__":
    main()
