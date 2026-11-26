"""Seal completed native accounts and retain the earlier UNKNOWN experiment."""
from datetime import datetime,timezone
from pathlib import Path
import platform,shutil,sqlite3
from common import HERE,ROOT,read,save,sha

def main():
    assert not (HERE/'evidence_manifest.json').exists()
    p=read(HERE/'protocol.json'); f=read(HERE/'implementation_freeze.json')
    r=read(HERE/'native_results.json'); audit=read(HERE/'independent_account_verification.json')
    for group in ['owner_hashes','input_hashes']:
        for name,digest in f[group].items(): assert sha(name)==digest,name
    correction=read(HERE/'audit_correction.json')
    assert sha(correction['old_auditor'])==correction['old_sha256']
    assert sha(correction['new_auditor'])==correction['new_sha256']
    assert r['actual_completed_accounts']==audit['complete_accounts']==6
    assert r['actual_initial_benches']==audit['actual_initial_benches']==6
    assert '95 passed' in (HERE/'tests_v2.log').read_text()
    prior=Path(p['prior_study']); manifest=read(prior/'evidence_manifest.json')
    assert sha(prior/'evidence_manifest.json')==p['prior_manifest_sha256']
    for name,digest in manifest['files'].items(): assert sha(prior/name)==digest,name
    original=read(HERE.parent/'vix_term_structure_native_20261115_v1/original_baseline_readback.json')
    for name,digest in original['original14financial_files_exact'].items(): assert sha(name)==digest,name
    save(HERE/'original_baseline_readback.json',original)
    dbpath=HERE/'runtime/accounts/strategy_store.db'; backup=HERE/'runtime/strategy_store_snapshot.db'
    with sqlite3.connect(dbpath.as_uri()+'?mode=ro',uri=True)as db,sqlite3.connect(backup)as snap:
        assert db.execute('select count(*)from bench_history').fetchone()[0]==6
        assert db.execute("select count(*)from artifacts where status='disabled'").fetchone()[0]==6
        db.backup(snap)
        rows=[dict(id=x[0],status=x[1])for x in db.execute('select id,status from artifacts')]
    save(HERE/'actual_store_readback.json',dict(snapshot_path=str(backup),snapshot_sha256=sha(backup),
        actual_initial_benches=6,disabled_artifacts=rows,logical_snapshot_after_terminal_runs=True))
    bykey={a['key']:a for a in audit['accounts']}; right_checks=[]
    for cost in p['costs']:
        run=Path(bykey['ranker_'+cost]['run_dir']); rights=read(run/'artifacts/stock_successor_entitlements.json')
        assert len(rights)==1 and rights[0]['symbol']=='PARA.US' and rights[0]['child']=='PSKY.US'
        assert rights[0]['cash_created']==rights[0]['fractional_shares_created']==0
        import json
        fills=[json.loads(x)for x in(run/'artifacts/fills.jsonl').read_text().splitlines()]
        child=[x for x in fills if x['symbol']=='PSKY.US']
        assert len(child)==1 and child[0]['timestamp'][:10]=='2025-08-08'
        assert child[0]['signed_quantity']==-rights[0]['whole_child_quantity']
        assert not any(x['timestamp'][:10]=='2025-08-07'for x in fills)
        right_checks.append(dict(cost=cost,stock_entitlement=rights[0],sale=child[0]))
    save(HERE/'successor_execution_readback.json',right_checks)
    achieved=any(bykey['ranker_'+c]['calendar_cagr']>=.5 and bykey['ranker_'+c]['max_drawdown']>=-.25 for c in p['costs'])
    assert not achieved,'Do not promote without additional validation'
    status=dict(status='execution_completion_complete_frozen_pairwise_economically_rejected',
        native_attempts=6,complete_accounts=6,complete_controls=4,complete_frozen_strategy_accounts=2,
        actual_initial_benches=6,new_primary_model_fits=0,new_factor_analysis_calls=0,new_Registry_definitions=0,
        previous_unknown_attempts_preserved=2,original14financial_files_exact=True,
        prior_seal_verified_files=len(manifest['files']),tests_passed=95,
        NAV_rows_checked=audit['NAV_rows_checked'],fills_checked=audit['fills_checked'],target_cells_checked=audit['target_cells_checked'],
        goal_complete=False,independent_OOS=False,broker_delivery_certified=False,production_eligible=False,
        orders=0,services_changed=False)
    save(HERE/'final_status.json',status)
    lines=['# 冻结联合排序策略：原生执行补全后的经济拒绝','',
        '补全原先在PARA合并处中断的两条冻结策略路径。6个新原生账户全部完成877期NAV并有6条实际SQLite初始bench；含4个对照，不是6个独立策略。未重训、重选参数、改分数、仓位或费用。原两次失败/UNKNOWN记录及3902文件旧封存完整保留。','',
        '| 规则 | 标准年化 | 最大回撤 | 双倍成本年化 | 最大回撤 |',
        '|---|---:|---:|---:|---:|']
    for policy,label in [('control','原503输入基准'),('expanded_control','504执行代码对照'),('ranker','原冻结联合排序')]:
        a,b=bykey[policy+'_standard'],bykey[policy+'_stress']
        lines.append(f"| {label} | {a['calendar_cagr']:.2%} | {-a['max_drawdown']:.2%} | {b['calendar_cagr']:.2%} | {-b['max_drawdown']:.2%} |")
    lines+=['',
        '新策略标准和压力两项均未达到净年化≥50%、最大回撤≤25%；收益也低于原基准。不反转分数或重调模型救回。本次结果替代的是新的完成路径判断，旧UNKNOWN实验仍保持其原始状态。','',
        '## 最小原生扩展与来源','',
        '既有[SEC原始8K](https://www.sec.gov/Archives/edgar/data/813828/000119312525175027/d52142d8k.htm)确认PARA Class B未作选择时获得1股新Class B；不采用现金选择、Class A比例或现金补偿。已缓存原始文件与解析文本哈希。',
        '[发行人发布的完成新闻稿](https://www.prnewswire.com/news-releases/skydance-media-and-paramount-global-complete-merger-creating-next-generation-media-company-302524343.html)精确时间08:48纽约；保留1小时缓冲后09:48，晚于开盘、早于收盘。原开盘接口不能直接套用。','',
        '扩展原生stock_successor与USCashAccountMixin：显式close阶段在真实XNYS收盘边界前核验完成时钟，要求有来源的强制/未作选择1:1股票。事件日不得计划或实际成交；收盘前保留原持仓且不创造现金，收盘核验子股票并确认权益。次日由既有原生逻辑仅卖出收到的股票，费用、滑点、结算保持原值。缺行情、分数股或重复权益均失败。默认open及旧行为保留。','',
        '只新增PSKY.US在2025-08-07/08的两根观察行情：它是执行代码，所有alpha未知、决策标志0，不新增合格选股对象。首次PSKY请求无该日期数据，之后依据[同一发行人SEC更名说明](https://www.sec.gov/Archives/edgar/data/2041610/000110465926113913/tm2626659d7_8k.htm)进行一次单独规划的SKYD历史查询。2026-10-06别名事件晚于研究截止，只用于当前查询身份核实，不进入2025决策或权益。被拒绝的发行人/SEC下载未重试，记录均保留。','',
        '报价为当前供应商provider_quote，不认证历史首次可得或独立供应商单位校验。权益到账与次日可卖出为明示研究模型，未经券商交收认证；跨代码交易归因仍不完整，不能据此采用胜率或profit factor。','',
        '## 账户与验证','',
        '同口径2023-04-03–2026-09-30、USD10000、固定2022美国495股；旧8个执行继承代码保留，新增1个执行代码不参与选股。无杠杆整数股、42月Top10/drop1、原0.5–1预算、全部现金分红排除。标准佣金为成交额0.3%且最低USD1、滑点0.1%；压力均翻倍。表用365.25日历年化，bench的252bar年化分别保留。','',
        '原生hypothesis→配置→Scaffold→SignalEngine→backtest→Link→SQLite实际bench完整执行。原503输入基准7份财务文件逐字节一致；504输入对照的账户NAV/ret/drawdown逐值精确一致，成交、交易、现金和行动流水字节一致，持仓/目标额外PSKY零列之外也精确一致。新增代码会改变自动等权参考指数及active_ret，最大参考指数NAV差28.55USD；这些参考及其相对指标不作跨接口对比。两条排序策略SignalEngine字节与各自旧失败路径一致，模型、42月分数与503源CSV未修改。','',
        f"95项相关检查通过。独立复核实际成交、权益、费用、结算、现金、NAV和42月选择：{audit['NAV_rows_checked']}行NAV、{audit['fills_checked']}笔成交、{audit['target_cells_checked']}个目标单元；最大NAV误差{max(a['max_nav_error']for a in audit['accounts']):.3g}USD，最大现金误差{max(a['max_cash_error']for a in audit['accounts']):.3g}USD。6个研究记录均disabled，保存逻辑SQLite快照；原基准14财务哈希仍精确一致。",'',
        '0次新FA/0次新模型拟合/0个新Registry定义；原6次FA和模型审核仅复用，不重复计数。保留预检测试路径缺失、首次测试fixture导入错误及其修正日志，均在协议冻结/账户前完成。首个辅助审计把equity.csv连同自动参考指数要求字节一致，保留该失败；新辅助版本只明确区分账户字段和参考字段，未改账户或重跑。没有新增分红资料、订单、部署、服务变更、提交或推送。重复观察的研究窗口不构成独立样本外，50%/25%目标仍未完成。','',
        '证据：[冻结协议](protocol.json)、[实现和输入冻结](implementation_freeze.json)、[来源判定](source_adjudication.json)、[新原生结果](native_results.json)、[独立账户核对](independent_account_verification.json)、[换股执行读回](successor_execution_readback.json)、[SQLite读回](actual_store_readback.json)、[最终状态](final_status.json)。']
    (HERE/'README.md').write_text('\n'.join(lines)+'\n')
    dest=HERE/'owner_sources'; dest.mkdir()
    archived=[]
    for name,digest in f['owner_hashes'].items():
        target=dest/(digest+'_'+Path(name).name);shutil.copyfile(name,target)
        assert sha(target)==digest;archived.append(dict(original=name,path=str(target),sha256=digest))
    save(HERE/'owner_source_archive.json',archived)
    import numpy,pandas
    save(HERE/'runtime_environment.json',dict(python=platform.python_version(),platform=platform.platform(),numpy=numpy.__version__,pandas=pandas.__version__))
    print('PARA_COMPLETION_READY_TO_SEAL',status['NAV_rows_checked'],flush=True)

if __name__=='__main__': main()
