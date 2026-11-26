"""Retain execution evidence without promoting it to new return validation."""

from datetime import datetime, timezone
from pathlib import Path
import ast
import re

from common import HERE, read, save, sha


def main():
    p = read(HERE / "protocol.json")
    r = read(HERE / "results.json")
    cross = read(HERE / "cross_process_results.json")
    assert cross["status"] == "pass" and cross["separate_worker_processes"] == 4
    plan = read(HERE / "cross_process_plan.json")
    assert sha(HERE / "cross_process.py") == plan["script_sha256"]
    assert sha(HERE / "completion_v1.json") == plan["source_completion_sha256"]
    for receipt in cross["receipts"]:
        case = read(receipt["case_path"])
        folder = Path(receipt["case_path"]).parent
        answer = read(folder / "worker_result.json")
        assert sha(folder / "worker_result.json") == receipt["worker_result_sha256"]
        assert answer["account"]["account_state"] == case["expected_native_end_state"]
        assert receipt["status"] == "pass" and receipt["pid"] != plan["parent_pid"]
    assert r["status"] == "pass" and r["actual_benches"] == 16
    assert len(read(HERE / "lifecycle.json")) == 16
    assert all(x["status"] == "benching" for x in read(HERE / "lifecycle.json"))
    for f, d in {**p["source_hashes"], **p["input_hashes"], **p["protected_hashes"]}.items():
        assert sha(f) == d, f
    for f in HERE.glob("*.py"):
        ast.parse(f.read_text())
    validation = HERE / "runtime/validation"
    counts = []
    for log in ["regression_v2.log", "default_account_loader.log"]:
        text = (validation / log).read_text()
        counts.append({"log": log, "passed": int(re.findall(r"(\d+) passed", text)[-1]),
            "skipped": int(re.findall(r"(\d+) skipped", text)[-1]) if "skipped" in text else 0})
    assert sum(x["passed"] for x in counts) == 600 and sum(x["skipped"] for x in counts) == 1
    save(HERE / "validation.json", {"tests": counts, "non_overlapping_test_files": True,
        "total_passed": 600, "total_skipped": 1, "preexisting_timezone_warnings": 135,
        "finite_actual_benches": 16, "identical_financial_artifacts": 128,
        "historical_rehearsal_ledger_count": 2, "historical_revision_count": 28,
        "separate_process_checkpoint_recovery_count": 4,
        "retained_cross_process_setup_failures": 1,
        "no_independent_forward_evidence": True})
    lines = ["# 加密策略迁移：原生次开盘执行的历史账本演练 v10", "",
        "本轮补齐已有美股 ADX 入场候选的执行验证，没有新增选股因子、参数搜索或收益候选。16 个原生有限期回测均有实际 SQLite bench，128 份财务文件逐字节保持原结果；两个隔离历史测试账本完成 28 次账户对象重建推进，另补充 4 次实际独立 Python 进程恢复。历史逐笔成交、现金、净值、公司行动、待买意图及月度目标均与原始原生回测一致。", "",
        "**这是历史工程验证，不是独立样本外收益或真实前瞻模拟观察。港美股同时提高收益和胜率的总目标仍未完成。**", "",
        "## 原生工作流与本地扩展", "",
        "工作流所有者是本项目 0.1.18 的 `factor-research`、`strategy-dev-manager`、hypothesis/config/scaffold/SignalEngine/backtest/link 与实际 strategy_store SQLite bench。本轮沿用 v8 的原生因子分析及策略，不将已失败的 ADX 原始 IC/IR 改记为有效因子；也不把重复兼容性回测计为新发现或独立样本。", "",
        "默认 `paper_trade_step`/CLI/Web pt-v1.1 采用收盘撮合，不能准确复现本候选的次开盘、交收和公司行动。本地新增 `NativeNextOpenStep` 使用已有 `PaperAccounts(step=...)` 接口，所有资金、费用、成交、公司行动及交收仍由 `GlobalEquityEngine` 执行。", "",
        "- 原生 `_execute_bars(continuing=True)` 只在显式选择时保留持仓和未到期待买指令，避免把每个前缀末日当作回测终点。默认 `False` 的有限期回测行为保持一致。",
        "- `DataLoader(config_path=...)` 显式选择本账户的数据桥，避免替换进程级配置；无参数入口保持原行为。",
        "- 每次推进从账户起点重建原生前缀。模型、特征原始值、已用交收日历、公司行动、现金、完整持仓成本、待买时钟和原生成交历史必须与已记账状态一致。旧输入修订、现金/待买状态篡改、模型变更和旧版本写入均被拒绝。",
        "- 本地适配器当前只覆盖固定数据源集合的日频美股现金/持仓选择器；不支持港股、优化器、目标面板或止盈回吐保护。没有改接默认 UI、调度服务或券商。", "",
        "## 实际证据", "",
        "有限期兼容矩阵是 v8 美股的 ADX 关闭/开启 × 全期/重放 × 标准/压力成本 × 正常/零索赔，共 16 例。每例重新执行完整原生生命周期，并核对成功状态、结果链接、实际 SQLite bench 和账面指标。16 个研究条目仅置为 `benching`，没有 `active`。", "",
        "每例 8 份逐字节一致的财务产物：`equity.csv`、`fills.jsonl`、`target_positions.csv`、`positions.csv`、`cash_account_journal.json`、`corporate_action_journal.json`、`trades.csv`、`campaigns.json`。此次重跑不改变 [v8 收益及胜率结论](../crypto_equity_entry_quality_20261110_v8/README.md)。", "",
        "历史测试时间为 2023-04-03 至 2024-08-30。边界按已观察日志中的首次 T+2/T+1 待买、其后第 1/4 个交易日、NVDA 拆股和结束日选择；用于覆盖技术事件，没有用收益选择日期。每个账户在相同 14 个边界重新创建适配器及账户存储对象，然后通过 `PaperAccounts.advance` 原子提交。注入历史时钟，仅写入本研究 `runtime/rehearsal_v1/` 的隔离测试 SQLite。", "",
        "|候选|实际记账修订|唯一净值日|逐笔成交|公司行动|待买日志|最大净值误差|最大现金误差|",
        "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for ledger in r["historical_ledgers"]:
        lines.append(f"|ADX {ledger['policy']}|{ledger['revisions']}|{ledger['unique_nav_rows']}|{ledger['fills_checked_exact']}|"
            f"{ledger['actions_checked_exact']}|{ledger['retry_journal_rows_checked_exact']}|{ledger['max_nav_error']:.2e}|{ledger['max_cash_error']:.2e}|")
    lines += ["", "两账本均实际持有 NVDA，覆盖 2024-06-10 拆股及持有期间分红；在仍有待买指令的边界中断后，后续成交与原生交收规则一致。原生的历史逐笔成交、公司行动和待买日志从测试 SQLite 重新读取后，与参考文件完全一致，未生成任何人为期末平仓。", "",
        "另从 ADX 开/关 × T+1/T+2 的首次已保存待买检查点各恢复一个隔离 SQLite 副本，启动 4 个新的 Python OS 进程推进 4 个交易日。每次原生期末状态和累计成交均与参考账本完全一致，原始两个历史账本未修改。这是历史检查点恢复测试，没有把时间回拨操作记成前瞻账户。", "",
        "初版文字把账户对象重建误称为进程重启；初版报告和完成回执保留为 `README_v1.md`、`completion_v1.json`，本版区分两者，并保留新增检查的预先冻结计划及实际进程 PID 回执。", "",
        "独立进程检查首批有 1 次测试脚本启动失败：JSON 路径字符串传给了只接受 `Path` 的既有账户构造器，尚未调用推进或执行引擎；其余 3 个检查点只配置未执行。保留首批脚本、计划、日志及失败回执后，仅修正测试脚本的路径类型，在新 `cross_process_v2` 目录执行 4 次成功恢复。没有改动冻结原生实现、费用、策略或旧财务结果。", "",
        "600 项相关检查通过，1 项原有跳过；135 项原有时区警告保留。最早单日真实数据开发烟测已观察 1 日/9 笔成交，协议明确披露；首日前缀只有周五及周一两个观测点，数据加载器发出不能上采样的提示并原样返回数据，没有插入周末行情。", "",
        "## 尚未建立的证据", "",
        "这段历史已被用于先前研究，不能提供新的胜率或盈利可靠性证明。美股固定 2022 年 495 个证券加 7 个公司行动子代码的范围、公共来源价格/事件/成交量及税前分红口径等 v8 限制仍成立；原始因子统计未通过。港股的趋势/流动性过滤失败记录完整保留。", "",
        "本地适配器还没有前瞻数据准入、开盘前决策封存、动态公司行动子代码准入或独立观察期。基于完整历史文件的重建不等于逐日未知行情下的运行。没有建立、推进或激活前瞻交易账户，没有修改运行中的交易服务，也没有发送订单。", "",
        "## 复核文件", "",
        "- [冻结协议](protocol.json)、[冻结回执](freeze_receipt.json)、[原始实现保留回执](prior_source_receipt.json)",
        "- [实际 bench 与 SQLite 验证结果](results.json)、[测试统计](validation.json)、[研究生命周期](lifecycle.json)",
        "- [独立进程恢复计划](cross_process_plan.json)、[独立进程恢复结果](cross_process_results.json)",
        "- `runtime/accounts_v1/` 保存 16 个完整原生运行、配置、数据桥、工具回执、状态、链接与财务产物。",
        "- `runtime/rehearsal_v1/` 保存两个隔离历史 SQLite、14 个边界的逐次结果及待买状态；此目录只属于历史工程演练。",
        "- `runtime/cross_process_v2/` 保存 4 个有效恢复测试副本和独立进程结果；`runtime/cross_process_v1/` 保留首批启动失败。原账本保持不变。",
        "- 初始原生流程：`freeze.py` → `run_native.py --batch accounts_v1` 与 `rehearse.py --batch rehearsal_v1` → `set_lifecycle.py` → `verify.py`。补充恢复测试由 `cross_process.py` 执行，随后 `finalize.py` 汇总。输出目录要求不存在；不得覆盖已冻结历史。", ""]
    (HERE / "README.md").write_text("\n".join(lines))
    evidence = [f for f in HERE.iterdir() if f.suffix in {".py", ".json", ".md"} and f.name != "completion.json"]
    evidence += [validation / f for f in ["test_receipt_v2.json", "default_account_loader_receipt.json", "regression_v2.log", "default_account_loader.log"]]
    evidence += [HERE / f for f in ["runtime/accounts_v1/completion.json", "runtime/accounts_v1/accounts.json",
        "runtime/rehearsal_v1/completion.json", "runtime/rehearsal_v1/boundary_selection.json"]]
    for folder in (HERE / "runtime/cross_process_v2").iterdir():
        if folder.is_dir():
            evidence += [folder / f for f in ["case.json", "worker_receipt.json", "worker_result.json", "worker.log"]]
    evidence += [HERE / "runtime/cross_process_v1/off_T2/worker.log", HERE / "runtime/cross_process_v1/cross_process_source.py"]
    save(HERE / "completion.json", {"status": "complete_engineering_verification", "goal_complete": False,
        "completed_at_utc": datetime.now(timezone.utc).isoformat(), "actual_native_benches": 16,
        "financial_parity_cases": 16, "identical_financial_files": 128, "historical_ledgers": 2,
        "historical_commits": 28, "tests_passed": 600, "tests_skipped": 1,
        "separate_process_checkpoint_recoveries": 4,
        "technical_failures": 1, "native_financial_failures": 0, "financial_unknown": 0, "independent_forward_validation": False,
        "orders_sent": 0, "services_changed": 0, "protected_hashes": p["protected_hashes"],
        "evidence_hashes": {str(f): sha(f) for f in evidence}})
    print("Completed engineering evidence only;goal remains open")


if __name__ == "__main__":
    main()
