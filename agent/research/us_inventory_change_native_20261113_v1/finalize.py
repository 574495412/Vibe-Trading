"""Seal actual native predictive failure without inventing funded results."""
from datetime import datetime, timezone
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


def save(p, value):
    Path(p).write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


def main():
    destination = HERE / "evidence_manifest.json"
    assert not destination.exists()
    protocol, frozen = read(HERE / "protocol.json"), read(HERE / "implementation_freeze.json")
    dependencies = {**protocol["inputs"], **frozen["hashes"], **read(HERE / "runtime/source_dependencies.json")}
    for name, digest in dependencies.items():
        assert sha(name) == digest, name
    result, inputs = read(HERE / "screen_results.json"), read(HERE / "input_verification.json")
    assert result["actual_factor_analysis_calls"] == 3 and not result["predictive_and_dedup_passed"]
    assert not result["shared_support_duplicate"] and result["native_accounts"] == result["actual_initial_benches"] == 0
    assert "24 passed" in (HERE / "tests.log").read_text()
    independent = read(HERE / "independent_verification.json")
    assert independent["issuer_month_statuses_checked"] == 20790 and independent["native_group_NAV_cells"] == 420
    save(HERE / "final_status.json", dict(
        status="rejected_local_monthly_predictive_gates",
        IC_mean_gate=False, IR_gate=False, positive_IC_fraction_gate=False,
        scoped_cached_peer_duplicate=False, new_registry_research_definitions=1,
        accepted_new_independent_alphas=0, actual_native_factor_analysis_calls=3,
        combinations_computed=0, native_account_attempts=0, actual_initial_benches=0,
        funded_calendar_CAGR=None, funded_max_drawdown=None, goal_complete=False,
        original_paper_falsified=False, original_Compustat_monthly_lags_reproduced=False,
        independent_oos=False, production_eligible=False, no_post_result_retuning=True,
    ))
    lines = [
        "# 存货变化／平均资产：原生预测门槛未通过", "",
        "新增研究定义core_neg_inventory_change_assets，完成原生输入、Registry与3次真实factor_analysis，三个冻结的正向预测门槛均失败。没有配权组合、账户尝试或实际账户bench，不把缺失经济证据记为0%收益，也不计作新增有效alpha。原34.40%年化／19.98%回撤基准保留；50%／25%目标仍未完成。", "",
        "## 来源及本地适配", "",
        "固定[OpenSourceAP ChInv](https://github.com/OpenSourceAP/CrossSection/blob/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/Predictors/ChInv.py)，元数据关联Thomas/Zhang2002、Sign=-1。另阅读GrSaleToGrInv作定义比较，没有将其注册或计算成第二个候选。两份源码HTTP200字节和哈希保留；GPL仅作参考阅读，未导入或执行其实现／工具，没有声称完整论文复现。", "",
        "公式为负的存货年变化，除以本期和上期资产的均值。本地使用同一份已选年度申报的InventoryNet和Assets本期／上期财政端点，不是源码对Compustat月度快照取12个月滞后；同份比较期数据可能含重列。这一差异在任何新因子值及预测诊断前冻结。", "",
        "新原生backtest.loaders.sec_inventory复用既有年度申报骨架和选择状态：330–400天财政年、上期末严格为本期开始日前一天、USD即时余额、同accession／form、模型可用时钟accepted+1h及550天有效期。已知存货0保留，缺失不能填0，负存货／非正资产拒绝；不借用成品库存等组件，也不在新报告缺失时退回旧年报。", "",
        "## 数据与实际预测", "",
        "复用缓存来源，没有新行情／SEC／分红／公司行动请求。检查20,790个发行人月份，11,864个具备四个完整来源字段；结合原有股票资格后，42次决策各269–291股、共11,742个有限因子值。其余保持未知：617个年度状态无效／不可用、8,297个存货缺失或冲突、12个资产未通过核验。", "",
        "| 样本 | 月度观察 | IC均值 | IR | 正IC比例 |",
        "|---|---:|---:|---:|---:|",
    ]
    for split, label in [("all", "完整42月"), ("first_half", "前21月"), ("second_half", "后21月")]:
        stats = read(HERE / "runtime" / split / "analysis/ic_summary.json")
        lines.append(f"| {label} | {stats['ic_count']} | {stats['ic_mean']:.6f} | {stats['ir']:.4f} | {stats['ic_positive_ratio']:.2%} |")
    lines += [
        "", "预先冻结门槛为IC>0.03、IR>0.5、正IC比例>55%，全窗口必须全部通过。本候选三项均失败，不反转符号、改年限／分母／门槛或继续配权。标签为沿用原基准的下一月价格回报；不是年度持仓或原论文多空账户收益。", "",
        "冻结37份缓存raw信号并加入原基准、原生既有fund_asset_growth控制，共39个比较输入。28个达到至少20个匹配日期且每日至少30个共同股票的支持门槛，11个支持不足保留。最大平均绝对Pearson为与低资产增长的0.2895，未发现>.99重复；这是可用面板范围内的去重，不代表穷尽全部89个Registry定义，也不能据低相关证明alpha。去重在任何账户派发前完成。", "",
        "## 验证、边界与原生归属", "",
        "24项相关检查通过（15个新合同案例、9个已有Registry检查）。初次metadata使用不支持的investment主题，导致2项测试失败；在任何真实因子值／诊断前改为支持的growth主题，初始日志保留，未改金融协议。", "",
        "独立从原companyfacts和年度骨架重新核对全部20,790个已知／未知状态及47,456个已知字段，另核对11,742个标量因子值。495个发行人前缀检查包括488个确有未来行的来源，共12,234行；删除或改变未来行不改变旧状态，实际因子未来输入扰动与截断也精确保留前缀。独立重算3次真实诊断的IC和420个分组NAV点，最大NAV差4.45e-16。分组NAV是无资金账户的预测诊断，不能当作扣费策略收益。", "",
        "本地版本0.1.18加原生扩展，HEAD915f2713e2d5476a26663c69f32c5a9a1d4bea64。输入由sec_inventory拥有，公式由src.quantlib.inventory_change及Registry研究定义拥有，预测来自实际FactorAnalysisTool。当前core89=3upstream+80research+6validatedcrypto，是研究库存。没有运行hypothesis/config/SignalEngine/backtest/bench链，也没有声称任何新账户收益。", "",
        "年度来源是当前缓存API及重构时钟，不能认证历史原文值／首次可得；固定股票池与当前窗口已多次观察，不是独立样本外。字段完整与代码正确不等于有效因子，月度候选失败也不反证原论文。", "",
        "磁盘约束下仅复用缓存，来源proof按内容哈希去重；本轮文件约21MB，未删除旧失败／原始数据。没有订单、部署、提交推送或运行服务变更。", "",
        "[冻结协议](protocol.json) · [运行前实现／数据哈希](implementation_freeze.json) · [输入核对](input_verification.json) · [真实FA回执](runtime/factor_receipts.json) · [预测结果](screen_results.json) · [去重](runtime/deduplication.json) · [独立来源及诊断验证](independent_verification.json) · [最终状态](final_status.json) · [证据清单](evidence_manifest.json)", "",
    ]
    (HERE / "README.md").write_text("\n".join(lines))
    owners = ["agent/backtest/loaders/sec_inventory.py", "agent/src/quantlib/inventory_change.py",
              "agent/src/factors/zoo/core/neg_inventory_change_assets.py", "agent/tests/test_sec_inventory.py",
              "agent/tests/factors/test_core_registry.py", "agent/src/skills/factor-research/SKILL.md",
              "agent/src/skills/strategy-dev-manager/SKILL.md", "agent/src/factors/registry.py",
              "agent/src/tools/factor_analysis_tool.py", "agent/src/factors/factor_analysis_core.py"]
    archive = HERE / "owner_sources"
    archive.mkdir()
    archived = []
    for name in owners:
        source = ROOT / name
        target = archive / (sha(source) + "_" + source.name)
        shutil.copyfile(source, target)
        assert sha(source) == sha(target)
        archived.append(dict(original_path=str(source), archived_path=str(target), sha256=sha(source)))
    save(HERE / "owner_source_archive.json", archived)
    files = {str(p):sha(p) for p in HERE.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p != destination}
    save(destination, dict(
        sealed_at=datetime.now(timezone.utc).isoformat(), files=files, dependencies=dependencies,
        original_owner_versions=archived,
        repository_head=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        actual_native_factor_analysis_calls=3, native_accounts=0, actual_initial_benches=0,
        accepted_new_independent_alphas=0, goal_complete=False, independent_oos=False,
    ))
    for name, digest in read(destination)["files"].items():
        assert sha(name) == digest, name
    print("SEALED_AND_VERIFIED_INVENTORY_REJECTION", len(files), "files;3FA;0accounts/benches")


if __name__ == "__main__":
    main()
