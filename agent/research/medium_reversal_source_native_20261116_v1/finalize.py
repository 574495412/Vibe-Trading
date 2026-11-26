"""Read actual native evidence and close the MR failure/LR duplicate study."""
from contextlib import closing
from math import fsum, sqrt
from pathlib import Path
import sqlite3
from common import HERE, read, save, sha, panel


def main():
    assert not (HERE / 'results.json').exists()
    protocol = read(HERE / 'research_protocol.json')
    screen = read(HERE / 'screen_results.json')
    audit = read(HERE / 'independent_verification.json')
    inputs = read(HERE / 'input_verification.json')
    frozen = read(HERE / 'implementation_freeze.json')
    duplicate = read(HERE / 'runtime/analysis/LR_duplicate_admission.json')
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
    prior_manifest = Path(protocol['inputs']['prior_input_manifest'])
    prior = read(prior_manifest)
    for relative, expected in prior['files'].items():
        assert sha(prior_manifest.parent / relative) == expected, relative
    assert sha(HERE / 'runtime/analysis/existing_old_momentum.csv') == sha(protocol['inputs']['existing_old_momentum'])
    from src.factors.registry import Registry
    registry = Registry()
    core = registry.list(zoo='core')
    stages = {stage: sum(registry.get(name).meta['stage'] == stage for name in core)
              for stage in ['upstream', 'research', 'validated']}
    assert len(core) == 114 and stages == dict(upstream=3, research=105, validated=6)
    peers = read(HERE / 'runtime/analysis/deduplication.json')
    coverage = list(inputs['known_by_decision'].values())
    result = dict(status='MR_native_predictive_rejection_LR_existing_component_duplicate',
        factor_id=protocol['factor_id'], **screen, LR=duplicate,
        calendar_cagr=None, max_drawdown=None, finite_scores=inputs['finite_scores'],
        coverage_min=min(coverage), coverage_max=max(coverage),
        actual_native_input_rebuilds=7, actual_Registry_primary_calls=1,
        actual_Registry_prefix_recomputations=6, new_Registry_research_definitions=1,
        new_accepted_stock_alphas=0, core_inventory=stages,
        actual_native_accounts=0, actual_initial_benches=0, actual_SQLite_artifacts_disabled=1,
        independent_verification=audit, dedup_compared=len(peers['compared']),
        dedup_skipped=len(peers['skipped']), dedup_max=peers['compared'][0],
        original_financial_files_unchanged=14, prior_study_internal_files_unchanged=len(prior['files']),
        existing_old_component_file_sha256=sha(protocol['inputs']['existing_old_momentum']),
        implementation_frozen_at=frozen['frozen_at'], native_source_DocReader_calls=8,
        tests_passed=34, financial_rules_retuned=False, primary_runs_repeated=0,
        independent_audit_technical_correction=read(HERE / 'audit_technical_correction.json'),
        independent_oos=False, production_eligible=False,
        new_market_financial_dividend_action_requests=0, orders_submitted=0, services_changed=0)
    save(HERE / 'results.json', result)
    lines = ['# 延后反转：MR原生筛选失败，LR为已有分量重复', '',
        '新增第13–18个月收益反转的research定义，实际完成Registry及三次factor_analysis。',
        '全42期、前21期、后21期均未通过冻结门槛。资金账户／实际bench新增均为0，',
        'CAGR／最大回撤为null；没有反号、缩短历史、填零或修改组合权重救回失败。', '',
        '| 区间 | IC均值 | IR | 正IC比例 | 有效期数 |', '|---|---:|---:|---:|---:|']
    names = dict(all='全42期', first_half='前21期', second_half='后21期')
    for split, values in screen['summaries'].items():
        lines.append(f"| {names[split]} | {values['ic_mean']:.6f} | {values['ir']:.4f} | {values['ic_positive_ratio']:.2%} | {values['ic_count']} |")
    lines += ['',
        '门槛为三个区间同时IC>0.03、IR>0.5、正IC比例>55%，至少24/12/12个日期，',
        '每期至少50只股票具备因子及真实前瞻标签。',
        f"本轮共有{inputs['finite_scores']:,}个有限MR分数，每月{min(coverage)}–{max(coverage)}股可评价；覆盖通过，预测失败。", '',
        '## 固定来源与缺失值边界', '',
        '[MRreversal.py](https://github.com/OpenSourceAP/CrossSection/blob/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/Predictors/MRreversal.py)',
        '和[LRreversal.py](https://github.com/OpenSourceAP/CrossSection/blob/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/Predictors/LRreversal.py)',
        '及旧Stata固定为提交9f053398c4995651d822e90d81526d0644c6f3e5；4次归档新HTTP均200，',
        'Git blob SHA1均匹配固定完整树。8次原生DocReader覆盖四份源码、两条元数据及完整GPL2许可。',
        '源码仅只读参考，未导入或执行。原De Bondt/Thaler1985论文全文未读取；',
        'MR主表为2_likely／3_distant，不能称强复现或作者收益认证。', '',
        '本地MR分数为负的几何累计收益：product(1+R[t-k], k=13..18)-1。',
        '精确取六个日历月，不用126交易日或对缺月压缩行号。',
        '来源Python将已观察但缺失的ret填0，六个原始值全缺失时再排除；旧Stata没有后者排除。',
        '本地在观察结果前冻结为六个实际收益全部已知，缺失保持未知；未测试来源缺失填零分支。',
        '这是明确的完整输入／价格收益适配，不能用本地失败否定原论文或CRSP全收益方法。', '',
        '## 原生拥有模块与LR去重', '',
        '新增lagged_reversal_inputs接口，复用原生momrev_monthly_inputs的完整XNYS月份、',
        '过去37个月非普通事件边界与原基准资格；原函数未改。',
        '第13–18个月是形成期，未改变原月度资金持有／换仓合同。',
        '沿用已有纯拆股价格指数、非普通事件未知边界、固定2022美国495股，全部现金分红排除。',
        '它与已有动量／反转机制相关，不因新增名称就成为独立经济来源。', '',
        'LR源码的第13–36个月累计收益已是已有MomRev的连续老收益输入。',
        f"重新生成的原输入CSV与旧缓存SHA完全相同；{duplicate['compared_finite_cells']:,}格产品核对，",
        f"源码反序求积舍入差最大{duplicate['max_product_order_roundoff']:.3g}，42期平均绝对Pearson为1。",
        '因此LR没有另建Registry定义、没有FA、没有资金账户，也没有把其经济有效性标成失败或成功。',
        f"MR限定缓存去重比较{len(peers['compared'])}项、跳过{len(peers['skipped'])}项，最大平均绝对Pearson {peers['compared'][0]['mean_abs_pearson']:.6f}。",
        '未触发>0.99只说明该缓存范围未查出完全重复，不证明独立alpha或覆盖整个Registry。', '',
        '## 独立核验与保留失败', '',
        f"独立审计原始{audit['original_daily_input_cells']:,}个价格输入对应的{audit['monthly_stock_cells']:,}个月度股票状态，",
        '不调用原生月线选择器或因子公式，重新逐日检查完整性、月末价、收益、事件与资格。',
        f"124,740格精确滞后输入、{audit['independent_MR_products']:,}个MR产品和{audit['independent_LR_products']:,}个LR产品核对，",
        f"MR最大误差{audit['max_MR_product_error']:.3g}、LR最大误差{audit['max_LR_product_error']:.3g}。",
        '3个真实截点分别扰动未来价格及事件，再截断实际数据；共7次原生输入生成、',
        '1次主Registry计算及6次Registry前缀重算，过去输入与分数精确不变。',
        f"84行IC（包括重叠半段）及420个分组净值点独立核对，最大误差{audit['max_IC_error']:.3g}／{audit['max_NAV_error']:.3g}；三份摘要精确一致。",
        '分组净值不是扣费资金回报，独立核验不包含外置账户引擎。', '',
        '34项相关测试通过，135条既有时区warning保留。首次1失败／33通过仅因错误提示未匹配',
        '既有Boolean as-of eligibility约定，已在生成真实特征前修正；旧版本和失败日志保留。',
        '首轮独立核验在SQLite读回处因closing名称被月末价变量遮蔽而退出；',
        'verify.py和日志原样保留，verify_v2只限定contextlib.closing命名，全部金融检查未改，',
        '未重跑主特征或原生FA。后续审计完整结束，差异修复收据单列。',
        '隔离SQLite实为disabled、decay_horizon=252、bench_history=0；稳定备份切换DELETE并immutable只读核对。', '',
        '## 保持的资金与验收合同', '',
        '若通过才进入75/25原组合／MR信号、同掩码中性和原组合两类对照，标准及双倍成本共6账户。',
        '本轮未触发hypothesis/config/SignalEngine/backtest/bench资金链，不把注册或预测诊断当成正式账户。',
        'USD10,000、2023-04-03至2026-09-30、原42个月度决策、Top10/drop1、自适应预算0.5–1、',
        '无杠杆整数股和原结算不变。佣金0.003是金额30bp／最低USD1、滑点10bp，压力全部双倍。',
        '原真实下一XNYS月末标签为19–23交易日，区别于来源June／12个月组合及252周期描述。',
        'core库存114=3upstream＋105research＋6validated crypto；新增有效股票alpha为0。',
        '项目0.1.18、本地原生输入扩展与Registry/FA是实际执行路径，不冒称上游官方新增功能。', '',
        f"原34.40%年化／19.98%回撤基准14份资金文件哈希未变；上一轮RoE的{len(prior['files'])}份内部封存文件未变。",
        '净年化≥50%、最大回撤≤25%的目标仍未完成，反复观察窗口不是独立样本外。',
        '没有新增行情、财务、分红或公司行动请求，没有订单、部署、推送或服务修改。', '',
        '证据：[结果](results.json)、[协议](research_protocol.json)、[实际FA](screen_results.json)、',
        '[独立核验](independent_verification.json)、[LR去重](runtime/analysis/LR_duplicate_admission.json)、',
        '[SQLite读回](actual_store_readback.json)、[测试](test_receipt.json)、',
        '[审计技术修复](audit_technical_correction.json)。', '']
    (HERE / 'README.md').write_text('\n'.join(lines))
    for path, expected in {**frozen['owner_hashes'], **frozen['input_hashes']}.items():
        assert sha(path) == expected, path
    print('FINALIZED_MEDIUM_REVERSAL_REJECTION', inputs['finite_scores'], benches, flush=True)


if __name__ == '__main__':
    main()
