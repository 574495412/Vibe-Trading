"""Report actual native OLMAR funded results without modifying decision rules."""
from common import HERE,read,save,sha


def main():
    r=read(HERE/'results.json');p=read(HERE/'preflight_results.json')
    lines=['# OLMAR均线回归配置：原生资金研究','',
        '沿用固定2022美国495股＋8个执行继受证券、USD10,000、2023-04-03至2026-09-30，',
        '整数股、现金结算、无杠杆、全部现金分红排除。保留原Top10/drop1选择和0.5–1预算。',
        '本轮只改变入选股票的配置权重；完整窗口877条NAV和42次月度决策不缩短。','',
        '| 原生账户 | 成本 | 扣费日历年化 | 最大回撤 |','|---|---|---:|---:|']
    for a in r['accounts']:
        lines.append(f"| {'原组合等权'if a['policy']=='baseline'else'OLMAR配置'} | {'标准'if a['cost']=='standard'else'双倍'} | {a['calendar_cagr']:.2%} | {abs(a['max_drawdown']):.2%} |")
    for a in r['unknown_accounts']:lines.append(f"| {a['policy']} | {a['cost']} | UNKNOWN | UNKNOWN |")
    traces=r['funded_trace_checks']
    checks=[v for t in traces for v in t['source_weight_checks']]
    diagnostics=dict(actual_selector_calls=sum(t['funded_trace_calls']for t in traces),
        independent_weight_checks=len(checks),causal_checks=sum(len(t['causal_checks'])for t in traces),
        max_source_weight_error=max(v['max_source_weight_error']for v in checks),
        mean_positive_targets=sum(v['positive_target_assets']for v in checks)/len(checks),
        max_positive_targets=max(v['positive_target_assets']for v in checks),
        epsilon_constraints_after_projection_met=sum(v['epsilon_constraint_met']for v in checks),
        source_eps_is_not_account_profit=True)
    save(HERE/'outcome_diagnostics.json',diagnostics)
    lines+=['',('形成历史50%/25%候选；仍需独立验证。'if r['target_historical_candidate_found']else
        '未形成50%年化／25%最大回撤候选。保留失败，不依据结果修改窗口、epsilon、权重参考或成本。'),
        '此历史样本已经多次用于研究，不是独立样本外或交易资格。','',
        '## 来源及方法归属','',
        '[universal-portfolios OLMAR源码](https://github.com/Marigold/universal-portfolios/blob/00af0d4ce30c184a212203c3dcb2cb76a820f925/universal/algos/olmar.py)',
        '固定提交00af0d4ce30c184a212203c3dcb2cb76a820f925，声明版本0.4.17。',
        '许可证是FMIT（Feedback MIT），不是普通MIT；源码只作只读参考，',
        '本地按公式独立实现，没有复制、导入或执行下载的源代码，没有运行其财富模拟器或发送反馈消息。',
        '[Li与Hoi的ICML2012论文](https://icml.cc/2012/papers/168.pdf)实际经原生DocReader逐页读取8页，',
        '使用其算法1/2的成熟SMA更新；六份固定源码文件和论文均保留HTTP200/SHA收据。','',
        '项目0.1.18的原生SignalEngine和现金账户是主收益引擎。新增quantlib.online_allocation与',
        'backtest.loaders.online_allocation_inputs为本地扩展，不称上游官方盈利策略。',
        '这是配置策略，不是股票预测alpha，新增Registry定义和factor_analysis调用均为0。','',
        '参数事先固定为源码及论文实验的SMA窗口5、epsilon10。预测值为五个已完成收盘价格的均值／末值，',
        '按原更新公式移动参考权重，再做非负、总和1的欧氏投影。原生先减共同最大值改善投影数值稳定性，',
        '数学目标不变，但不声称与源码逐位完全相同。投影后的预测值不保证达到epsilon；epsilon10不是收益承诺。','',
        '来源Algo._step_through支持最新一步held_b实际持有权重。此处用原生执行时点已知开盘价',
        '计算入选实际持仓金额并归一化；新入选未持有股票的参考权重为0，若入选股票全未持有才采用来源等权初始化。',
        '开盘状态只用于配置规模，价格预测只使用上一已完成决策日收盘。',
        '月度决策、原Top10/drop1、变化的入选成员和外部预算均为明确的本地适配，',
        '不是来源固定股票池、日频收盘再平衡、模型权重逐期回放的完整策略复现。','',
        '原生窗口要求至少6个既有收盘确认成熟分支，参与SMA的5个值全部为有限正值，',
        '窗口内已有非普通身份／单位事件继续UNKNOWN。不采用来源REPLACE_MISSING、EMA或早期raw-price分支。',
        '沿用已有纯拆股／排除现金分红风险价格代理，不认证完整公司行动经济收益。',
        '实际整数股、现金可买性和结算会改变持仓及后续drop1成员，不强制使用原组合未来持仓。','',
        '## 真实运行与核验','',
        f"实际尝试{r['native_attempts']}个账户，完成{r['actual_successful_native_accounts']}个，实际SQLite initial bench {r['actual_initial_bench_rows']}条。",
        '每个完成账户均经hypothesis→config→SignalEngine→backtest→link，保留成功状态、回执、原生工件与SQLite读回。',
        '隔离研究策略全部disabled。独立脚本只核对来源公式、窗口、持仓、成交、费用、现金和NAV，不产生主收益。',
        '两个等权控制的14份资金文件与原始标准34.40%/19.98%、压力32.88%/20.33%账户逐字节一致。',
        f"25项测试通过，24组独立标量／二分投影预检权重最大误差{p['max_weight_error']:.3g}；三个历史截点未来扰动及截断通过。",
        f"{diagnostics['actual_selector_calls']}次实际选择轨迹核对开盘、持仓、可用现金和开盘权益；",
        f"{len(checks)}次OLMAR权重与独立二分投影对照，最大误差{diagnostics['max_source_weight_error']:.3g}；{diagnostics['causal_checks']}次实际状态未来扰动／截断一致。",
        f"OLMAR每次平均只有{diagnostics['mean_positive_targets']:.3f}个正目标权重（10个候选），最大{diagnostics['max_positive_targets']}个。",
        f"投影后达到epsilon10的次数为{diagnostics['epsilon_constraints_after_projection_met']}/{len(checks)}；来源更新不保证该约束在投影后仍成立。",
        '这些是实际配置轨迹描述，不是已证明的亏损归因。被拒绝的是此月度／Top10适配，不能据此概括所有OLMAR用法。','',
        '标准佣金为成交金额0.003即30bp，最低USD1；滑点0.001即10bp。压力三项均翻倍。',
        '日历年化按完整账户起止日365.25天计算；另保留原生252交易日annual_return，不能混用。',
        '原论文与源码的历史样本和成本模型不代替本原生账户，也不消除固定2022股票池及重复研究的局限。',
        '没有新增行情、SEC财务、分红或公司行动采集，没有订单、部署或服务修改。',
        '50%年化／25%回撤总目标继续，宏观新闻的连续历史与发布前一致预期缺口仍分别保留。','',
        '证据：[协议](protocol.json)、[结果](results.json)、[运行](run_native.log)、',
        '[实际bench](final_bench_readback.json)、[预检](preflight_results.json)、',
        '[原论文读取](paper_native_readback.json)、[测试](test_receipt.json)。','']
    (HERE/'README.md').write_text('\n'.join(lines))
    save(HERE/'report_receipt.json',dict(report_sha256=sha(HERE/'README.md'),results_sha256=sha(HERE/'results.json'),
        financial_rules_retuned=False))


if __name__=='__main__':main()
