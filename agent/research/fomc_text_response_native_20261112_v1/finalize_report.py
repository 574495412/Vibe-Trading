"""Report completed native evidence without changing frozen hypotheses."""
from common import HERE,read,save,sha


def main():
    r=read(HERE/'results.json');field=read(HERE/'native_field_audit.json');arithmetic=read(HERE/'independent_verification.json')
    assert r['actual_successful_native_accounts']==r['actual_initial_bench_rows']==8
    assert len(r['matched_baseline_checks'])==2 and all(c['equity_positions_targets_exact_equal'] for c in r['matched_baseline_checks'])
    assert '36 passed' in (HERE/'tests_source_formats.log').read_text()
    names=dict(baseline='原始多因子基准',text_response='文本新颖度加权反应',unweighted_response='同窗口不加权对照',blend='75/25 评分组合')
    by={(a['policy'],a['cost']):a for a in r['accounts']}
    lines=['# FOMC 声明文本变化与股票反应研究','','本轮完成原生研究，但没有找到年化至少 50%、最大回撤不超过 25% 的新候选。',
           '原基准保留，文本加权与评分组合的失败冻结。','',
           '| 固定规则 | 标准成本扣费年化 | 最大回撤 | 压力成本扣费年化 | 最大回撤 |',
           '|---|---:|---:|---:|---:|']
    for policy in ['baseline','text_response','unweighted_response','blend']:
        a,b=by[policy,'standard'],by[policy,'stress']
        lines.append(f"| {names[policy]} | {a['calendar_cagr']:.2%} | {-a['max_drawdown']:.2%} | {b['calendar_cagr']:.2%} | {-b['max_drawdown']:.2%} |")
    lines += ['', '账户统一采用 2023-04-03 至 2026-09-30、USD10000、固定 2022 年 US495 股票池，',
              '无杠杆、排除全部现金分红、原生整股和现金结算。标准成本为成交额 30bp／最低 $1，',
              '加单边 10bp 滑点；压力成本全部加倍。月度 Top10／dropout1 和自适应仓位不变。',
              '文本与不加权对照使用完全相同的有限评分资格和事件窗口；直接因子资格可能比原基准少，',
              '所以与原基准的差异不能全归因于文本。评分组合保持原基准资格，75/25 是评分百分位',
              '权重，不能解释为两个独立账户收益的资金加权平均。','',
              '统计方法参考 [美联储 2015 年说明](https://www.federalreserve.gov/econresdata/notes/feds-notes/2015/semantic-analysis-of-the-FOMCs-postmeeting-statement-20150930.html)。',
              '研究原始 FOMC 声明中相邻文件的词频向量余弦相似度，用 log(N/df) 降低常见词权重。',
              '本地在每份声明公布时只用截至该份的文本前缀计算 TF-IDF，新颖度为 1−余弦相似度；',
              '未来声明不会重估过去权重。小写 ASCII 字母词、无词干化、无短语拼接和无停用词表，',
              '属于明确的预处理适配，不能声称完整复现原文语义模型。也不声称识别鹰鸽、情绪或超预期。','',
              '38 份声明包括 2022 年完整热身历史，37 份具有已知文本权重。使用原始 HTML 公布时刻加',
              '一小时的处理假设；先等待从可用时刻起五个 XNYS 收盘观察完整，再计算股票相对 SPY 的',
              '四个收盘到收盘区间价格反应。它不包含从公告瞬间开始的完整日内冲击。股票价格采用',
              '继承的纯拆股单位指数，SPY 采用原始 close，均不新增普通现金分红调整。缺价或跨越',
              '非普通事件的反应窗口未知。过去 365 个日历日内至少两个有效事件才生成加权均值。','',
              '数据捕获新增七份 2022 年声明与一份方法网页，其余复用原始来源；没有新公司行动或行情',
              '请求。两份 2026 年声明将投票放在开头，初版解析器明确拒绝；在任何因子诊断及账户',
              '结果之前增加原生格式支持，排除投票与媒体／实施说明，保留全部事件。初始失败完整保存。','',
              '论文提供的是描述性文本统计方法，没有发布这里的交易规则。将文本变化作为过去一年',
              '股票反应的权重、月度组合及 75/25 评分组合，均为事先冻结的本地研究假设。',
              '发现阶段阅读的 GitHub 文本分析项目只提供探索性结果，没有采用其代码、模型或收益。','',
              '| 本轮 21 日前瞻诊断 | IC 均值 | IR | 正 IC 比例 | 综合门槛 |',
              '|---|---:|---:|---:|---|']
    for g in r['predictive_gates']:
        lines.append(f"| {names[g['factor']]} | {g['ic_mean']:.5f} | {g['ir']:.4f} | {g['positive_ratio']:.2%} | {'通过' if g['passed'] else '未通过'} |")
    lines += ['', '文本加权的 IC 高于同窗口不加权对照，但 IR 未达到 0.5，完整净收益也不及基准。',
              '12 组原生 factor_analysis 覆盖四个评分及全样本／前后半段。21 日前瞻标签不是账户',
              '持有期，样本分段不构成独立样本外验证；本轮新标签的诊断不覆盖或改写旧研究结论。','',
              f"36 项测试通过。独立 lxml 解析核对 {arithmetic['source_documents']} 份原文、{arithmetic['independent_lxml_tokens']} 个词，",
              f"核对 {arithmetic['stock_event_response_states']} 个股票事件状态、{arithmetic['stock_decision_moment_cells']} 个聚合单元；",
              '文本权重最大绝对误差约 2.64e-16，反应与聚合误差为零。未来文本／价格扰动和历史截断',
              '不改变过去评分。输入适配前的原报价与旧字段逐字符串保留。',
              f"另核对 83160 个准备评分值及 {field['native_score_field_cells_verified']} 个实际原生加载字段，确认八个",
              'SignalEngine 使用对应的新字段，未误用旧组合的同名评分。原生 CSV 默认浮点解析',
              '合同保持不变。两个原基准净值、持仓与目标均与此前逐单元完全相等。','',
              '八个完整原生账户均有真实成功状态和唯一 SQLite initial bench；假设、配置、脚手架、',
              'SignalEngine、真实子进程回测、结果链接和 bench 读回均有工件。实际现金、成交、',
              '企业行动、持仓和目标经过独立核对。九个隔离研究注册副本已通过原生 API 禁用。',
              '报告中的旧键名适配错误也被保留并修正，没有因此重跑或修改金融账户。','',
              '结论只适用于这个固定样本、窗口和费用合同。保留所有失败，不翻转因子、不调整文本',
              '窗口／阈值／权重，也不降低费用挽救本批次。更广的 50%／25% 目标继续未完成。',
              '没有独立样本外、纸面或实盘认证，没有订单、部署或运行服务变更。','',
              '证据：[protocol.json](protocol.json)、[results.json](results.json)、',
              '[independent_verification.json](independent_verification.json)、[native_field_audit.json](native_field_audit.json)、',
              '[evidence_manifest.json](evidence_manifest.json)。']
    (HERE/'README.md').write_text('\n'.join(lines)+'\n')
    milestone=dict(native_accounts=8,actual_initial_benches=8,native_factor_analysis_calls=12,tests_passed=36,source_documents=38,completed_windows=37,exact_original_controls=2,isolated_clones_disabled=9,new_candidate=r['selected_new_candidate'],broader_goal_complete=False,source_hypotheses_not_retuned=True,results_sha256=sha(HERE/'results.json'))
    save(HERE/'milestones.json',milestone)
    save(HERE.parent/'multifactor_50_rd_20261111_v1/progress_fomc_text_20261112.json',dict(**milestone,study=str(HERE),milestones_sha256=sha(HERE/'milestones.json')))
    print(milestone,flush=True)


if __name__=='__main__':main()
