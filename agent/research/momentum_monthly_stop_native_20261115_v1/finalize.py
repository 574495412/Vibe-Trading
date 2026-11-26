"""Seal actual native funded failure, source boundaries and audit provenance."""
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import sqlite3

from freeze import HERE, ROOT, read, save, sha


def git_hash(kind, body):
    return hashlib.sha1(kind.encode()+b' '+str(len(body)).encode()+b'\0'+body).hexdigest()


def main():
    assert not (HERE / 'evidence_manifest.json').exists()
    p = read(HERE / 'protocol.json'); result = read(HERE / 'native_results.json')
    audit = read(HERE / 'independent_verification.json'); prefix = read(HERE / 'native_prefix_verification.json')
    assert result['attempts'] == result['actual_completed_accounts'] == result['actual_initial_benches'] == 4
    assert len(prefix['checkpoints']) == 6
    assert not any(a['meets_50_25'] for a in result['accounts'])
    frozen = read(HERE / 'implementation_freeze.json')
    for group in ['owner_hashes','input_hashes']:
        for name,digest in frozen[group].items():
            assert sha(name) == digest, name
    for cost, names in p['original_financial_hashes'].items():
        for name,digest in names.items():
            assert sha(Path(p['baseline_runs'][cost]) / name) == digest
    # Verify the stored Git object path, independently of the local Git cache.
    source = read(HERE / 'source_receipts.json')
    commit = (HERE / 'references/github_commit.raw').read_bytes()
    tree = (HERE / 'references/github_root_tree.raw').read_bytes()
    assert git_hash('commit',commit) == p['source_commit']
    assert git_hash('tree',tree) == commit.splitlines()[0].decode().split()[1]
    roots = {}; offset = 0
    while offset < len(tree):
        end = tree.index(b'\0',offset); name = tree[offset:end].split(b' ',1)[1].decode()
        roots[name] = tree[end+1:end+21].hex(); offset = end+21
    for receipt in source['receipts']:
        if 'source' in receipt:
            body = (HERE / 'references' / ('github_'+receipt['source'])).read_bytes()
            assert git_hash('blob',body) == roots[receipt['source']] == receipt['git_blob']
            assert hashlib.sha256(body).hexdigest() == receipt['sha256']
    save(HERE / 'source_object_verification.json',dict(commit=p['source_commit'],
        raw_commit_tree_and5root_blobs_verified=True, no_reference_code_execution=True,
        primary_PDF_sha256=sha(HERE / 'references/HZZ2014_conference.pdf'),
        native_document_pages=43, native_document_quality='no_ocr_needed', visual_method_page=7))
    dbpath = HERE / 'runtime/strategy_store.db'
    connection = sqlite3.connect(dbpath.as_uri()+'?mode=ro',uri=True)
    assert connection.execute('select count(*) from bench_history').fetchone()[0] == 4
    assert connection.execute("select count(*) from artifacts where status='disabled'").fetchone()[0] == 4
    snapshot = HERE / 'runtime/strategy_store_snapshot.db'
    target = sqlite3.connect(snapshot); connection.backup(target); target.close(); connection.close()
    save(HERE / 'actual_store_readback.json',dict(initial_benches=4,disabled_research_strategies=4,
        snapshot_sha256=sha(snapshot), WAL_aware_consistent_backup=True))
    receipts = read(HERE / 'runtime/tool_receipts.json')
    links = [r for r in receipts if r['tool']=='link_autopilot_backtest']
    assert len(links)==4 and all(r['result']['status']=='ok' for r in links)
    save(HERE / 'process_receipts.json',dict(
        public_git_clone=dict(session=33740,exit_code=0),
        initial_capture=dict(session=65547,exit_code=1,reason='Git promisor TLS failure after2successful blobs'),
        HTTPS_source_completion=dict(session=4197,exit_code=1,reason='4sourceHTTPsuccesses then native document root rejection'),
        native_document_read=dict(session=75967,exit_code=0,pages=43,no_new_HTTP=True),
        tests_initial=dict(session=14784,exit_code=1,passed=49,failed=2,reason='Synthetic split fixtures missing required source evidence'),
        tests_second=dict(session=96087,exit_code=1,passed=50,failed=1,reason='Test used nonexistent FillRecord.size'),
        tests_final=dict(session=22872,exit_code=0,distinct_cases=51),
        freeze=dict(session=88967,exit_code=0), native4accounts=dict(session=34861,exit_code=0),
        first_audit=dict(session=18776,exit_code=1,reason='Omitted report-only elective_replacements key'),
        audit_v2=dict(session=61462,exit_code=0,account_or_rule_reruns=0),
        native_observer_prefix=dict(session=6371,exit_code=0,checkpoints=6),
        new_market_dividend_or_action_requests=0, orders=0, services_changed=False))
    by = {a['key']:a for a in audit['accounts']}
    rows = []
    for label,key in [('原组合／标准','control_standard'),('月内止损／标准','stop_standard'),
                      ('原组合／双倍成本','control_stress'),('月内止损／双倍成本','stop_stress')]:
        a = by[key]
        rows.append(f"| {label} | {a['calendar_cagr']:.2%} | {abs(a['max_drawdown']):.2%} | {a['fees']:.2f} | {a['fill_count']} |")
    report = f'''# 月内参考价止损：4个原生账户完成，候选拒绝

完成4次真实hypothesis/config/SignalEngine/backtest/link及4条实际SQLite initial bench，4个隔离研究记录均disabled。两份关闭止损对照的14个主要财务文件与原封存SHA逐字节一致；新规则显著降低收益并加深回撤，全部未达50%年化／25%回撤。保留失败，不改10%阈值、参考价、观察时点、股票、预算或再入场规则挽救。

| 方案 | 扣费日历年化 | 最大回撤 | 总佣金USD | 实际成交数 |
|---|---:|---:|---:|---:|
{chr(10).join(rows)}

同窗口2023Apr3–2026Sep30、USD10000、固定2022US495及8个执行继承代码、无杠杆、整股、原结算、全部现金分红排除。标准单边佣金0.3%／最低USD1，滑点0.1%；压力全部翻倍，不能用GitHub例子的较低费用替代。保留原42次月度选股、Top10/drop1和0.5–1.0自适应预算。年化按365.25／实际日历跨度，原生bench另有252bar口径。

## 来源与规则区别

原始来源为CICF公开的Han/Zhou/Zhu October2014会议稿，43页经项目DocReaderTool逐页提取且未截断；核对方法页1–9，并渲染／目视核对第7页公式及成交假设。所有页实际质量标记为no_ocr_needed；read_sources最初把这个标记误计成43个issue，source_review明确更正，原始提取结果保留。没有依赖被拒绝的SSRN页面内容，也没有把2014方法称为2016修订版。

论文用上月末收盘为参考，研究月度动量多空组合，日开／收盘触及后假定当日阈值或开盘平仓，退出所得投T-bill。本地只借用固定10%月内价格边界，沿用已有多因子多头组合，以已完成日收盘确认、最早下一原生开盘卖出，余款保留零息现金。这些是明确的因果执行／组合改编，不能以本轮失败反证原论文多空结果，亦不能冒充完整论文复现。

另固定GitHubBiplab-Ghosh/Momentum_StopLoss@93787152b509140e840020a6ccd2cc913d904c2c，检查README／config和止损参考价、监测核。README仍说上月收盘，实际核改成首日开盘并有缺价回填；频率、资金、费用及变体数量也不同。未采用这些变更，未执行／导入／复制该独立账户代码，没有根LICENSE，不称成熟或已验证策略。归档commit/tree/rootblob链与5份文本SHA均独立核对。

初次Git缺失blob下载遇TLS错误，原日志保留；普通验证HTTPS取得3个固定blob并匹配Git对象，另1次原会议PDF GET。没有禁用TLS、改变身份、重试被拒绝SSRN或重新抓取已有文件。第二次只在文档根门禁失败，显式将本研究目录加入进程级允许根后，复用已抓字节完成原生阅读，未改运行服务或全局配置。

## 本地原生执行

扩展既有EquityProfitGuardMixin，新增显式US模式month_reference_loss10；默认和旧两种模式保持。新monthly_price_stop核取得精确前一XNYS月末收盘，按已准入拆股转换单位；无精确参考价不借旧价或入场价。存续／继承的其他行动未有相对价格谱系合同时保持UNKNOWN。此次4个账户均完整，没有以删股或缩窗绕过行动问题。

每日已完成收盘≤参考价×0.90时提交原生下一开盘减仓；触发意图在本月粘滞，同月禁止重入。下月先重置参考／意图再按原计划选股，月末最后收盘的旧月触发不强制在新月产生冗余卖买。实际退出仍受跳空、费用、容量、交收及整股约束，不在阈值虚构成交。10%是月内参考边界，不是成交损失或账户回撤保证。

两份候选各有94次实际退出；这些是同窗口两档成本下的路径记录，不是188个独立事件。标准平均股票敞口80.69%→68.49%，总佣金672.08→912.88。路径、后续保留股票、资金可用性和费用同时改变，不能把全部收益下降只归因于佣金。没有新增Registry定义或factor_analysis，因为这里是持仓退出规则，不是横截面预测因子。

## 验证与保留记录

51项相关检查通过，含12个新月度时钟／精确参考／拆股／触线／次开盘／月内封锁／月末重置／未来扰动／关闭一致性案例，39个既有保护回归案例。初次2个合成拆股fixture缺source字段，次次1个测试引用不存在FillRecord.size，均保留，修复测试后通过；金融阈值和执行规则未按收益调整。

独立逐笔还原全部{audit['fills_checked']}笔成交、{audit['NAV_rows_checked']}行NAV、{audit['target_cells_checked']}个目标单元，并核对手续费、资金结算、已知权利和42次实际持仓选股。最大NAV误差{max(a['max_nav_error'] for a in by.values()):.3g}USD、现金误差{max(a['max_cash_error'] for a in by.values()):.3g}USD。14,678次真实收盘观察逐个核对参考月、拆股单位、持仓数量和粘滞触发；188笔实际保护退出均匹配已完成观察和下一XNYS开盘。

初次独立审计仅缺少复用报告要求的elective_replacements字段；原审计及错误保留，v2只补诊断元数据并换辅助导入，主SignalEngine、引擎、目标、成交、费用和4个账户没有重跑或改变。独立审计和主策略分别冻结／记录；不是独立模拟账户提供收益。

两个真实候选各首／中／末三个已对账资金收盘快照，实际重放原生观察函数、扰动未来量价和行动、截断未来输入，6个检查点精确相同。这是观察函数前缀核验，不是6次新账户回测或所有路径证明。当前历史／股票池已多次研究，不是独立样本外，未进行纸面或实盘认证。

原标准／压力基准14个主要财务文件仍逐字节不变，原可变数据库的历史保管缺口不在本轮声称解决。没有新增行情、分红或公司行动请求、下单、部署、提交推送或运行服务变更。50%／25%目标保持未完成。

[冻结协议](protocol.json) · [原生结果](native_results.json) · [独立对账](independent_verification.json) · [真实观察函数前缀](native_prefix_verification.json) · [源核对](source_review.json) · [检查](tests_passed.log) · [原生工具回执](runtime/tool_receipts.json) · [审计修正](audit_extension_receipt.json) · [证据清单](evidence_manifest.json)

来源：[原2014会议稿](https://www.cicfconf.org/sites/default/files/paper_811.pdf)、[固定GitHub实现参考](https://github.com/Biplab-Ghosh/Momentum_StopLoss/tree/93787152b509140e840020a6ccd2cc913d904c2c)。来源结果不认证本地收益。
'''
    (HERE / 'README.md').write_text(report)
    save(HERE / 'final_status.json',dict(status='rejected_complete_native_accounts', actual_accounts=4,
        actual_initial_benches=4, disabled_research_strategies=4, original14control_financial_files_exact=True,
        goal_complete=False, independent_OOS=False, new_accepted_strategies=0, orders=0, services_changed=False))
    owners = HERE / 'owner_sources'; owners.mkdir()
    for name,digest in frozen['owner_hashes'].items():
        file = Path(name)
        if file.is_relative_to(ROOT / 'agent') and not file.is_relative_to(ROOT / 'agent/research'):
            target = owners / str(file.relative_to(ROOT)).replace('/','__'); target.write_bytes(file.read_bytes())
            assert sha(target)==digest
    files = {}
    for path in HERE.rglob('*'):
        if not path.is_file() or '__pycache__' in path.parts or 'github.git' in path.parts:
            continue
        if path.name in {'strategy_store.db','strategy_store.db-wal','strategy_store.db-shm'}:
            continue
        files[str(path.relative_to(HERE))]=sha(path)
    save(HERE / 'evidence_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(), files=files,
        excluded=['Mutable isolated SQLite/WAL/SHM','Public Git cache','__pycache__'],
        actual_complete_accounts=4, actual_initial_benches=4, goal_complete=False))
    print('SEALED_MONTHLY_STOP',len(files),sha(HERE / 'evidence_manifest.json'),flush=True)


if __name__=='__main__':
    main()
