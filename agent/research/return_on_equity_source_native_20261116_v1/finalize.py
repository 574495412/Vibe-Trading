"""Close the native annual ROE rejection; no independent account calculation."""
from contextlib import closing
from pathlib import Path
from math import fsum, sqrt
import sqlite3
from common import HERE, read, save, sha, panel


def main():
    assert not (HERE / 'results.json').exists()
    p = read(HERE / 'research_protocol.json')
    screen = read(HERE / 'screen_results.json')
    audit = read(HERE / 'independent_verification.json')
    inputs = read(HERE / 'input_verification.json')
    frozen = read(HERE / 'implementation_freeze.json')
    assert screen['actual_factor_analysis_calls'] == 3
    assert screen['input_coverage_gate'] and not screen['predictive_gate']
    assert not screen['conditional_account_admission']
    assert screen['new_accounts'] == screen['new_benches'] == 0
    summaries = []
    for split, recorded in screen['summaries'].items():
        folder = HERE / 'runtime/analysis/diagnostics' / split / 'analysis'
        values = panel(folder / 'ic_series.csv').iloc[:, 0].dropna().tolist()
        mean = fsum(values) / len(values)
        std = sqrt(fsum((v - mean) ** 2 for v in values) / (len(values) - 1))
        expected = dict(ic_mean=round(mean, 6), ic_std=round(std, 6), ir=round(mean / std, 4),
                        ic_positive_ratio=round(sum(v > 0 for v in values) / len(values), 4), ic_count=len(values))
        assert expected == recorded == read(folder / 'ic_summary.json')
        summaries.append(dict(split=split, independent_summary=expected, exact_native_summary_match=True))
    save(HERE / 'summary_readback.json', summaries)
    store = HERE / 'runtime/analysis/sdm/strategy_store.db'
    snapshot = store.with_name('strategy_store.snapshot.sqlite')
    assert not snapshot.exists()
    with closing(sqlite3.connect(store.as_uri() + '?mode=ro', uri=True)) as source:
        with closing(sqlite3.connect(snapshot)) as target:
            source.backup(target)
            target.commit()
            assert target.execute('PRAGMA journal_mode=DELETE').fetchone()[0] == 'delete'
    with closing(sqlite3.connect(snapshot.as_uri() + '?mode=ro&immutable=1', uri=True)) as db:
        db.row_factory = sqlite3.Row
        rows = [dict(row) for row in db.execute('SELECT id,name,status,decay_horizon FROM artifacts')]
        assert len(rows) == 1 and rows[0]['status'] == 'disabled' and rows[0]['decay_horizon'] == 252
        benches = db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]
        assert benches == 0
    save(HERE / 'actual_store_readback.json', dict(artifacts=rows, actual_bench_rows=benches,
         snapshot_sha256=sha(snapshot), journal_mode='delete'))
    old = read(HERE.parent / 'vix_term_structure_native_20261115_v1/original_baseline_readback.json')
    assert len(old['original14financial_files_exact']) == 14
    for path, expected in old['original14financial_files_exact'].items():
        assert sha(path) == expected, path
    save(HERE / 'original_baseline_readback.json', dict(
        original14financial_files_exact=old['original14financial_files_exact'],
        scope='14 financial files only, not historical mutable SQLite custody'))
    prior_manifest = Path(p['inputs']['prior_input_manifest'])
    prior = read(prior_manifest)
    for relative, expected in prior['files'].items():
        assert sha(prior_manifest.parent / relative) == expected, relative
    from src.factors.registry import Registry
    registry = Registry()
    core = registry.list(zoo='core')
    stages = {stage: sum(registry.get(name).meta['stage'] == stage for name in core)
              for stage in ['upstream', 'research', 'validated']}
    assert len(core) == 113 and stages == dict(upstream=3, research=104, validated=6)
    dedup = read(HERE / 'runtime/analysis/deduplication.json')
    coverage = list(inputs['known_by_decision'].values())
    result = dict(status='source_ROE_rejected_by_native_predictive_gate', factor_id=p['factor_id'],
        **screen, calendar_cagr=None, max_drawdown=None,
        known_income_cells=inputs['known_income_cells'], finite_scores=inputs['finite_scores'],
        coverage_min=min(coverage), coverage_max=max(coverage),
        actual_Registry_primary_calls=1, actual_Registry_prefix_recomputations=6,
        new_Registry_research_definitions=1, new_accepted_stock_alphas=0,
        core_inventory=stages, actual_native_accounts=0, actual_initial_benches=0,
        actual_SQLite_artifacts_disabled=1, independent_verification=audit,
        dedup_compared=len(dedup['compared']), dedup_skipped=len(dedup['skipped']),
        dedup_max=dedup['compared'][0], original_financial_files_unchanged=14,
        prior_study_internal_files_unchanged=len(prior['files']),
        implementation_frozen_at=frozen['frozen_at'], native_source_DocReader_calls=6,
        git_HEAD='915f2713e2d5476a26663c69f32c5a9a1d4bea64', project_version='0.1.18',
        tests_passed=47, financial_rules_retuned=False, independent_oos=False,
        production_eligible=False, new_market_financial_dividend_action_requests=0,
        orders_submitted=0, services_changed=0)
    save(HERE / 'results.json', result)
    lines = ['# 年度 RoE：覆盖充分，三段原生预测筛选未通过', '',
        '本轮按固定开源定义新增年度净利润／普通股权益研究因子。实际 Registry 计算、',
        '三次 factor_analysis 及其 IC／分组净值已完成。未通过冻结门槛，',
        '新增资金账户和实际 bench 均为 0；CAGR／最大回撤为 null。', '',
        '| 区间 | IC均值 | IR | 正IC比例 | 期数 |', '|---|---:|---:|---:|---:|']
    names = dict(all='全42期', first_half='前21期', second_half='后21期')
    for split, values in screen['summaries'].items():
        lines.append(f"| {names[split]} | {values['ic_mean']:.6f} | {values['ir']:.4f} | {values['ic_positive_ratio']:.2%} | {values['ic_count']} |")
    lines += ['',
        '三段均须 IC>0.03、IR>0.5、正IC比例>55%，有效日期至少24/12/12，',
        '每期至少50只具备因子与真实前瞻标签的股票。后半段转负；没有通过正IC比例单项就放行。',
        '没有删除负权益、反号、增加分母下限、降低门槛、调整股价过滤、权重或区间来救回结果。', '',
        '## 固定来源与忠实边界', '',
        '[OpenSourceAP RoE.py](https://github.com/OpenSourceAP/CrossSection/blob/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/Predictors/RoE.py)',
        '及旧 Stata 固定为 9f053398c4995651d822e90d81526d0644c6f3e5。',
        '2次新HTTP均200，Git blob SHA1与既有固定完整树一致；主表、树和GPL2许可按哈希复用。',
        '原生 DocReader 实际读取 Python、Stata、元数据、完整许可及SEC字段定义，共6次；下载代码未导入或执行。',
        '来源为 Haugen/Baker 1996 Table 1 的 NI/CEQ 正方向；原论文全文未读。',
        'SignalDoc 标记2_likely／2_fair，证据是非标准多元回归，不能称强复现或认证收益。', '',
        '源码不删除负利润或负权益；本地按此保留非零有符号分母。负利润／负权益会得到正比值，',
        '不能直接解释为高质量盈利。源码 pandas 在零分母可保留 infinity，本地只准入有限比值；',
        '零或不可表示分母、溢出仍未知，不加任意分母下限或 winsorize。',
        '元数据 abs(prc)>5 被明确施加到既有精确名义USD正报价；不改用复权指数、市值或低价过滤优化。',
        '来源 Python groupby.first 可分别取字段首个非缺失值，本地明确要求同一份实际年度申报。', '',
        '原生 sec_annual_net_income 只接受 NetIncomeLoss（归属于母公司），',
        '不接受包含NCI的 ProfitLoss、持续经营利润、IB、EPS或利润表代理。',
        '与既有 common_equity_snapshot 的同 accession／form／filed／当前财年末绑定，',
        '年度流区间330–400天，USD、接受+1小时、550日龄限，最新缺失年度／修订版不回退。',
        '年度利润零值及负值均保留，冲突起日／金额保持UNKNOWN。',
        '普通股权益仍沿用上一轮显式零优先股发行数及面值的条件恒等式，未放宽字段或规则。',
        'SEC字面字段适配不等于历史Compustat NI/CEQ或API首次可得版本。', '',
        '## 实际覆盖、去重与独立核验', '',
        f"复用原42个月末权益证据，原生检查20,790个发行人月末状态；年度利润已知{inputs['known_income_cells']:,}格。",
        f"源过滤／原基准资格后得到{inputs['finite_scores']:,}个有限分数，每期{min(coverage)}–{max(coverage)}股具备真实预测标签。",
        f"其中负权益分数{inputs['negative_equity_score_cells']}格、负利润{inputs['negative_income_score_cells']}格、零利润{inputs['zero_income_score_cells']}格。",
        f"限定缓存去重比较{len(dedup['compared'])}项、跳过{len(dedup['skipped'])}项；最大平均绝对Pearson {dedup['compared'][0]['mean_abs_pearson']:.6f}，对应已有ChEQ。",
        '未触发>0.99，不代表覆盖整个Registry或证明与ROA、现金盈利质量等机制独立。', '',
        '独立核验不导入原生财报选择器或因子公式：从原始元数据重选同份年度报告，',
        f"逐格核对20,790个状态与原始报价、{audit['common_source_rows_checked']:,}条权益行、{audit['income_source_rows_checked']:,}条利润行，",
        f"并用Decimal重算{audit['independent_Decimal_ratios']:,}个比值，最大误差{audit['max_ratio_error']:.3g}。",
        f"495家前缀检查中{audit['issuers_with_actual_future_rows']}家有{audit['actual_future_fact_rows']:,}条真实未来利润事实；",
        '另外3个截点扰动本期利润与权益的不同倍数、截断输入，共6次 Registry 重算，过去前缀不变。',
        '这不是用相同倍数相除制造的无效未来扰动。',
        f"84行IC（含重叠半段）与420个分组净值点独立核对，最大误差{audit['max_IC_error']:.3g}／{audit['max_NAV_error']:.3g}；",
        '三份摘要又独立逐项核对。分组净值未扣资金账户费用，不能当成账户收益。',
        '47项相关测试通过，135条既有时区warning保留；原生新函数、边界算术、缺失与未来隔离均有验证。',
        '隔离SQLite实际记录disabled，decay_horizon=252、bench_history=0；',
        '稳定备份切换DELETE日志模式并用immutable只读方式核对。', '',
        'core库存113=3 upstream＋104 research＋6 validated crypto；新增有效股票alpha为0。',
        '项目0.1.18及当前HEAD下，财报输入／Registry／factor_analysis是本地原生路径；',
        '新增SEC适配和研究定义是本地扩展，未冒称上游官方因子。', '',
        '## 资金合同与后续边界', '',
        '原USD10,000、固定2022美国495股、2023-04-03至2026-09-30、42个月度决策合同不变。',
        '如果通过才进入75/25与原基准组合，以及同掩码基准／原组合两组对照，标准与压力各一次。',
        '实际未触发条件账户链，不把注册等同原生资金回测。',
        'Top10/drop1、自适应预算0.5–1、无杠杆整数股、原结算、全部现金分红排除保持不变；',
        '佣金0.003是金额30bp、最低USD1，滑点10bp；压力情景各项双倍。',
        '来源六月／12个月组合和252周期描述与本地下一实际月末19–23交易日标签、月度持有不同。',
        '本地月度适配失败不能否定原论文，也没有把元数据当成最优持有期。', '',
        '原34.40%年化／19.98%回撤基准的14份资金文件哈希保持一致，上一轮ChEQ的597份内部封存文件未变。',
        '净年化≥50%、最大回撤≤25%的目标仍未完成；反复观察的窗口不是独立样本外。',
        '没有新增行情、SEC财务、分红或公司行动请求，没有订单、部署、服务变更或推送。', '',
        '证据：[结果](results.json)、[协议](research_protocol.json)、[实施冻结](implementation_freeze.json)、',
        '[实际FA](screen_results.json)、[独立核验](independent_verification.json)、',
        '[输入检查](input_verification.json)、[SQLite读回](actual_store_readback.json)、[测试](test_receipt.json)。', '']
    (HERE / 'README.md').write_text('\n'.join(lines))
    for path, expected in {**frozen['owner_hashes'], **frozen['input_hashes']}.items():
        assert sha(path) == expected, path
    print('FINALIZED_ROE_REJECTION', inputs['finite_scores'], benches, flush=True)


if __name__ == '__main__':
    main()
