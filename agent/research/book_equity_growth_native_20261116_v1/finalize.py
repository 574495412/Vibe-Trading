"""Read native screening evidence and close the rejected ChEQ study."""
from contextlib import closing
from math import fsum, sqrt
from pathlib import Path
import ast
import sqlite3
from common import HERE, ROOT, read, save, sha, panel


def main():
    assert not (HERE / 'results.json').exists()
    protocol = read(HERE / 'research_protocol.json')
    screen = read(HERE / 'screen_results.json')
    audit = read(HERE / 'independent_verification.json')
    inputs = read(HERE / 'input_verification.json')
    freeze = read(HERE / 'implementation_freeze.json')
    assert screen['actual_factor_analysis_calls'] == 3
    assert screen['input_coverage_gate'] and not screen['predictive_gate']
    assert not screen['conditional_account_admission']
    assert screen['new_accounts'] == screen['new_benches'] == 0
    summary_checks = []
    for split, recorded in screen['summaries'].items():
        folder = HERE / 'runtime/analysis/diagnostics' / split / 'analysis'
        values = panel(folder / 'ic_series.csv').iloc[:, 0].dropna().tolist()
        count = len(values)
        mean = fsum(values) / count
        std = sqrt(fsum((value - mean) ** 2 for value in values) / (count - 1))
        independent = dict(ic_mean=round(mean, 6), ic_std=round(std, 6),
                           ir=round(mean / std, 4),
                           ic_positive_ratio=round(sum(value > 0 for value in values) / count, 4),
                           ic_count=count)
        assert independent == recorded == read(folder / 'ic_summary.json')
        summary_checks.append(dict(split=split, independent_summary=independent,
                                   exact_native_summary_match=True))
    save(HERE / 'summary_readback.json', summary_checks)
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
        assert len(rows) == 1 and rows[0]['status'] == 'disabled'
        assert rows[0]['decay_horizon'] == 252
        benches = db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]
        assert benches == 0
    save(HERE / 'actual_store_readback.json', dict(artifacts=rows, actual_bench_rows=benches,
         snapshot_sha256=sha(snapshot), journal_mode='delete'))
    old = read(HERE.parent / 'vix_term_structure_native_20261115_v1/original_baseline_readback.json')
    for path, digest in old['original14financial_files_exact'].items():
        assert sha(path) == digest, path
    save(HERE / 'original_baseline_readback.json', dict(
        original14financial_files_exact=old['original14financial_files_exact'],
        scope='14 financial files only;not historic mutable SQLite custody'))
    prior_manifest = Path(protocol['inputs']['prior_input_manifest'])
    prior = read(prior_manifest)
    for relative, digest in prior['files'].items():
        assert sha(prior_manifest.parent / relative) == digest, relative
    before = ast.parse((prior_manifest.parent / 'owner_sources/agent/backtest/loaders/sec_common_equity.py').read_text())
    after = ast.parse((ROOT / 'agent/backtest/loaders/sec_common_equity.py').read_text())
    assert ast.dump(before) == ast.dump(ast.Module(body=after.body[:len(before.body)], type_ignores=[]))
    from src.factors.registry import Registry
    registry = Registry()
    core = registry.list(zoo='core')
    stages = {stage: sum(registry.get(name).meta['stage'] == stage for name in core)
              for stage in ['upstream', 'research', 'validated']}
    assert len(core) == 112 and stages == dict(upstream=3, research=103, validated=6)
    dedup = read(HERE / 'runtime/analysis/deduplication.json')
    coverage = list(inputs['known_by_decision'].values())
    result = dict(status='source_candidate_rejected_by_native_predictive_gate',
        factor_id=protocol['factor_id'], **screen,
        finite_scores=inputs['finite_scores'], coverage_min=min(coverage), coverage_max=max(coverage),
        calendar_cagr=None, max_drawdown=None, actual_Registry_primary_calls=1,
        actual_Registry_prefix_recomputations=6, new_Registry_research_definitions=1,
        new_accepted_stock_alphas=0, core_inventory=stages,
        actual_native_accounts=0, actual_initial_benches=0, actual_SQLite_artifacts_disabled=1,
        independent_verification=audit, dedup_compared=len(dedup['compared']),
        dedup_skipped=len(dedup['skipped']), dedup_max=dedup['compared'][0],
        original_financial_files_unchanged=14, prior_study_files_unchanged=len(prior['files']),
        prior_common_module_AST_prefix_exact=True, prior42common_values_exact=True,
        implementation_frozen_at=freeze['frozen_at'], source_DocReader_calls=9,
        financial_rules_retuned=False, independent_oos=False, production_eligible=False,
        new_market_financial_dividend_action_requests=0, orders_submitted=0, services_changed=0)
    save(HERE / 'results.json', result)
    lines = ['# ChEQ：输入覆盖通过，原生预测检验失败', '',
        '新增普通股账面权益增长研究因子，原生 Registry 生成分数并实际调用三次 factor_analysis。',
        '全期、前半段、后半段均未通过事先冻结的门槛；不进入条件组合资金回测。',
        '新增资金账户和实际 bench 均为 0，CAGR／最大回撤为 null，不能用分组净值代替资金收益。', '',
        '| 区间 | IC均值 | IR | 正IC比例 | 有效期数 |',
        '|---|---:|---:|---:|---:|']
    labels = dict(all='全42期', first_half='前21期', second_half='后21期')
    for split, values in screen['summaries'].items():
        lines.append(f"| {labels[split]} | {values['ic_mean']:.6f} | {values['ir']:.4f} | {values['ic_positive_ratio']:.2%} | {values['ic_count']} |")
    lines += ['',
        '三个区间均须 IC>0.03、IR>0.5、正IC比例>55%，有效日期至少24/12/12，每期至少50股。',
        f"当前每期{min(coverage)}–{max(coverage)}股，共{inputs['finite_scores']:,}个有限分数。",
        '输入已足够，但预测结果失败；没有反号、改成减1增长率、改变12月滞后、降低门槛或调权重救回。', '',
        '## 固定来源和本地适配', '',
        '[OpenSourceAP ChEQ.py](https://github.com/OpenSourceAP/CrossSection/blob/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/Predictors/ChEQ.py)',
        '及旧 Stata、SignalDoc 固定为提交 9f053398c4995651d822e90d81526d0644c6f3e5。',
        '来源对应 Lockwood/Prombutr 2010 Table 4A SUSG；原论文全文未读取。',
        'Python/Stata 都是本期普通股权益除以恰好12个日历月前权益，两端必须严格为正；',
        '元数据方向为负，本地实现 -CEQ_t/CEQ_t-12，不减1。',
        '实际读取源码、日历滞后实现、主表和完整GPL2许可，共9次原生 DocReader；',
        '1次新HTTP200、5份哈希复用，代码Git blob SHA1与固定树一致。下载代码没有导入或执行。', '',
        '来源六月形成／12个月持有与本地42个月度检验不同。Registry/SDM的252周期是来源描述，',
        '预测标签仍为下一实际XNYS月末价格收益（19–23交易日），不是252日回报，也不是原论文组合复现。',
        '沿用固定2022美国495股、2023-04-03至2026-09-30、USD10,000合同；',
        '若通过才进入75/25组合及原生 hypothesis/config/SignalEngine/backtest/link/bench 链。',
        'Top10/drop1、预算0.5–1、无杠杆整数股、原结算、排除全部现金分红不变。',
        '标准佣金率0.003是名义金额30bp、最低USD1，滑点10bp；压力情景各项双倍。', '',
        '## 原生输入扩展与核验', '',
        '在原生 sec_common_equity.py 追加精确日历滞后接口，原有准入函数AST前缀保持一致。',
        '重建54个完整月末（2022-03至2026-08）当时已知快照，不用当前财报比较期替代旧时点，',
        '不把缺失月份压缩成行位移，不向更旧已知权益回退。',
        '仍要求同一年度披露的母公司永久权益与明确优先股发行数／面值均为零，',
        '保留接受时间+1小时、550日龄限、最新财年／最新已知版本和冲突UNKNOWN。',
        '这只是条件成立时的普通股权益恒等式，不是认证Compustat CEQ或历史API首次可得版本。',
        f"独立复核{audit['historical_stock_month_states']:,}个状态、{audit['raw_source_rows_checked']:,}条原始行，",
        f"其中{audit['known_history_cells']:,}格已知权益、{audit['known_negative_history_cells']}格负权益原样保留；比值排除非正端点。",
        '41,580格本期／滞后输入与精确日历参考逐格一致，4,796个Decimal比值最大误差为0。',
        '原42个月末权益与上一轮完全一致，上一轮542份内部封存文件保持一致；',
        '原生活动模块因追加接口而变化，不把旧清单的外部模块哈希冒充仍然相同。',
        f"495发行人前缀检验中，{audit['issuers_with_actual_future_rows']}家有{audit['actual_future_fact_rows']:,}条真实未来事实；",
        '另做3个实际截点的输入扰动／截断及6次Registry重算。本期与滞后未来值采用不同倍数扰动，避免比例抵消。',
        f"独立核对84行IC（包括重叠半段）和420个分组净值点，最大误差{audit['max_IC_error']:.3g}／{audit['max_NAV_error']:.3g}；三份统计摘要精确一致。",
        f"限定缓存去重比较{len(dedup['compared'])}项、跳过{len(dedup['skipped'])}项；最大平均绝对Pearson {dedup['compared'][0]['mean_abs_pearson']:.6f}，对应已有资产增长分数。",
        '未触发>0.99重复阈值，不代表覆盖整个Registry或证明独立alpha。', '',
        '37项测试通过。首次9失败／28通过是测试日历首会话排除了元旦边界；',
        '在生成真实特征和观察本地经济结果前修正日历构造边界，失败日志和修改前文件均保留。',
        '经济观察日期和参数未改。实际冻结时刻以 implementation_freeze.json 为准；',
        'research_protocol.json 的 frozen_at 是先前协议时间，不冒充本轮实施冻结时间。',
        '实际隔离SQLite记录disabled、decay_horizon=252、bench_history=0；',
        '备份后切换DELETE日志模式，使用immutable只读方式核对稳定快照。',
        'core库存112=3 upstream＋103 research＋6 validated crypto，新增有效股票alpha为0。', '',
        '原34.40%年化／19.98%回撤基准的14份资金文件哈希未变。',
        '净年化≥50%、最大回撤≤25%的目标仍未完成；该窗口已反复观察，不是独立样本外。',
        '本轮没有新增行情、SEC财务、分红或公司行动采集，没有订单、部署或服务变更。', '',
        '证据：[结果](results.json)、[协议](research_protocol.json)、[原生筛选](screen_results.json)、',
        '[独立核验](independent_verification.json)、[原生输入核验](input_verification.json)、',
        '[摘要核对](summary_readback.json)、[SQLite读回](actual_store_readback.json)、',
        '[测试](test_receipt.json)、[实施冻结](implementation_freeze.json)。', '']
    (HERE / 'README.md').write_text('\n'.join(lines))
    for path, digest in {**freeze['owner_hashes'], **freeze['input_hashes']}.items():
        assert sha(path) == digest, path
    print('FINALIZED_CHEQ_REJECTION', inputs['finite_scores'], benches, flush=True)


if __name__ == '__main__':
    main()
