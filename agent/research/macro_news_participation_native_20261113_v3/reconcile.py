"""Read actual native macro/news evidence; create no account or bench."""

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
STUDIES = [
    "macro_news_native_20261112_v1",
    "bls_macro_state_repair_native_20261112_v1",
    "macro_response_native_20261112_v1",
    "company_news_daily_native_20261112_v1",
    "fomc_text_response_native_20261112_v1",
    "us_macro_forest_native_20261112_v1",
    "us_epu_vintage_native_20261112_v1",
    "us_nowcast_error_native_20261112_v1",
    "us_gpr_vintage_native_20261113_v1",
    "company_finbert_text_native_20261112_v1",
    "earnings_tone_change_native_20261113_v1",
]


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    Path(path).write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


def main():
    assert not (HERE / "evidence_manifest.json").exists(), "Preserve sealed evidence"
    sources, seen, accounts, unknown, counts = {}, set(), [], [], []
    for name in STUDIES:
        folder = HERE.parent / name
        result_path = folder / "results.json"
        result = read(result_path)
        sources[str(result_path)] = sha(result_path)
        rows = result["accounts"] + result.get("failed_accounts", [])
        benches_seen = []
        for row in rows:
            run = Path(row["run_dir"])
            assert str(run) not in seen
            seen.add(str(run))
            cfg, state = read(run / "config.json"), read(run / "state.json")
            receipt = read(run / "backtest_tool_receipt.json")
            assert cfg["initial_cash"] == 10000
            assert cfg["evaluation_start_date"] == "2023-04-03" and cfg["end_date"] == "2026-09-30"
            assert cfg["leverage"] == 1 and cfg["us_cash_account"] and cfg["us_whole_shares"]
            assert cfg["research_account_return_basis"] == "net_price_return_excluding_all_cash_dividends"
            assert not any(e["kind"] in {"dividend", "cash_dividend"} for e in cfg["us_corporate_actions"])
            with sqlite3.connect((run.parents[1] / "strategy_store.db").as_uri() + "?mode=ro", uri=True) as db:
                db.row_factory = sqlite3.Row
                benches = [dict(r) for r in db.execute("SELECT * FROM bench_history WHERE artifact_id=?", (row["artifact_id"],))]
                assert tuple(db.execute("SELECT status FROM artifacts WHERE id=?", (row["artifact_id"],)).fetchone()) == ("disabled",)
            info = dict(study=name, policy=row["policy"], cost=row["cost"], run_dir=str(run), artifact_id=row["artifact_id"])
            for filename in ["config.json", "state.json", "backtest_tool_receipt.json"]:
                sources[str(run / filename)] = sha(run / filename)
            if row["status"] != "ok":
                assert state["status"] in {"failed", "failure"} and not benches
                assert receipt["bench_record"]["status"] == "skipped"
                info.update(calendar_cagr=None, max_drawdown=None, evidence="UNKNOWN_FULL_WINDOW", reason=row.get("failure_reason"))
                unknown.append(info)
                continue
            assert state["status"] == "success" and receipt["bench_record"]["status"] == "recorded"
            assert len(benches) == 1 and benches[0]["bench_type"] == "initial" and benches[0]["run_dir"] == str(run)
            assert abs(benches[0]["annual_return"] - row["native_annual_return"]) < 2e-6
            assert abs(benches[0]["max_drawdown"] - row["max_drawdown"]) < 2e-6
            equity_path = run / "artifacts/equity.csv"
            equity = pd.read_csv(equity_path, index_col=0, parse_dates=True, float_precision="round_trip")
            values = np.r_[10000., equity.equity.to_numpy()]
            cagr = float((values[-1] / 10000.) ** (365.25 / (equity.index[-1] - equity.index[0]).days) - 1)
            dd = float((values / np.maximum.accumulate(values) - 1).min())
            assert abs(cagr - row["calendar_cagr"]) < 1e-12 and abs(dd - row["max_drawdown"]) < 1e-12
            sources[str(equity_path)] = sha(equity_path)
            info.update(calendar_cagr=cagr, max_drawdown=dd, meets_50_25=cagr >= .5 and dd >= -.25, actual_initial_bench=benches[0])
            accounts.append(info)
            benches_seen.extend(benches)
        expected = result.get("actual_initial_bench_rows", result.get("actual_initial_benches"))
        assert len(benches_seen) == expected
        counts.append(dict(study=name, attempts=len(rows), completed=len(benches_seen), unknown=len(rows) - len(benches_seen)))
    assert len(seen) == 78 and len(accounts) == 74 and len(unknown) == 4
    assert not any(a["meets_50_25"] for a in accounts)
    consensus_path = HERE.parent / "macro_surprise_admission_native_20261112_v1/results.json"
    consensus = read(consensus_path)
    sources[str(consensus_path)] = sha(consensus_path)
    verification = dict(
        checked_at=datetime.now(timezone.utc).isoformat(), stage="read_only_native_evidence_reconciliation",
        studies=counts, attempts=78, completed_native_accounts=74, actual_initial_benches=74,
        accounts=accounts, unknown_accounts=unknown, source_file_hashes=sources,
        historical_consensus_rows=consensus["historical_consensus_rows"],
        initial_actual_measurements=consensus["actual_measurements"],
        explicit_unknown_surprises=consensus["explicit_unknown_surprises"],
        new_native_accounts=0, new_native_benches=0, independent_oos=False,
        goal_complete=False, production_eligible=False, orders_submitted=0, services_changed=0,
    )
    save(HERE / "verification.json", verification)
    chosen = [
        ("原基准", STUDIES[0], "baseline"),
        ("FOMC事件规则", STUDIES[0], "fomc"),
        ("通胀仓位上限", STUDIES[1], "inflation_cap"),
        ("滞胀仓位上限", STUDIES[1], "stagflation_cap"),
        ("公布后个股反应", STUDIES[2], "macro_response"),
        ("新闻覆盖度与文档语调", STUDIES[3], "mixed"),
        ("FOMC文本及个股反应", STUDIES[4], "text_response"),
        ("VIX与股票特征森林", STUDIES[5], "blend"),
        ("EPU新闻不确定性状态", STUDIES[6], "epu_switch"),
        ("通胀模型预测误差切换", STUDIES[7], "nowcast_switch"),
        ("GPR地缘新闻风险状态", STUDIES[8], "gpr_switch"),
        ("公司公告FinBERT语调", STUDIES[9], "text_blend"),
        ("公司公告语调变化", STUDIES[10], "text_blend"),
    ]
    lines = [
        "# 宏观事件与新闻：原生研究结果汇总", "",
        "宏观事件、新闻风险和公司文本已接入本地原生研究扩展。此次只读核对11个研究目录的78次真实账户尝试：74个完整账户、74条实际SQLite初始bench，另4个完整窗口结果UNKNOWN。包含重复基准、风险暴露和缺失掩码对照，不等于74个独立策略。此次新增账户与bench均为0。", "",
        "同口径：2023-04-03至2026-09-30、固定2022美国495股、初始USD10,000、无杠杆、整数股、原生现金结算、全部现金分红排除、原标准与双倍成本。下表为实际日历年化，区别于原生bench的252交易日年化。", "",
        "| 冻结规则 | 标准成本年化 | 最大回撤 | 双倍成本年化 | 最大回撤 |",
        "|---|---:|---:|---:|---:|",
    ]
    for label, study, policy in chosen:
        matches = {a["cost"]: a for a in accounts if a["study"] == study and a["policy"] == policy}
        assert set(matches) == {"standard", "stress"}, (study, policy)
        a, b = matches["standard"], matches["stress"]
        lines.append(f"| {label} | {a['calendar_cagr']:.2%} | {-a['max_drawdown']:.2%} | {b['calendar_cagr']:.2%} | {-b['max_drawdown']:.2%} |")
    lines += [
        "", "全部已完成账户均未达到年化50%、回撤不超过25%。FOMC事件规则相较基准小幅改善，尚不能证明独立超额收益；EPU/GPR降仓降低回撤但损失收益，必须同时看各原报告的固定预算对照。已观察过的股票池与窗口不是独立样本外。保留冻结失败，不按结果更改符号、窗口、权重或成本。", "",
        "## 尚缺的数据与研究边界", "",
        "- 真正的公布前一致预期仍为0条，已有168个初次公布数值不等于168个有效预期差。Cleveland历史模型预测是模型输出，不能冒充市场一致预期。下一步须先取得具名提供者、公布前快照及统一单位，才可研究超预期。",
        "- 日度名称匹配新闻仅41/42个抽样源日，不是连续全市场历史。文档语调不等于目标公司情绪；下一步先验证发布时间、去重、历史实体关联、政策或监管事件与公司的关系，再冻结新假设。",
        "- 共同宏观状态用于仓位与状态切换，不能强算横截面IC。个股反应与文本走Registry/factor_analysis，再经支持的SignalEngine和实际原生账户。注册本身不算回测。",
        "- 历史文件版本与当前哈希不认证历史首次可得时钟。原有未知持仓事件保持UNKNOWN，不把中止结果算零收益或缩短窗口报收益。本次没有新分红或公司行动采集。", "",
        "来源：[美联储声明及会议日历](https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm)、[BLS初次公布档案](https://www.bls.gov/bls/news-release/cpi.htm)、[GPR作者历史新闻风险资料](https://www.matteoiacoviello.com/gpr.htm)。来源方法不是本地交易规则的收益认证。", "",
        "## 实际运行证据", "",
        "[逐账户状态、原生净值重算和实际SQLite bench](verification.json)保存本次读回内容及来源文件哈希。各原始研究保留假设/config/SignalEngine/实际backtest/link/bench链和隔离克隆禁用记录；未知与失败记录均未改写。", "",
    ]
    for name in STUDIES:
        lines.append(f"- [{name}](../{name}/results.json)")
    (HERE / "README.md").write_text("\n".join(lines) + "\n")
    files = {str(p): sha(p) for p in HERE.iterdir() if p.is_file() and p.name != "evidence_manifest.json"}
    save(HERE / "evidence_manifest.json", dict(
        sealed_at=datetime.now(timezone.utc).isoformat(), files=files,
        source_file_hashes=sources, new_accounts=0, new_benches=0,
        completed_existing_native_accounts=74, existing_actual_initial_benches=74,
        unknown_existing_accounts=4, goal_complete=False,
    ))
    print("VERIFIED_MACRO_NEWS:78attempts/74complete/74actualbenches/4UNKNOWN;0newaccounts")


if __name__ == "__main__":
    main()
