"""Seal a native factor rejection; conditional capital accounts stay unstarted."""
from datetime import datetime, timezone
from pathlib import Path
import shutil
from common import HERE, read, save, sha


def main():
    assert not (HERE/'evidence_manifest.json').exists()
    p = read(HERE/'protocol.json')
    result = read(HERE/'screen_results.json')
    verified = read(HERE/'independent_verification.json')
    source = read(HERE/'source_metadata.json')
    tests = read(HERE/'test_receipt.json')
    store = read(HERE/'actual_store_readback.json')
    assert result['actual_factor_analysis_calls'] == 3
    assert result['input_coverage_gate'] and not result['duplicate']
    assert not result['predictive_gate'] and not result['conditional_account_admission']
    assert result['new_accounts'] == result['actual_benches'] == 0
    assert verified['status'] == 'passed' and verified['checks_failed'] == 0
    assert verified['actual_subprocess']['exit_code'] == 0
    assert sha(HERE/'verify.py') == verified['audit_script_sha256']
    assert tests['actual_exit_code'] == tests['counts']['failures'] == tests['counts']['errors'] == tests['counts']['skipped'] == 0
    assert tests['counts']['tests'] == 42
    assert source['native_DocReader_actual_calls'] == len(read(HERE/'native_document_readback.json')) == 66
    assert source['source_GET_calls'] == 6 and source['native_DocReader_paper_calls'] == 61
    assert not source['native_DocReader_failures']
    assert len(store['artifacts']) == 1 and store['artifacts'][0]['status'] == 'disabled'
    assert not store['actual_bench_history'] and not store['actual_account_or_run_card_files']
    assert sha(HERE/'strategy_store_closed.sqlite') == store['snapshot_sha256']
    for name, spec in p['source_files'].items():
        assert sha(HERE/'references'/name) == spec['sha256']
    for group in ['owner_and_peer_hashes']:
        for path, digest in read(HERE/'implementation_freeze.json')[group].items():
            assert sha(path) == digest, path
    for spec in p['inputs'].values():
        assert sha(spec['path']) == spec['sha256']
    for path, digest in p['original14financial_files_exact'].items():
        assert sha(path) == digest
    for path, digest in verified['source_evidence_hashes'].items():
        assert sha(path) == digest
    amended = read(HERE/'prefeature_unit_mask_amendment.json')
    assert sha(HERE/'protocol_initial_before_unit_correction.json') == amended['initial_protocol_sha256']
    assert sha(HERE/'protocol.json') == amended['revised_protocol_sha256']
    assert amended['new_actual_features'] == amended['new_FA_calls'] == amended['new_accounts'] == 0
    coverage = read(HERE/'runtime/input_coverage.json')
    dedup = read(HERE/'runtime/deduplication.json')
    axis = read(HERE/'runtime/axis_provenance.json')
    probes = read(HERE/'runtime/causal_probes.json')
    counts = verified['formula_counts']
    lines = ['# AR2价差因子：原生预测检验拒绝', '',
        '**结论：输入覆盖与去重通过，负AR2价差假设未通过全窗口及前后半段的预测门槛。0新增资金账户、0实际bench，账户年化／回撤均null；50%／25%目标未完成。**', '',
        '| 原生检验 | IC均值 | IR | 正IC比例 | 月数 |', '|---|---:|---:|---:|---:|']
    for key, label in [('all','完整窗口'), ('first_half','前半'), ('second_half','后半')]:
        row = result['summaries'][key]
        lines.append(f"| {label} | {row['ic_mean']:.6f} | {row['ir']:.4f} | {row['ic_positive_ratio']:.2%} | {row['ic_count']} |")
    lines += ['',
        '冻结门槛为三段均满足IC>0.03、IR>0.5、正IC比例>55%，并满足预定期数。三段IC与IR均未通过。'
        '不改符号、AR/AR2分支、窗口、截零顺序、样本、权重或费用来挽救；原34.40%年化／19.98%回撤组合及全部失败记录保持。', '',
        '新增本地原生loader ar2_spread、Registry研究定义core_equity_neg_ar2_spread_month，通过3次实际FactorAnalysisTool完成全部42个月及前后各21个月。'
        '月末日期为2023年3月至2026年8月，配对标签为截至实际下一XNYS月末的价格收益，19–23个session，排除现金分红；标签周期不是已执行的持仓周期。'
        '若全部门槛通过才启动原完整877日、USD10,000、整数股现金、原费用合同的原组合／75-25混合／同可用性控制六账户；本批均未启动。', '',
        f"每月配对有效股票{min(r['stocks'] for r in coverage['matched_stock_labels'])}–{max(r['stocks'] for r in coverage['matched_stock_labels'])}只，"
        f"{counts['finite_negative_factor_cells']}个有限因子值，{counts['finite_monthly_spreads']}个有效月估计。"
        f"{len(dedup['compared'])}个可比缓存peer未触及平均绝对Pearson>0.99重复阈值，另{len(dedup['skipped'])}个支持不足。"
        f"最高为CS价差{dedup['compared'][0]['mean_abs_pearson']:.6f}；去重只覆盖列出的缓存，不声称穷尽Registry。", '',
        '固定eguidotti/bidask@1caba55d63ebab6c855536be51c43bdfc48d2dec，R包2.1.5、MIT；ar.R、spread.R、utils.R、LICENSE、DESCRIPTION及作者大学保存的April2017论文共6次固定GET，'
        '全部200且SHA符合预期，共1548030字节。原生DocReader真实66次：5个源码／许可／版本文件和61页PDF逐页读取，全部非截断；另逐图核对6个方法页。'
        '源码只归档阅读，本地按公式独立实现，没有执行R估计器或外部账户模拟器。', '',
        '定义c=log(C)、η=(log(H)+log(L))/2，以右端u计算q=4(c[u−1]−η[u−1])(c[u−1]−η[u])，逐日sqrt(max(q,0))后按完整日历月平均。'
        '没有额外exp／tanh比例转换；标量源码width21含20个pair，不能将窗口价格行数当作完整pair数。'
        '右端u归月只使用当时已完成的高低价与前日收盘；不能把paper中心日t的估计提前到t收盘，因其需要t+1的η。'
        '原论文验证的是价差测量；负号为本地低摩擦股票收益假设，不是作者已证明的收益方向。', '',
        '本地输入要求正HLC、high>low、close落在区间、正成交量，坏日及其相邻pair保持未知，不采用原文坏日沿用前价。'
        '要求完整XNYS决策月、至少12个完整有效pair；原文最低12为applicable days，本地条件更严格，不能混称。'
        'q负值截为合法0后开方，不将坏数据填零，也不先平均q再截零。', '',
        '首次真实特征前，独立审计指出原nonordinary矩阵未包含纯拆股，不足以保护名义HLC跨日单位。'
        '保留初协议及prepare原文，明确修订为旧矩阵与原基准缓存全部非现金分红行动的并集，并按min(date,legal_date)映射下一实际session。'
        f"原{counts['original_known_nonordinary_flags']}个标记扩为{counts['known_union_event_flags']}个；当月或前一session有标记则整月未知。"
        '该修订发生于0真实AR2特征／0FA／0账户，不因结果剔除证券，没有新增行动请求，也不认证完整历史行动档案。'
        '来源采集回执仍绑定初协议SHA，没有改写或重跑来源请求。', '',
        f"原成交量源{axis['source_volume_rows']}行，按已声明截至2026-09-30的{axis['admitted_source_rows']}行XNYS轴归一；"
        f"{axis['unused_source_volume_rows']}个源未来行未使用，缺失仍未知，未压缩日历或延长账户。"
        '42项最终实现／Registry检查实际exit0，包含所有121个core定义的合成输入及依赖缺失检查。'
        '初次39通过／3失败为新增fixture漏字段与SkipAlpha异常类型预期，日志、JUnit、旧receipt和原测试均保留，生产公式与门槛未改。', '',
        f"独立审计{len(verified['checks'])}项检查通过；直接重读2517075个HLC值及839025个volume／事件单元，"
        f"{counts['finite_signed_pair_cells']}个有效日q／开方误差0，20790个月单元最大差2.22e-16，20336个因子值最大差6.94e-18。"
        '20314个有效标签及444496个持有区间价格格独立核对一致；84行IC与420个分组点误差约5.55e-17／1.33e-15。'
        '全段／半段有重叠，不是84个独立时点；分组曲线是预测诊断，不是扣费资金NAV。'
        '3个真实历史截点各做未来OHLC／量扰动及截断，7次原生loader调用的既往月估计完全一致。', '',
        '审计首轮通过后仅将JSON计数字段名从nonordinary改为union，保留首轮回执及完整追加日志，未更改数值或源规则。'
        '来源Definition1页码描述亦有已保留修正：实际PDF11／printed10，初始PDF10为模型假设页；补充视觉核对未重跑GET／DocReader。', '',
        '实际隔离SDM只有1个disabled因子、0条SQLitebench，稳定备份已读回；未注册策略或创建账户。'
        '核心库现121个定义=3上游＋112研究＋6既有crypto validated，新增有效股票alpha仍0。'
        '当前版本公开价格、固定2022US495、历史首次可得及行动全集未认证，且窗口已反复观察，不声称独立样本外。'
        '原基准14份财务文件SHA精确一致。没有新行情、SEC、分红／公司行动请求、订单、部署或运行服务变更。', '',
        '[筛选结果](screen_results.json) · [独立核验](independent_verification.json) · [冻结协议](protocol.json) · '
        '[事前单位修订](prefeature_unit_mask_amendment.json) · [来源](source_metadata.json) · '
        '[SQLite读回](actual_store_readback.json) · [证据清单](evidence_manifest.json)', '',
        f"来源：[固定AR2代码]({p['source_files']['ar.R']['url']})、[作者大学论文PDF]({p['source_files']['ar2017.pdf']['url']})。"]
    (HERE/'README.md').write_text('\n'.join(lines)+'\n')
    save(HERE/'results.json', dict(status='closed_predictively_rejected', screen=result,
        distinct_tests_passed=42, independent_checks_passed=len(verified['checks']),
        source_GETs=6, native_DocReader_calls=66, native_loader_calls=probes['actual_native_loader_calls'],
        new_Registry_definitions=1, new_accepted_stock_alphas=0, core_total=121,
        actual_factor_analysis_calls=3, actual_accounts=0, actual_benches=0,
        calendar_cagr=None, max_drawdown=None, original_financial_files_exact=14,
        goal_complete=False, independent_OOS=False, orders=0, services_changed=False))
    paths = [q for q in HERE.rglob('*') if q.is_file() and '__pycache__' not in q.parts
             and q.name != 'evidence_manifest.json' and not q.name.endswith(('-shm','-wal'))]
    logical = sum(q.stat().st_size for q in paths)
    inodes = {(q.stat().st_dev,q.stat().st_ino):q.stat().st_blocks*512 for q in paths}
    allocated = sum(inodes.values())
    assert logical < p['resources']['maximum_logical_study_bytes']
    assert allocated < p['resources']['maximum_new_allocated_bytes']
    assert shutil.disk_usage(HERE).free > p['resources']['minimum_free_bytes']
    save(HERE/'evidence_manifest.json', dict(sealed_at=datetime.now(timezone.utc).isoformat(),
        files={str(q.relative_to(HERE)):sha(q) for q in sorted(paths)},
        resources=dict(logical_bytes=logical, unique_allocated_bytes=allocated),
        excludes=['__pycache__', 'SQLite transient -wal/-shm'],
        SQLite_authority='strategy_store_closed.sqlite',
        actual_factor_analysis_calls=3, actual_accounts=0, actual_benches=0,
        calendar_cagr=None, max_drawdown=None, goal_complete=False))
    print('SEALED_AR2_PREDICTIVE_REJECTION', len(paths), sha(HERE/'evidence_manifest.json'), flush=True)


if __name__ == '__main__':
    main()
