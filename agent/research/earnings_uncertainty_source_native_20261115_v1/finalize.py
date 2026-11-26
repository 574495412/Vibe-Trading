"""Read actual native diagnostics/store and seal this rejected candidate."""
from datetime import datetime, timezone
from pathlib import Path
import sqlite3

from freeze import HERE, ROOT, read, save, sha


def main():
    assert not (HERE / 'evidence_manifest.json').exists()
    result = read(HERE / 'screen_results.json')
    audit = read(HERE / 'independent_verification.json')
    assert result['actual_factor_analysis_calls'] == 6
    assert not result['conditional_account_admission'] and not result['predictive_gate']
    assert result['native_accounts'] == result['native_benches'] == 0
    assert audit['source_excerpts_independently_counted'] == 5678 and audit['decision_cells'] == 20790
    assert audit['IC_cells_checked'] == 168 and audit['group_NAV_cells_checked'] == 840
    for name, digest in read(HERE / 'implementation_freeze.json')['files'].items():
        assert sha(name) == digest, name
    corpus = read(HERE / 'existing_corpus_freeze.json')['files']
    for name, digest in corpus.items():
        assert sha(name) == digest, name
    original = read(HERE.parent / 'vix_term_structure_native_20261115_v1/original_baseline_readback.json')
    assert sha(original['parent_sealed_manifest']) == original['parent_manifest_sha256']
    assert len(original['original14financial_files_exact']) == 14
    for name, digest in original['original14financial_files_exact'].items():
        assert sha(name) == digest, name
    save(HERE / 'original_baseline_readback.json', original)
    source = HERE / 'runtime/sdm/strategy_store.db'
    # A read-only observer may leave an empty WAL/SHM. Do not delete it or
    # assume the main file alone is the committed database; SQLite.backup
    # reads the consistent committed view through the normal WAL-aware VFS.
    source_files = [source] + [p for suffix in ['-wal']
                               if (p := source.with_name(source.name + suffix)).exists()]
    before_backup = {str(p): dict(bytes=p.stat().st_size, sha256=sha(p)) for p in source_files}
    connection = sqlite3.connect(source.as_uri() + '?mode=ro', uri=True)
    states = connection.execute('select status,count(*) from artifacts group by status').fetchall()
    benches = connection.execute('select count(*) from bench_history').fetchone()[0]
    assert states == [('disabled', 1)] and benches == 0
    snapshot = HERE / 'runtime/strategy_store_snapshot.db'
    target = sqlite3.connect(snapshot); connection.backup(target); target.close(); connection.close()
    for name, row in before_backup.items():
        assert sha(Path(name)) == row['sha256'], name
    save(HERE / 'actual_store_readback.json', dict(states=states, actual_bench_rows=benches,
         snapshot=str(snapshot), snapshot_sha256=sha(snapshot), isolated_research_records=1,
         runtime='Project .venv Python3.11 SQLite3.51.1', source_and_WAL_before_backup=before_backup,
         observer_note='Two system-python read-only probes could not open the DB;project-runtime read-only queries succeeded. No DB mutation or run restart used.'))
    save(HERE / 'process_receipts.json', dict(
         public_git_clone=dict(session=74190, exit_code=0), source_capture=dict(session=88700, exit_code=0),
         tests_initial=dict(session=54737, exit_code=1, result='21passed/2missing synthetic-extra fixture cases'),
         tests_fixture_fixed=dict(session=46235, exit_code=0, distinct_tests=23),
         tests_with_panel=dict(session=12571, exit_code=0, distinct_tests=24),
         protocol_freeze=dict(session=19597, exit_code=0), native_screen=dict(session=18190, exit_code=0),
         independent_verification=dict(session=38650, exit_code=0),
         initial_seal_observer=dict(session=17341, exit_code=1, reason='Overstrict absence-of-WAL assertion;preserved and replaced by WAL-aware consistent backup'),
         new_issuer_text_or_financial_requests=0, author_documentation_HTTP_GETs=1,
         public_Git_operations_separate=True, orders=0, services_changed=False))
    coverage = read(HERE / 'runtime/source_coverage.json')
    dedup = read(HERE / 'runtime/deduplication.json')
    rows = []
    for label, key in [('完整42月', 'all'), ('前21月', 'first_half'), ('后21月', 'second_half')]:
        s = result['summaries']['raw'][key]
        rows.append(f"| {label} | {s['ic_mean']:.6f} | {s['ir']:.4f} | {s['ic_positive_ratio']:.2%} |")
    report = f'''# 公告摘录不确定性：原生预测筛选未通过

固定LM2014金融词典的不确定性词占比已接入本地原生加载模块及Registry。完成6次真实factor_analysis（新指标与同覆盖基准，各全期／前后半段），未通过事前冻结的预测门槛。没有新资金账户、账户收益、bench或新增有效alpha；50%年化／25%回撤目标仍未完成。

| 样本 | IC均值 | IR | 正IC比例 |
|---|---:|---:|---:|
{chr(10).join(rows)}

事前门槛为IC>0.03、IR>0.5、正IC比例>55%，完整及两个半段均须通过。每期210–381只可比较股票，覆盖门槛通过，但预测力失败；不反转符号、改文本范围、词典年份、持有期或阈值来挽救。分组曲线是预测诊断，不是扣费资金账户净值。此前FinBERT及语调变化失败保留，未重新训练这些模型。

## 来源及本地假设

参考quanteda.sentiment0.3固定提交90838a5600a91658d944d2f0e7d6de003818afcc（Git提交日期2022Aug9），读取完整构造代码、文档、元数据及LM2014原始词典。Git对象SHA1及词典路径的commit/tree/blob链、原始字节SHA256、所有类别行数均校验。词典UNCERTAINTY实际297词；文档无关的strong-modal类别写68，原始文件只有15，差异保留，不影响本轮297词类别。R代码只阅读归档，没有复制或执行，未安装R或第三方模型。

原作者金融词典不是这项月度多头收益策略。负方向“较低不确定性可能改善排序”是事前冻结的本地假设，不声称LM2011已经证明负向月度收益溢价，也不声称完整10K方法复现。归档说明允许个人研究、商业许可另行取得；字典仅留本地研究，未作商业部署或商业权利认证。当前作者网页介绍的2025词典未用于历史输入，未依照年份字段倒推被删词。

只复用已归档的原8K2.02／唯一EX99.1发行人叙述摘录，保留原事件选择、清洗、免责边界和首64个合格句上限。原7495一类计数未使用；准确的原不同事件数为7459，其中5678份text_ready、1781份UNKNOWN。按ASCII字母切分、大小写统一、计出现次数、不词干化、不识别否定；不确定词数除以全部词数。合法文本没有匹配词才为0；缺失文件、歧义发行人／附件和无合格叙述保持UNKNOWN。

42×495共20790个原决策单元中，14462个有可验证摘录，按原基准可选掩码剩14429个有限因子值。6572个有值单元触及64句截断，因而它是摘录特征，不冒充整份公告或全面新闻情绪。当前抓取及Git日期不能认证历史首次交付；源acceptance+1h与完成窗口在实际XNYS close+5min之前逐个核对。

## 实际原生链与验证

本地0.1.18加研究扩展，HEAD915f2713e2d5476a26663c69f32c5a9a1d4bea64。所有新摘录值计算前冻结协议、实现、输入和54,665个既有源文件哈希，并与父研究封存清单匹配。主指标由原生earnings_uncertainty_panel及Registry计算；诊断来自实际FactorAnalysisTool。1个隔离SDM研究记录disabled，实际SQLite bench_history为0，稳定备份已保存。core103=3upstream+94research+6validatedcrypto，是数学定义库存，不是103个有效股票alpha。

24项最终相关检查通过，含15个新输入／时钟／词数／面板／Registry案例和9个既有全库案例。初次2个既有全库案例因合成fixture未提供新extra失败，保留日志，修复fixture后通过；23项中间检查包含在24项最终检查内，不相加。独立逐字符计数重算全部5678份实际摘录及20790个单元；实际解压首／中／末三份原始EX99.1，重新运行既有清洗，叙述与原缓存一致。

真实扰动2624份未来叙述，并真实截断未来源集合，原生10890个历史面板单元精确不变。同覆盖基准掩码独立核对；20,314个有限标签逐个匹配名义股价的下一实际XNYS月末端点，不加现金分红。按工具真实默认CSV解析重新计算168个IC、840个分组NAV单元，最大误差分别{audit['max_IC_error']:.3g}／{audit['max_group_NAV_error']:.3g}。同窗口曾多次研究，不是独立样本外。

固定候选清单有{len(dedup['compared'])}个可支持缓存比较、{len(dedup['skipped'])}个支持不足／缺失项；最大平均绝对Pearson{dedup['compared'][0]['mean_abs_pearson']:.4f}，没有>.99重复。这只覆盖所列缓存，不证明独立alpha或覆盖全部Registry。原标准／压力基准14个主要财务文件与原封存SHA逐字节一致；不把原可变SQLite的保管缺口认证为解决。

## 新闻关注度来源准入

另检查Media Makes Momentum候选。原方法全文未取得，现有41/42孤立新闻源日也不是连续形成期覆盖，因此不把这些日快照冒充半年媒体关注度。来源准入未通过，0新因子／诊断／账户，缺口单列news_attention_admission.json，没有以“零新闻”填补缺失。

本轮0个新发行人公告／行情／分红／公司行动请求；1次作者文档网页HTTP GET及公开Git只读操作分别记录。没有下单、部署、提交推送或运行服务变更。原34.40%／19.98%基准和已有失败均保留。

[冻结协议](protocol.json) · [预测结果](screen_results.json) · [独立核对](independent_verification.json) · [真实FA回执](runtime/factor_receipts.json) · [来源](source_receipts.json) · [SQLite读回](actual_store_readback.json) · [最终检查](tests_panel.log) · [完整性清单](evidence_manifest.json)

来源：[固定GitHub字典实现](https://github.com/quanteda/quanteda.sentiment/tree/90838a5600a91658d944d2f0e7d6de003818afcc/sources/Loughran-McDonald)、[原作者词典说明](https://sraf.nd.edu/loughranmcdonald-master-dictionary/)。来源方法不认证本地交易收益。
'''
    # Do not introduce a misleading unused event count into the durable report.
    report = report.replace('原7495一类计数未使用；准确的原不同事件数为7459', '原不同事件数为7459')
    (HERE / 'README.md').write_text(report)
    save(HERE / 'final_status.json', dict(status='rejected_before_portfolio_combination',
        real_native_factor_analysis_calls=6, source_excerpts=5678, finite_factor_cells=14429,
        tests_passed=24, new_native_accounts=0, actual_bench_rows=0, disabled_research_records=1,
        original_baseline14financial_files_exact=True, effective_new_stock_alphas=0,
        calendar_CAGR=None, max_drawdown=None, goal_complete=False, independent_OOS=False))
    owners = HERE / 'owner_sources'; owners.mkdir()
    for name, digest in read(HERE / 'implementation_freeze.json')['files'].items():
        p = Path(name)
        if p.is_relative_to(ROOT / 'agent') and not p.is_relative_to(ROOT / 'agent/research'):
            target = owners / str(p.relative_to(ROOT)).replace('/', '__')
            target.write_bytes(p.read_bytes()); assert sha(target) == digest
    files = {}
    for p in HERE.rglob('*'):
        if not p.is_file() or '__pycache__' in p.parts or 'quanteda.git' in p.parts:
            continue
        if p.parent == HERE / 'runtime/sdm':
            continue
        files[str(p.relative_to(HERE))] = sha(p)
    save(HERE / 'evidence_manifest.json', dict(sealed_at=datetime.now(timezone.utc).isoformat(),
         files=files, excluded=['mutable isolated SQLite and sidecars', 'public Git object cache', '__pycache__'],
         linked_existing_corpus_file_count=len(corpus), linked_existing_corpus_hashes='existing_corpus_freeze.json',
         real_factor_analysis_calls=6, new_accounts=0, actual_bench_rows=0, goal_complete=False))
    print('SEALED', len(files), 'files', sha(HERE / 'evidence_manifest.json'), flush=True)


if __name__ == '__main__':
    main()
