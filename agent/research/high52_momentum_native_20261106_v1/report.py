"""Publish audited native results, retaining failures and source differences."""

from freeze import HERE, ROOT, read, save, sha


def main():
    v = read(HERE / "verification.json")
    ix = {(r["market"], r["name"], r["cost"], r["claim"]): r for r in v["accounts"]}
    lines = [
        "# 52周高点与动量组合：原生港美股研究",
        "",
        "本轮没有找到同时满足“显著超过当前组合及强基准、最大回撤不超过35%”的方案。48个原生账户情景中44个完成并核对真实bench，4个因HOLX并购权益未建模而未知。港股52周高点单因子改善了当前组合的历史收益和回撤，但压力成本下未超过2800，不能据此宣布达成目标。",
        "",
        "用户未指定“明显优于”的数值，本批在新账户收益产生前冻结为：标准/压力成本、未知股息应收毛额/零估值四种情景，日收盘最大回撤均≤35%，日历年化净收益均至少领先当前组合及同市场强基准5个百分点。美股强基准为QQQ，港股为2800；美元与港元账户不混排。没有前向盈利、样本外或IC达标门槛。",
        "",
        "## 同条件历史比较",
        "",
        "下表标准/压力收益采用未知股息应收毛额估值、不可再投资的情景。完整零估值结果在verification.json。CAGR统一用365.25/(末日−首日)；原生252交易日年化另行保留，bench不冒充日历CAGR。各组内对照均重跑同一条件，不拼接旧收益。",
    ]
    for market, title, names in [
        ("US", "美股：USD10,000；2023-04-03—2026-09-30", ["COMBO", "HIGH", "MOM", "INCUMBENT", "QQQ", "MTUM", "SPY"]),
        ("HK", "港股：HKD100,000；2025-01-02—2026-09-30", ["COMBO", "HIGH", "MOM", "INCUMBENT", "2800"]),
    ]:
        labels = {
            "COMBO": "52周高点＋12–1动量",
            "HIGH": "52周高点单因子",
            "MOM": "12–1动量单因子",
            "INCUMBENT": "现有QUAL/MTUM各50%" if market == "US" else "现有十股风险动量",
            "QQQ": "QQQ",
            "MTUM": "MTUM",
            "SPY": "SPY",
            "2800": "2800全仓目标",
        }
        lines += [
            "",
            "### " + title,
            "",
            "| 方案 | 标准净CAGR | 压力净CAGR | 标准最大回撤 | 标准平均股票仓位 |",
            "|---|---:|---:|---:|---:|",
        ]
        for name in names:
            a, b = ix[(market, name, "standard", "gross")], ix[(market, name, "stress", "gross")]
            if not a["complete"] or not b["complete"]:
                lines.append(f"| {labels[name]} | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN |")
                continue
            lines.append(
                f"| {labels[name]} | {a['calendar_cagr']:.2%} | {b['calendar_cagr']:.2%} | {abs(a['max_drawdown']):.2%} | {a['average_gross']:.2%} |"
            )
    lines += [
        "",
        "港股52周高点单因子在四种情景下均高于当前组合：标准/毛额年化15.03%，压力/毛额12.18%；标准/零估值12.41%，压力/零估值8.92%。对应最大回撤6.43%、7.16%、6.48%、7.99%。但相对2800，标准/毛额仅领先0.91个百分点，压力/毛额落后1.31个百分点；不是稳定的强基准超额。平均股票仓位约36%，不能将80%目标仓位当成实际投入。",
        "",
        "美股组合标准/毛额年化−0.69%，压力/毛额−6.56%；单纯12–1动量标准/毛额17.20%，低于QQQ27.29%和现有组合22.86%。不能用单因子IC正值代替净收益。现金结算、整股/整手及目标变化共同影响持仓；本批没有额外反事实实验，不能把全部差距都归因于现金拖累。",
        "",
        "## 来源、规则和实现边界",
        "",
        "- 原作者[George与Hwang论文](https://www.bauer.uh.edu/tgeorge/papers/gh4-paper.pdf)：当期价格相对过去一年高点的接近度。原文多空、重叠六个月持有；本批明确采用长期多头现金账户适配，不声称复现论文收益。32页通过原生read_document逐页提取，方法页另外核对。",
        "- 复用原生注册表academic_high52w和core_momentum_252_21，没有为相同公式另造“新因子”。高点输入为日度调整总回报序列，252个交易日最高收盘；与原文价格高点、12自然月窗口有差异。组合使用两因子截面百分位排名均值，权重各50%，同分按代码。美股前10只等权总目标100%；港股前3只等权总目标80%。月末收盘决策，次交易日开盘执行，无额外止损或择时。",
        "- 美股固定2022发行人池，498个发行人去除3个多上市股份类别后495只；每月实际合格471–494只，保留时点生命周期与缺失输入。不是完整动态美国股票市场。港股固定2017十股池，不等于恒生质量增长低波指数或全港股研究。",
        "- [GitHub high52项目](https://github.com/martkling6/high52-momentum-backtester)仅补充阅读README，发现其自身声明探索性股票池与月度成本近似；未运行或移植该引擎，未用其宣称收益。此补充阅读发生于冻结之后，不改变本批规则。",
        "- 美股费用30/60bp、最低1/2美元，滑点10/20bp；港股全包研究费用50/100bp、最低15/30港元，滑点10/20bp。美股分红为税前模型，港股不另设预扣，现金不生息。整股/指定整手、卖出优先、仅可用已结算资金、无借贷、期末有成本清仓。美股未检验容量；港股保留前日成交量0.1%失败即阻断。",
        "- 港股历史整手仍是当前表和部分日期证据的条件性模型；未知股息付款日不可虚构可用现金。已查到HKEX历史权益数据目录，但本次链接抓取返回404，未取得完整付息/整手历史，不虚构已补齐。",
        "",
        "## 修复与未知记录",
        "",
        "原生high52w曾用带epsilon分母的通用safe_div，使同为新高的股票产生依赖名义价格的伪排名，改变拆股单位也可能改变排序。本轮改为仅对有效正价格作精确除法，保留真实并列；新增不同价格尺度、拆股单位不变性、无效价格和完整窗口测试。在看到任何新账户收益前修复，旧冻结协议和修复前输入清单保留，参数不变。",
        "",
        "美股HIGH四情景在2026-04-07持有HOLX时触发UNRESOLVED_MATERIAL_ACTION。发行人[交割公告](https://www.hologic.com/about/press-release/blackstone-and-tpg-complete-acquisition-hologic)确认每股76美元现金及最高3美元非交易或有权利；冻结账户尚未定义其可用现金时点和或有权益估值。不能把79美元直接入账，亦不能事后删除HOLX。四个失败记录及缺失bench状态原样保留。",
        "",
        "首次编排因冻结费用字段为字符串而在回测前停止，main_v1保存设置失败；修正类型解析后main_v2实际执行48次。首次核验发现bench没有total_return字段，改为直接对照其真实annual_return/max_drawdown/sharpe字段；总收益另由净值核对。没有删除失败日志或改收益规则。",
        "",
        "## 核验与交付",
        "",
        f"- {v['complete']}条真实bench、{v['nav_rows']:,}行每日净值、{v['fills']:,}笔成交完成逐日权益/可用现金、费用、滑点、整股/整手和目标核对；并直接读取SQLite核对bench指标。4个未完成账户没有伪造全期收益。",
        "- 原生factor_analysis完成港美两市场三个特征/组合的IC和分组收益诊断。20,636个有效月度股票观测逐项核对两个因子和选股，509项因果不变性检查通过；这些不是额外策略收益。",
        "- 17项相关测试通过（132条既有pandas警告）；Ruff与diff检查通过。策略生命周期通过原生API记录：未达本批替代门槛的候选禁用并保留bench；未知记录保持探索。因子未被当作普适无效，也未审批上线。",
        "- 本轮没有修改模拟盘策略配置，没有下单或部署。主目标仍未达成。",
        "",
        "审阅入口：[协议](protocol.json)、[输入核验](input_verification.json)、[完整结果](verification.json)、[生命周期](lifecycle_summary.json)、[证据散列](seal.json)。本地大体积输入与原生运行产物保留，Git忽略不等于删除。",
        "",
        "复现（从仓库根目录，使用当前冻结输入；新的batch目录不得已存在）：",
        "",
        "```sh",
        ".venv/bin/python agent/research/high52_momentum_native_20261106_v1/run_native.py --batch replication_v1",
        "```",
        "",
        "当前verify.py固定核验main_v2，重跑结果不自动替代本次报告。原始来源重新下载可能改变版本，不能覆盖本批冻结数据。",
    ]
    (HERE / "README.md").write_text("\n".join(lines) + "\n")
    files = [f for f in HERE.iterdir() if f.is_file() and f.name != "seal.json"]
    files += [ROOT / "agent/src/factors/zoo/academic/high52w.py", ROOT / "agent/tests/factors/test_high52w_ties.py"]
    for folder in [HERE / "runtime/main_v2", HERE / "runtime/main_v1"]:
        files += [f for f in folder.iterdir() if f.is_file()]
    for row in v["accounts"]:
        run = __import__("pathlib").Path(row["run_dir"])
        for rel in [
            "config.json",
            "research_provenance.json",
            "code/signal_engine.py",
            "data_bridge.yaml",
            "backtest_tool_receipt.json",
            "bench_readback.json",
            "artifacts/equity.csv",
            "artifacts/metrics.csv",
            "artifacts/fills.jsonl",
            "artifacts/target_positions.csv",
            "artifacts/cash_account_journal.json",
            "artifacts/corporate_action_journal.json",
            "artifacts/cash_receivables.json",
        ]:
            f = run / rel
            if f.exists():
                files.append(f)
    save(
        HERE / "seal.json",
        {
            "sha256": {str(f): sha(f) for f in sorted(set(files))},
            "source_inputs_bound_by_prepared_and_protocol": True,
            "goal_achieved": False,
            "native_runs": 48,
            "orders_submitted": 0,
        },
    )
    print("Report and evidence seal written", len(set(files)))


if __name__ == "__main__":
    main()
