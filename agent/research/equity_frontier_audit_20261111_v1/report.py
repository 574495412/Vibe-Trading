"""Write inspectable comparable-cohort findings and preserve the audit trail."""
from collections import defaultdict
from pathlib import Path

import pandas as pd

from audit import HERE, FINANCIAL, read, save, sha, Inputs


def main():
    initial = read(HERE / "results.json")
    evidence = read(HERE / "owner_review_v2.json")
    assert initial["actual_native_runs"] == evidence["owner_verified_runs"] == 407
    assert evidence["fully_comparable_runs"] == 383
    cache = Inputs()
    for source in read(HERE / "protocol.json")["sources"]:
        assert sha(source["path"]) == source["sha256"]
    groups = defaultdict(list)
    for row in evidence["accounts"]:
        run = Path(row["run_dir"])
        assert read(run / "state.json")["status"] == "success"
        assert sha(run / "config.json") == row["config_sha256"]
        for name in FINANCIAL:
            assert cache.file_hash(run / "artifacts" / name) == row["financial_sha256"][name]
        for info in row["owner_objects"].values():
            assert cache.file_hash(Path(info["path"])) == info["sha256"]
        if row.get("final_group_signature"):
            groups[row["final_group_signature"]].append(row)
    assert len(groups) == len(evidence["final_comparable_groups"]) == 112
    table = []
    for group in evidence["final_comparable_groups"]:
        members = groups[group["signature"]]
        assert len(members) == group["native_runs"]
        for field in ("contract_signature", "eligibility_signature", "owner_signature"):
            assert len({r[field] for r in members}) == 1
        for item in group["frontier"]:
            row = item["representative"]
            table.append(dict(group=group["signature"], market=row["market"], start=row["start"], end=row["end"],
                capital=row["capital"], cost=row["cost"], claim=row["claim"], study=row["study"], policy=row["policy"],
                calendar_cagr=row["calendar_cagr"], max_drawdown=row["max_drawdown"],
                eligible_stock_observations=row["eligible_stock_observations"],
                retrospective_preformation_US=row["retrospective_preformation_US"], run_dir=row["run_dir"]))
    pd.DataFrame(table).to_csv(HERE / "frontier.csv",index=False)
    lines = ["# 港美股原生账户的同口径前沿核查", "",
        "本轮复核已有账户，没有新建收益回测。范围固定为20份20261111研究结果中的407个日频港美股现金账户，"
        "逐一确认成功状态、唯一对应的实际SQLite bench，以及原生净值、成交、持仓、目标与现金／行动账本。"
        "所有登记当前均为disabled。不是整个项目全部历史试验的完整榜单。", "",
        "仅按财务配置和实际行情分组得到52组；组内按七项财务文件去重为333条路径。"
        "跨成本和应收情景仍有重复，不能把407或333解释为独立试验数。"
        "进一步恢复383个账户的实际选股资格掩码，另24个目标面板模型保持资格UNKNOWN。"
        "核对执行模块的归档摘要及原代码对象后，得到112个可直接比较的小组。", "",
        "每个最终小组同时要求：资金／区间／现金费用及行动配置相同，实际OHLCV与active/core_member相同，"
        "每次决策的有限评分资格掩码相同，以及五个核心原生执行模块字节相同。"
        "资格检查只匹配已核对的SignalEngine.generate语法树，读取冻结评分或原生行情内的评分／决策字段；"
        "没有用实际已持仓名单反推可选股票，也没有执行外部源码。", "",
        "## 对下一轮研究的影响", "",
        "近期美股有三种看似相近的基准：全月度残差资格20,381股票月、"
        "63日完整资格20,287股票月，以及现金流共同资格10,448股票月。"
        "它们的价格账户合同可以相同，可选股票仍不同，因此分别保留。"
        "不能把不同基准之间的收益和回撤差全部归因于新增因子或仓位规则。", "",
        "在20,381股票月的同池组合中，按事前12个月校准的固定仓位方案，标准净年化32.07%、"
        "最大回撤18.77%，双倍成本31.25%／18.49%；对应全预算基准为40.06%／22.75%和38.13%／23.01%。"
        "这是明确的收益／回撤取舍，属于原生历史参考；先前要求同时提高年化的研究门槛仍未通过。"
        "这些数字不能与另一个20,287股票月基准的40.81%直接作因子归因。", "",
        "港股666股票月标准／零估值组的前沿包括低总RMS组合14.79%／15.16%、"
        "低总偏度13.92%／13.75%、相关性约束12.73%／11.76%等。"
        "双倍成本前沿改变，低总偏度为11.26%／15.13%。"
        "前沿中可以包含已被各自研究门槛拒绝的候选；Pareto位置不证明因子有效或稳定获利。", "",
        "2023年以前的美股记录仍明确标记为2022年形成固定群体的回溯生存条件样本，"
        "不能提供事前可选股票池下的跨行情证据。下一步优先补2020年末的历史成员及退市／改名输入，"
        "相关数据来源工作见另一个目录，尚未替换任一旧账户。", "",
        "## 证据范围", "",
        "本轮只从实际原生NAV计算日历年化及含初始资本的日收盘回撤，独立与bench回撤核对；"
        "没有撮合交易或重建另一个账户。"
        "部分旧批次缺单独代码副本，按已记录的SHA-256从其他归档或完全匹配的当前字节恢复代码对象。"
        "这解决源码可重建问题，不提供独立历史执行时钟认证。"
        "预测IC、经济门槛、选择偏差、独立未来样本、模拟与真实成交继续分别判断。", "",
        "[冻结范围](protocol.json) · [实际账户核验](results.json) · "
        "[资格掩码](eligibility_review_v2.json) · [执行版本与最终分组](owner_review_v2.json) · "
        "[全部组内前沿](frontier.csv) · [2020年末来源补录](../us_pre2021_universe_inputs_20261111_v1/README.md)", ""]
    (HERE / "README.md").write_text("\n".join(lines))
    files = set(HERE.glob("*.py")) | set(HERE.glob("*.json")) | set(HERE.glob("*.log")) | set(HERE.glob("*.md")) | set(HERE.glob("*.csv"))
    files.discard(HERE / "completion.json")
    files.discard(HERE / "report.log")
    files.update((HERE / "runtime/owner_objects").glob("*.py"))
    hashes = {str(p.relative_to(HERE)):sha(p) for p in sorted(files)}
    save(HERE / "completion.json",dict(stage_complete=True, broader_goal_complete=False, native_accounts_rechecked=407,
        source_reports=20, fully_comparable_accounts=383, unknown_eligibility_accounts=24,
        final_comparison_groups=112, new_backtests=0, independent_oos=False, production_eligible=False,
        orders_submitted=0, services_changed=0, sha256=hashes))
    assert all(sha(HERE/name)==checksum for name,checksum in hashes.items())
    print("SEALED_FRONTIER_AUDIT",len(hashes),"files; frontiers",len(table),flush=True)


if __name__ == "__main__":
    main()
