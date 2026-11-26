"""Completed native quarterly revenue research;no new rule selection."""
from common import HERE,read,save,sha


def main():
    r=read(HERE/'results.json');snapshot=read(HERE/'snapshot_receipt.json');unit=read(HERE/'unit_admission_verification.json');ind=read(HERE/'independent_verification.json');fields=read(HERE/'native_field_audit.json');screen=read(HERE/'screen_summary.json')
    assert r['actual_successful_native_accounts']==r['actual_initial_bench_rows']==8 and len(r['matched_baseline_checks'])==2
    assert '26 passed' in (HERE/'tests_reconciled.log').read_text()
    names=dict(baseline='原始多因子基准',revenue_source='SEC 收入惊喜适配',coverage_control='同覆盖原评分对照',blend='75/25 评分组合');by={(a['policy'],a['cost']):a for a in r['accounts']}
    lines=['# SEC 季度收入惊喜：原生研究','','本轮完成原生研究，新增收入因子与组合均未达到年化至少 50%、最大回撤不超过 25% 的目标，',
           '也未改善原始多因子基准。保留所有失败，不调整源公式、覆盖规则或成本挽救本批次。','',
           '| 固定规则 | 标准成本扣费年化 | 最大回撤 | 压力成本扣费年化 | 最大回撤 |',
           '|---|---:|---:|---:|---:|']
    for p in ['baseline','revenue_source','coverage_control','blend']:
        a,b=by[p,'standard'],by[p,'stress'];lines.append(f"| {names[p]} | {a['calendar_cagr']:.2%} | {-a['max_drawdown']:.2%} | {b['calendar_cagr']:.2%} | {-b['max_drawdown']:.2%} |")
    lines += ['', '统一使用 2023-04-03 至 2026-09-30、USD10000、固定 2022 年 US495 股票池，无杠杆、',
              '全部现金分红排除、原生整股及现金结算。42 次月度决策，下一交易日开盘执行，Top10／',
              'dropout1、自适应 0.5–1 仓位不变。标准成本为成交额 30bp、最低 $1、单边滑点 10bp；',
              '压力成本全部加倍。两条原基准净值、持仓及目标与此前逐单元完全一致。','',
              '收入因子的有效覆盖每月 157–338 只，直接与原基准相比会混入覆盖变化；同覆盖对照保持',
              '与收入因子完全相同的有限资格，仅恢复旧评分。标准成本下收入因子仍比这一对照低',
              '约 15.82 个百分点年化。评分组合保持原始基准资格；75/25 是评分百分位权重，',
              '不是两个账户的资金收益加权，使用原生 `combine_factors` 固定权重接口。','',
              '源方法为 [OpenSourceAP 固定提交 RevenueSurprise](https://github.com/OpenSourceAP/CrossSection/blob/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/Predictors/RevenueSurprise.py)。',
              '对每股收入做月度同比变化，减去此前 3、6、…、24 月同比变化的均值，再除以此前',
              '3、6、…、24 月创新的样本标准差。沿用源码跳过缺失、至少两个历史创新且 SD>1e-8',
              '的规则。它不是收入实际值减分析师预期，也不是八个连续且不同的公告季度。','',
              '本地用同一 SEC accession、相同季度起止日期、form 和 filed 日期的美元收入及',
              '加权平均基本股数，适配 Compustat revtq/cshprq。只接受直接披露的 75–105 天季度。',
              '收入别名冲突、分母缺失／非正或季度不匹配都保持未知，不用期末股数、稀释股数或',
              '年报全年股数填补。年报完全缺少直接 Q4 时，旧季度最多保留 183 天；如果已有直接',
              'Q4 字段却缺另一项，新季度未知会使旧值失效。后续修订只从自身可用时点起生效。','',
              '使用现有 SEC 缓存，不新增 SEC、公司行动、分红或行情请求。81 个实际 XNYS 月末',
              '快照从 2020 年起，披露时间按 submissions 接受时刻原样解析加一小时，月末收盘前',
              '才可使用。仅单一历史上市类别进入源输入；已缓存单位变动若触及公式递归所需的',
              '有限 60 个月输入支持，相关状态未知，不把价格调整因子当成法律股数权利。','',
              '公司 facts 是当前历史版本，未逐份认证全部季度原文件或历史 API 发布。另将已有',
              '498 份 2022 年原始年报头与相同 accession 的元数据时钟核对，498 份均一致；该结果',
              '只覆盖这些锚点，不能外推全部季度。EDGAR 接受时刻的接口编码仍应按具体原文件核验，',
              '本次没有按公司统一猜测时区偏移或修改冻结账户。','',
              '| 本轮 21 日前瞻诊断 | IC 均值 | IR | 正 IC 比例 | 综合门槛 |',
              '|---|---:|---:|---:|---|']
    for g in r['predictive_gates']:
        lines.append(f"| {names[g['factor']]} | {g['ic_mean']:.5f} | {g['ir']:.4f} | {g['positive_ratio']:.2%} | {'通过' if g['passed'] else '未通过'} |")
    lines += ['', '12 组原生 factor_analysis 为四种评分乘全样本／前后半段；标签沿用上一研究冻结的',
              '21 交易日价格变动与非普通事件守卫，不含现金分红。前瞻标签不是实际持有期；本轮',
              '标签和诊断不改写旧研究。收入信号 IC／IR 均未过门槛，完整净收益也未达标。','',
              f"26 项相关测试通过。独立核对 {ind['original_quarter_records_checked']} 条原始季度记录、{ind['original_field_contracts_checked']} 项字段合同、",
              f"{ind['original_ratio_values_checked']} 个比值及 {ind['source_snapshot_states_checked']} 个发行人快照。另按日历月距离核对",
              f"{unit['stock_month_value_and_unit_states_checked']} 个证券月状态，{unit['unit_blocked_states']} 个单位不确定状态被保留。",
              f"按独立标量公式检查 {screen['scalar_factor_states_checked']} 个有限因子状态，相对容差 1e-9、绝对容差 1e-10；",
              f"观测到的最大绝对差 {screen['max_absolute_scalar_error']:.3g}，极大标准化值使用相对容差，不声称逐位相等。",
              '原始报价及旧字段逐字符串保留，历史截断与未来输入扰动不改变先前源评分。',
              f"83160 个准备评分值、{fields['native_score_field_cells_verified']} 个实际原生加载字段以及八份 SignalEngine 字段选择均核对通过。",'',
              '初始通用缺失测试假设即时恢复，与源公式的递归跳过缺失不符；改为与原 EPS 源公式',
              '相同的过去前缀不变、61 个月后恢复检验。辅助单位检查脚本的初始语法错误也保留，',
              '没有因此修改金融输入、公式、阈值或重跑金融账户。','',
              '八个原生账户均有实际成功状态和唯一 initial bench，按假设／配置／脚手架／支持的',
              'SignalEngine／真实回测子进程／结果链接／SQLite bench 读回完成；现金、成交、行动、',
              '持仓及目标有独立核对。九个隔离研究注册副本均通过原生 API 禁用。',
              '这属于有边界的本地 SEC 适配，不是上游官方盈利策略或完整原论文复现。源码 GPL2',
              '仅用于核对数学规则，没有复制、导入或执行第三方代码。旧 EPS 与其他失败保持不变。','',
              '没有独立样本外、模拟或实盘认证，没有订单、部署或运行服务变更。更广的 50%／25%',
              '目标继续未完成。', '', '证据：[protocol.json](protocol.json)、[results.json](results.json)、',
              '[snapshot_receipt.json](snapshot_receipt.json)、[independent_verification.json](independent_verification.json)、',
              '[unit_admission_verification.json](unit_admission_verification.json)、[acceptance_clock_audit.json](acceptance_clock_audit.json)、',
              '[evidence_manifest.json](evidence_manifest.json)。']
    (HERE/'README.md').write_text('\n'.join(lines)+'\n')
    milestone=dict(native_accounts=8,actual_initial_benches=8,native_factor_analysis_calls=12,tests_passed=26,original_quarter_records=19515,verified_snapshot_states=40338,scalar_factor_states=19724,exact_original_controls=2,isolated_clones_disabled=9,new_candidate=r['selected_new_candidate'],broader_goal_complete=False,source_hypotheses_not_retuned=True,results_sha256=sha(HERE/'results.json'))
    save(HERE/'milestones.json',milestone)
    save(HERE.parent/'multifactor_50_rd_20261111_v1/progress_revenue_surprise_20261112.json',dict(**milestone,study=str(HERE),milestones_sha256=sha(HERE/'milestones.json')))
    print(milestone,flush=True)


if __name__=='__main__':main()
