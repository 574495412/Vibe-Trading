"""Durable report of native evidence; no new experiment or tuning."""
from common import HERE,read,save,sha


def main():
    r=read(HERE/'results.json');engine=read(HERE/'engine_input_audit.json')
    assert r['actual_successful_native_accounts']==r['actual_initial_bench_rows']==10
    assert len(r['matched_baseline_checks'])==4
    assert all(c['equity_positions_targets_exact'] for c in r['matched_baseline_checks'])
    assert '75 passed' in (HERE/'tests_reconciled.log').read_text()
    names={'baseline':'原始自适应基准','full':'原始满仓对照','cumulative_rsi':'累计 EMA RSI2','rsi30_control':'EMA RSI2、不加 VIX','vix_rsi':'EMA RSI2＋VIX 门控'}
    by={(a['policy'],a['cost']):a for a in r['accounts']}
    lines=['# 固定源码的累计 RSI 与 VIX 门控研究','','本轮完成原生研究流程，但没有找到年化至少 50%、最大回撤不超过 25% 的新候选。',
           '这是本地独立数学实现及股票篮子适配，不是上游官方盈利策略或 Connors 原书的完整复现。','',
           '| 规则 | 标准成本扣费年化 | 最大回撤 | 压力成本扣费年化 | 最大回撤 |',
           '|---|---:|---:|---:|---:|']
    for p in ['baseline','full','cumulative_rsi','rsi30_control','vix_rsi']:
        a,b=by[p,'standard'],by[p,'stress']
        lines.append(f"| {names[p]} | {a['calendar_cagr']:.2%} | {-a['max_drawdown']:.2%} | {b['calendar_cagr']:.2%} | {-b['max_drawdown']:.2%} |")
    lines += ['', '统一账户窗口为 2023-04-03 至 2026-09-30、USD10000、固定 2022 年 US495 股票池，',
              '无杠杆、全部现金分红排除、原生整股和现金结算。标准成本为成交额 30bp／最低 $1，',
              '加单边 10bp 滑点；压力成本全部加倍。源策略每日判断，两个原组合对照仍按月换仓，',
              '这是明确的策略区别。新旧四条对照的净值、持仓和目标均逐单元完全一致。', '',
              '锁定 [TuringTrader 源码](https://github.com/fbertram/TuringTrader/blob/ee138f80bb9d4658fe3ebf03db9fb100e3f70a50/BooksAndPubs/Connors_ShortTermTrading.cs)',
              '与 v1 指标实现后发现：该 RSI 使用价格差、普通 EMA 系数 2/3，而非 Wilder RSI。',
              '本地保留源码阈值：累计两日 RSI<35，或股价 RSI<30 且 VIX RSI>90、VIX 开盘高于前一',
              '美股交易日收盘；入场还要求股价>SMA200，持有后 RSI>65 退出。没有重新调参。', '',
              '原源码交易 SPY 并在当根收盘成交；本地明确改为最多十只股票、入场价≥$5、先按较低 RSI 排序，',
              '保留真实已成交股数直到退出，新仓只使用真实可用现金。股票及 VIX 日值保守建模为纽约时间',
              '17:15 可用，下一实际 XNYS 开盘执行。源数据当前历史版本、发布时间缓冲、固定股票池、',
              '200 个连续有效观察及非普通事件重置均属于披露的适配，不能称历史实时订阅或原书复现。', '',
              '原生 funded-state 接口仅新增可分离的待卖交付股数信息；没有新的法律权利或现金假设。',
              '交付日目标保护交付股数，现有引擎还会限制整只子证券在当日交易，包括原有持仓。',
              '次日交付股出售仍由原生所有者处理；目标不等于成交，未结算卖出资金不用于当天新买入。', '',
              '75 项相关测试通过。独立标量核对 839025 个股票日状态、725178 个完整指标状态和1695个',
              'VIX 状态；最大 RSI 误差约 2.84e-14。已验证历史截断和未来扰动不改变过去特征。',
              '两个 Registry 特征各做 1／5／21 日标签及全样本／前后半段诊断；标签间隔不等于持有期。',
              '初次准备报价时遇到原文件合法空行，失败记录保留；仅修正输入核对后重做诊断，',
              '共执行 36 次 factor_analysis，覆盖 18 项唯一诊断，81 个原始诊断文件字节相同。', '',
              '| 特征 | 前瞻日数 | IC 均值 | IR | 正 IC 比例 | 原生预测门槛 |',
              '|---|---:|---:|---:|---:|---|']
    for g in r['predictive_gates']:
        lines.append(f"| {g['factor']} | {g['horizon']} | {g['ic_mean']:.5f} | {g['ir']:.4f} | {g['positive_ratio']:.2%} | {'通过' if g['passed'] else '失败'} |")
    lines += ['', f"实际原生引擎另核对 {engine['native_input_feature_cells_verified']} 个输入字段值、{engine['retained_name_sessions_checked']} 个保留持仓状态，",
              '确认没有用旧字段替代新输入，也没有在持有期间每日重新均分持仓。', '',
              '| 标准成本规则 | 实际成交数 | 实际手续费 | 模型滑点额 | 平均已关闭持有 bar |',
              '|---|---:|---:|---:|---:|']
    for p in ['cumulative_rsi','rsi30_control','vix_rsi']:
        a=by[p,'standard'];lines.append(f"| {names[p]} | {a['fill_count']} | ${a['fees']:.2f} | ${a['modeled_slippage']:.2f} | {a['average_closed_trade_holding_bars']:.1f} |")
    lines += ['', 'VIX 门控降低本轮换手和损失，但没有实现目标；低换手不等于新增有效收益。',
              '上述成本来自真实回测成交，不是移除手续费后的反事实账户。保留预测失败、完整经济失败、',
              '初始测试失败与准备失败；不以换 RSI 算法、调阈值、改费用或增加杠杆挽救本批次。', '',
              '10 个完整账户均经 hypothesis／config／scaffold／supported SignalEngine／真实回测子进程／',
              'link／SQLite initial bench；现金、持仓、企业行动、目标和实际成交有独立核对。',
              '12 个隔离的研究注册副本均通过原生 API 禁用。无样本外认证、纸面观察或实盘结论，',
              '没有订单、部署或运行服务变更。更广的 50%／25% 目标保持未完成。', '',
              '证据：[results.json](results.json)、[protocol.json](protocol.json)、',
              '[independent_verification.json](independent_verification.json)、[engine_input_audit.json](engine_input_audit.json)、',
              '[evidence_manifest.json](evidence_manifest.json)。先前宏观及新闻失败见',
              '[30 账户汇总](../macro_news_research_summary_20261112_v1/README.md)。']
    (HERE/'README.md').write_text('\n'.join(lines)+'\n')
    milestone=dict(stage='completed_frozen_source_research',native_accounts=10,actual_initial_benches=10,unique_factor_diagnostics=18,executed_factor_analysis_calls=36,tests_passed=75,exact_original_controls=4,isolated_clones_disabled=12,new_candidate=r['selected_new_candidate'],broader_goal_complete=False,source_rules_not_retuned=True,results_sha256=sha(HERE/'results.json'))
    save(HERE/'milestones.json',milestone)
    save(HERE.parent/'multifactor_50_rd_20261111_v1/progress_connors_vix_20261112.json',dict(**milestone,study=str(HERE),milestones_sha256=sha(HERE/'milestones.json')))
    print(milestone,flush=True)


if __name__=='__main__':main()
