"""Seal the completed, economically rejected native CORN experiment."""
from datetime import datetime, timezone
from pathlib import Path
import shutil
from common import HERE, read, save, sha


def main():
    assert not (HERE/'evidence_manifest.json').exists()
    p = read(HERE/'protocol.json')
    r = read(HERE/'native_results.json')
    v = read(HERE/'native_verification.json')
    s = read(HERE/'independent_source_audit.json')
    c = read(HERE/'independent_cash_audit.json')
    t = read(HERE/'test_receipt.json')
    receipts = read(HERE/'process_receipts.json')
    assert r['completed_accounts'] == r['actual_initial_benches'] == 4
    assert not any(row['meets_50_25'] for row in r['accounts'])
    assert v['status'] == 'verified_four_actual_native_accounts_and_benches'
    assert s['status'] == 'passed' and s['checks_failed'] == 0
    assert s['actual_CORN_selector_calls'] == 84 and s['actual_subprocess']['exit_code'] == 0
    assert c['status'] == 'passed' and c['actual_accounts_audited'] == 4
    assert t['distinct_tests'] == 73 and t['actual_exit_code'] == t['failed'] == t['errors'] == t['skipped'] == 0
    assert sha(HERE/'independent_source_audit.py') == s['audit_script_sha256']
    assert sha(HERE/'independent_cash_audit.py') == c['attempts'][-1]['script_sha256']
    for value in receipts.values():
        if isinstance(value, dict) and 'actual_exit_code' in value:
            assert value['actual_exit_code'] == 0
    frozen = read(HERE/'implementation_freeze.json')
    for group in ['owners', 'inputs', 'risk_inputs']:
        for path, digest in frozen[group].items():
            assert sha(path) == digest, path
    for path, digest in s['source_evidence_hashes'].items():
        assert sha(path) == digest
    for row in c['audits']:
        for name, digest in row['actual_artifact_sha256'].items():
            assert sha(Path(row['run_dir'])/'artifacts'/name) == digest
    for path, digest in p['original14financial_files_exact'].items():
        assert sha(path) == digest
    assert len(read(HERE/'native_document_readback.json')) == 5
    for row in read(HERE/'source_receipts.json'):
        assert row['status'] == 200 and sha(row['path']) == row['sha256']
    by_key = {row['key']: row for row in r['accounts']}
    lines = ['# CORN历史形态匹配配置：完整原生账户拒绝', '',
        '**结论：单expert CORN的月度Top10股票适配年化8.90%、最大回撤28.90%，低于原组合，未达到50%／25%目标。保留失败与原基准。**', '',
        '统一合同：USD10,000、2023-04-03至2026-09-30、877个NAV日、固定2022美国495股及原8个执行继承代码、整数股现金结算、无杠杆、全部现金分红排除。'
        '标准每边佣金0.3%／最低USD1、滑点0.1%；压力成本全部双倍。日历年化取真实原生NAV与完整日历天数，原生252-bar年化另存。', '',
        '| 规则 | 标准扣费年化 | 最大回撤 | 双倍成本年化 | 最大回撤 |',
        '|---|---:|---:|---:|---:|']
    for policy, label in [('baseline', '原股票组合等权（对照）'), ('corn', 'CORN配置')]:
        standard, stress = [by_key[policy+'_'+cost] for cost in ['standard', 'stress']]
        lines.append(f"| {label} | {standard['calendar_cagr']:.2%} | {-standard['max_drawdown']:.2%} | {stress['calendar_cagr']:.2%} | {-stress['max_drawdown']:.2%} |")
    lines += ['',
        '四个账户均实际完成hypothesis/config/scaffold/SignalEngine/backtest/link链，各有一条实际SQLite初始bench。'
        '四个研究hypothesis关闭为本阶段目标rejected，四个SDM记录disabled。原基准标准／压力各7份财务文件与旧结果散列精确一致，'
        '不是重新优化原基准。旧IBS、OLMAR、PAMR、EG、Kelly及全部其他失败保持不变。', '',
        '来源为Marigold/universal-portfolios固定提交00af0d4ce30c184a212203c3dcb2cb76a820f925的corn.py、tools.py、algo.py与完整FMIT许可。'
        '四个文件直采均200，源码SHA固定；源文件只归档阅读，新quantlib模块按公式独立实现，没有执行来源财富模拟器或发送反馈消息。'
        '五个连续文本片段经原生DocReader完整非截断读取，重组覆盖全部四个源文件。', '',
        '这是源码默认window5、rho0.1的单expert：用最新5期跨股票价格比形态，与历史5期窗口计算相关性，取相关性≥0.1窗口的已知后继收益。'
        '配置最大化mean(log(max(1+(C−1)w,0.0001)))，约束w≥0且sum(w)≤1，未投入的质量以现金相对收益1保留。'
        '没有将权重再归一化为满仓，没有把它误写成纯sum1或log(Cw)。源码注释推荐rho0并未采用。', '',
        '单次确定性SLSQP使用预冻结解析梯度、迭代与精度合同，并通过可行性及KKT检查；不复制源码随机扰动或不成功时零权重的救援。'
        '匹配后继全部至少0.0001才进入有证书的凹目标域，否则UNKNOWN；不删除不利已知后继。无匹配等权是来源规则，不能用于填补未知当前形态或求解失败。', '',
        '现有原生选择接口接收真实资金持仓。保留原月度Top10/drop1和0.5–1预算，仅将所选股票权重替换为budget×CORN权重；每个账户使用自身实际持仓，'
        '不偷用基准未来成员。历史从2020年实际完整XNYS网格开始，使用截至上一决策收盘的所有可用日比率，首行保持NaN。'
        '当前5期必须完整；历史pattern＋successor有缺失／非普通事件时，该完整窗口不参与，原日历不压缩、不ffill。'
        '这是明确的输入与月度成员适配，不采用来源REPLACE_MISSING。', '',
        f"核验：73项实现测试实际exit0、零失败／错误／跳过，发生在新资金账户之前。3个预选历史截点各做完整、未来扰动和截断，共9次原生数学调用一致。"
        f"独立源码审计{s['actual_CORN_selector_calls']}次真实selector、{len(s['checks'])}项检查通过；"
        f"核对{s['summary']['valid_pattern_successor_candidates']}个有效历史候选、{s['summary']['matched_successor_observations']}个匹配，"
        f"未知完整窗口排除{s['summary']['excluded_unknown_pattern_successor_candidates']}个，标量相关系数最大差{s['summary']['max_correlation_error_vs_source']:.3g}，阈值分类零差异。"
        '这些计数包含标准／压力重复历史，不当作独立样本。', '',
        f"实际配置固定KKT最大误差{s['summary']['max_frozen_KKT_residual']:.3g}<1e-7；额外全局一阶差距另报，不替换冻结标准。"
        '每次只有1–4只正目标权重，2次保留非零来源现金，最高为风险预算内部的15.22%；实际持仓和可用资金仍由原生账户决定。'
        '这些是实际配置描述，不是已经证明的亏损因果归因。实际未触发无匹配、常数相关或未知当前窗口分支，其守卫只由对应测试验证。', '',
        '独立资金审计只读取真实成交／报价／现金／应收／仓位，不生成替代收益引擎。核对3508行NAV及3508行现金记录、834笔成交、420笔应收款；'
        '费用、滑点、名义成交金额、无杠杆保证金及仓位误差均0，NAV最大误差约USD7.28e-12，settled cash约USD8.19e-12。'
        '逐买无现金透支，T+2／T+1到期日和inclusive due-day现金锁吻合。实际只触发各账户NVDA拆股；未触发的并购claim分支不称本批通过。', '',
        '初次输入测试的NaT异常类型错误及数学测试的−1浮点等号fixture失败均保留。修正及最终73项测试发生于账户前，未改冻结经济参数。'
        '两个独立审计本批首轮均通过。原生run_card通用配置／模型来源警告保留，实际现金规则以journal、成交和应收款核对，不能用配置标签替代。', '',
        '新增Registry定义与FA均0：本研究是既有Registry多因子选股上的配置规则，非新单股票预测因子。'
        '源码单expert不称完整CORN-U/K，不移植来源论文收益或普适性证明。作者机构页确认论文2011年；全文下载403与不可达来源未重试，未声称读过全文。'
        'GitHub历史API403后停止，当前固定代码字节未认证为2023年前版本。'
        '当前版本价格、固定股票池／幸存偏差、事件支持与重复观察窗口局限保留，没有独立样本外或实盘资格。', '',
        '同轮Turtle System1来源准入另行封存：原文与当前官方实现有差异，日OHLC不能唯一确定假想多空交易胜负。该项0账户／0bench、收益null，不与本CORN账户混计。'
        '没有新增股票行情、分红／公司行动采集、订单、部署或运行服务变更；50%／25%总目标继续。', '',
        '[原生账户](native_results.json) · [SQLite与全部工件核验](native_verification.json) · '
        '[独立来源配置审计](independent_source_audit.json) · [独立资金审计](independent_cash_audit.json) · '
        '[冻结协议](protocol.json) · [证据清单](evidence_manifest.json)', '',
        f"来源：[固定CORN源码]({p['source_url']})、[作者机构论文记录](https://ink.library.smu.edu.sg/sis_research/2265/)。"]
    (HERE/'README.md').write_text('\n'.join(lines)+'\n')
    totals = {name: sum(row[name] for row in c['audits']) for name in
              ['equity_rows', 'cash_journal_rows', 'actual_fill_count', 'native_sale_and_claim_receivables_checked']}
    save(HERE/'results.json', dict(status='closed_economically_rejected', account_results=r,
         source_audit_summary=s['summary'], independent_source_checks=len(s['checks']),
         independent_source_selector_calls=84, independent_cash_totals=totals,
         distinct_unit_tests_passed=73, native_source_DocReader_calls=5,
         frozen_owners=v['frozen_owners'], original_financial_files_exact=14,
         new_Registry=0, new_FA=0, independent_OOS=False, goal_complete=False,
         orders=0, services_changed=False))
    paths = [q for q in HERE.rglob('*') if q.is_file() and '__pycache__' not in q.parts
             and q.name != 'evidence_manifest.json' and not q.name.endswith(('-shm', '-wal'))]
    old = set()
    for run in p['baseline_runs'].values():
        for q in (Path(run)/'artifacts').glob('ohlcv_*.csv'):
            stat = q.stat()
            old.add((stat.st_dev, stat.st_ino))
    inodes = {(q.stat().st_dev, q.stat().st_ino): q.stat().st_blocks*512 for q in paths}
    resources = dict(logical_bytes=sum(q.stat().st_size for q in paths),
        unique_allocated_bytes=sum(inodes.values()),
        new_allocated_excluding_existing_quote_inodes=sum(n for i,n in inodes.items() if i not in old),
        free_bytes=shutil.disk_usage(HERE).free)
    assert resources['logical_bytes'] < p['resources']['maximum_logical_study_bytes']
    assert resources['new_allocated_excluding_existing_quote_inodes'] < p['resources']['maximum_new_allocated_bytes']
    assert resources['free_bytes'] > p['resources']['minimum_free_bytes']
    save(HERE/'evidence_manifest.json', dict(sealed_at=datetime.now(timezone.utc).isoformat(),
        files={str(q.relative_to(HERE)): sha(q) for q in sorted(paths)}, resources=resources,
        excludes=['__pycache__', 'SQLite transient -wal/-shm'],
        SQLite_authority='strategy_store_closed.sqlite', actual_attempts=4,
        completed_accounts=4, actual_initial_benches=4, new_allocation_rules=1,
        unchanged_baseline_cost_controls=2, goal_complete=False))
    print('SEALED_CORN_ECONOMIC_REJECTION', len(paths), sha(HERE/'evidence_manifest.json'), flush=True)


if __name__ == '__main__':
    main()
