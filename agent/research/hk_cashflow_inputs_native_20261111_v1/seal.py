"""Seal source intake, clock and native-factor evidence."""
from pathlib import Path

from common import HERE,ROOT,read,save,sha


def main():
    runtime=HERE/"runtime"
    admitted=read(HERE/"admitted_statements.json")
    raw=[r for r in admitted["rows"] if r["status"]=="admitted_issuer_year"]
    assert len(admitted["rows"])==70 and len(raw)==67
    assert sum(r["cashflow"]["capex_scope"]=="cash_pp_and_e" for r in raw)==19
    files={HERE/name for name in ("protocol.json","factor_protocol.json","admitted_statements_initial.json",
                 "admitted_statements.json","source_review.json","collect_metadata.py","collect_wide.py",
                 "capture_statements.py","capture_shares.py","supplement_annual.py","admit.py","screen.py",
                 "freeze_factors.py","seal.py","tests.log")}
    archive=runtime/"owner_sources"
    archive.mkdir(exist_ok=True)
    paths=[ROOT/"agent/backtest/loaders/hk_annual_cashflow_inputs.py",
           ROOT/"agent/src/factors/zoo/core/equity_operating_cash_yield.py"]
    for path in paths:
        snap=archive/path.name
        snap.write_bytes(path.read_bytes())
        files.add(snap)
    metadata={}
    for name in ("metadata_v1","metadata_wide_v1"):
        artifact=runtime/name/"metadata.json"
        files.add(artifact)
        for row in read(artifact):
            if row["status"]=="metadata_captured":
                metadata[row["symbol"]]=row
    assert len(metadata)==10
    for row in metadata.values():
        for path,digest in row["sources"].items():
            assert sha(path)==digest
    counts={}
    for label in ("statements","shares"):
        count=0
        for stage in sorted(runtime.glob(label+"_*")):
            receipts=stage/"captures.json"
            files.add(receipts)
            queue=stage/"source_queue.json"
            if queue.exists():
                files.add(queue)
            for row in read(receipts):
                if label=="statements" and row["status"]=="pages_captured":
                    file=Path(row["evidence_file"])
                    assert sha(file)==row["evidence_sha256"]
                    detail=read(file)
                    assert detail["source_sha256"]==row["source_sha256"] and detail["total_pages"]>=row["selected_page_count"]
                    files.add(file)
                    count+=1
                if label=="shares" and row["status"]=="captured":
                    for key,checksum in (("pdf","sha256"),("pages","pages_sha256")):
                        assert sha(row[key])==row[checksum]
                        files.add(Path(row[key]))
                    count+=1
        counts[label]=count
    assert counts==dict(statements=69,shares=70),counts
    supplements=read(HERE/"supplemental_admissions.json")
    assert supplements["original_frozen_statement_sha256"]==sha(HERE/"admitted_statements.json")
    assert len(supplements["rows"])==3 and not supplements["current_frozen_accounts_used_these_rows"]
    files.add(HERE/"supplemental_admissions.json")
    files.add(HERE/"recover_fields.py")
    files.update((runtime/"source_recovery_2019_v1").glob("*.json"))
    recovered=read(runtime/"source_recovery_2019_v1/receipt.json")
    assert recovered["status"]=="recovered_annual_pages"
    assert sha(recovered["evidence_file"])==recovered["evidence_sha256"]
    stage=runtime/"factors_v1"
    files.update(stage/name for name in ("factor_receipts.json","review.json","issuer_months.json",
                                        "baseline.csv","raw_ocfy.csv","ocfy_blend.csv"))
    for result in read(stage/"factor_receipts.json"):
        directory=Path(result["result"]["output_dir"])
        assert sha(directory/"group_equity.csv")==result["group_sha256"]
        files.update(directory/name for name in ("ic_series.csv","ic_summary.json","group_equity.csv"))
    assert len(read(stage/"factor_receipts.json"))==18
    files.update((runtime/"source_methods").glob("*"))
    files.update(HERE.glob("*.log"))
    doc=HERE/"README.md"
    doc.write_text("""# 港股现金流估值数据补录

固定港交所 2019 年末 50 股名单。首批选取其中 10 家公用事业和工商企业，逐家核对 2019–2025 财年的公告时点、合并经营现金流、年度币种及年末股本。完成 70 份年度原始 PDF 的抓取和字段页留存，及 70 份 12 月股本月报的原文封存。多个年度版本分别核对。年度 PDF 保留原始链接、整文件摘要和字段页文本，股本月报保留原始 PDF。

首次冻结时，67 个公司年度取得可用经营现金流和已发行普通股。随后恢复一项中断的原始下载，并核对两项跨行标题，另补齐三个公司年度。当前原生因子检验和账户使用先前冻结的 67 项，三项后补数据独立保存。19 项取得单列的物业、厂房及设备现金支出，另有 7 项固定资产现金支出和 5 项合并资产支出，三种口径分别保留。年末已发行普通股以港交所月报第二部分为准，新式表格同时保留库存股和扣除库存股数。分母使用名义收盘价乘以已发行普通股，属于已披露股本代理。

把年度财报和股本月报两个披露时点中较晚者延迟一小时，作为本地可用时点。人民币及美元现金流按当时已公布的港元汇率换算。财报过期、缺报价或跨越未解决的股本单位事件时保留缺失。当前收集版本保留历史披露时钟，历史 API 版本仍不可完整复原。

用 69 次真实月末决策、每次 8–10 只共同有效股票完成 18 次原生因子检验，主标签为次月末总回报代理，次标签为非重叠 63 交易日。独立扰动未来公布的财务值后，较早日期的输入结果一致。原始经营现金流收益率全期次月秩 IC 为 0.0283，2024 年起历史回放为 0.0066。全期组合 IC 为 0.0950，历史回放为 0.0715。预测力未通过冻结门槛。

Ceta 的公开文章和固定 GitHub 代码提供了港股现金流排序参考。该研究的年度调仓、价格指数基准、市场数据和按退出时可用报价汇总的处理，与本地月度现金账户口径不同。本地账户结果单独链接。
[Ceta 文章](https://blog.cetaresearch.com/fcf-yield-screen-backtest-hong-kong-stocks/) · [Ceta 固定提交](https://github.com/ceta-research/backtests/blob/cfd2b6d099e0029a7b2d311c3719786e75baf8eb/fcf-yield/backtest.py)

[公司年度来源](admitted_statements.json) · [原生因子检验](runtime/factors_v1/factor_receipts.json) · [账户研究](../hk_cashflow_value_native_20261111_v1/README.md) · [封存](completion.json)
""")
    files.add(doc)
    digests={str(f.relative_to(HERE)):sha(f) for f in sorted(files)}
    save(HERE/"completion.json",dict(stage_complete=True,broader_goal_complete=False,
        annual_originals_hashed=counts["statements"]+1,raw_december_share_returns=counts["shares"],
        admitted_issuer_years=len(raw),supplemental_issuer_years=3,fully_reviewed_issuer_years=70,strict_cash_pp_and_e_issuer_years=19,native_factor_analysis_calls=18,
        sha256=digests))
    assert all(sha(HERE/f)==digest for f,digest in read(HERE/"completion.json")["sha256"].items())
    print("SEALED_INPUTS",len(digests),flush=True)


if __name__=="__main__":
    main()
