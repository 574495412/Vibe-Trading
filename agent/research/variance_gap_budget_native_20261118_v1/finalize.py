"""Seal positive incremental performance without promoting the unmet 50/25 goal."""
from datetime import datetime,timezone
from pathlib import Path
import shutil
from common import HERE,read,save,sha


def main():
    assert not (HERE/'evidence_manifest.json').exists()
    p=read(HERE/'protocol.json');r=read(HERE/'native_results.json');v=read(HERE/'native_verification.json')
    s=read(HERE/'independent_state_audit.json');c=read(HERE/'independent_cash_audit.json')
    prep=read(HERE/'prepared.json');t=read(HERE/'test_receipt.json');source=read(HERE/'source_metadata.json')
    assert r['completed_accounts']==r['actual_initial_benches']==6
    assert not any(row['meets_50_25'] for row in r['accounts'])
    assert v['status']=='verified_six_actual_native_accounts_and_benches'
    assert s['status']=='passed' and s['checks_failed']==0 and s['actual_subprocess']['exit_code']==0
    assert s['actual_selector_call_counts']=={'full':84,'variance_gap':84}
    assert s['actual_fills_count']==1076 and sha(HERE/'independent_state_audit.py')==s['audit_script_sha256']
    assert c['status']=='passed' and c['actual_cases_audited']==c['complete_accounts']==c['actual_initial_benches']==6
    assert c['total_native_NAV_rows_checked']==5262 and c['total_actual_fills_checked']==1701
    assert sha(HERE/'independent_cash_audit.py')==c['attempts'][-1]['script_sha256']
    assert t['counts']['tests']==38 and t['actual_exit_code']==t['counts']['failures']==t['counts']['errors']==t['counts']['skipped']==0
    assert source['native_DocReader_actual_calls']==len(read(HERE/'native_document_readback.json'))==45
    assert source['current_HTTP_requests']==0 and source['source_GET_calls_in_prior_discovery']==2
    assert prep['known_decisions']==42 and prep['positive_months']==38 and prep['nonpositive_months']==4
    for path,digest in read(HERE/'execution_freeze.json')['owners'].items():assert sha(path)==digest,path
    for path,digest in read(HERE/'execution_freeze.json')['stock_inputs'].items():assert sha(path)==digest,path
    for spec in p['inputs'].values():assert sha(spec['path'])==spec['sha256']
    for path,digest in p['original14financial_files_exact'].items():assert sha(path)==digest
    for path,digest in s['source_evidence_hashes'].items():assert sha(path)==digest,path
    for row in c['audits']:
        for name,digest in row['actual_artifact_sha256'].items():assert sha(Path(row['run_dir'])/'artifacts'/name)==digest
    assert sha(HERE/'strategy_store_closed.sqlite')==v['snapshot_sha256']
    by_key={row['key']:row for row in r['accounts']}
    lines=['# 日线方差差宏观预算：六个原生账户完成，50%目标未达到','',
        '**标准扣费年化39.53%、最大回撤23.08%；同日历100%目标仓位对照为38.68%／22.81%。增量约0.85个百分点，双倍成本仅约0.08个百分点。保留正向历史差异，不认定独立alpha或达到50%／25%目标。**','',
        '统一USD10,000、2023-04-03至2026-09-30、877个NAV日、固定2022美国495股及原8个执行继承代码、整数股现金结算、无杠杆、全部现金分红排除。'
        '标准每边佣金0.3%／最低USD1、滑点0.1%；压力全部双倍。表中日历年化仅由实际原生NAV与日历跨度计算，SQLite原生252-bar年化另存。','',
        '| 规则 | 标准扣费年化 | 最大回撤 | 双倍成本年化 | 最大回撤 |',
        '|---|---:|---:|---:|---:|']
    for policy,label in [('baseline','原自适应组合'),('full','固定100%目标仓位／匹配对照'),('variance_gap','方差差1／0.5预算')]:
        a,b=[by_key[policy+'_'+cost] for cost in ['standard','stress']]
        lines.append(f"| {label} | {a['calendar_cagr']:.2%} | {-a['max_drawdown']:.2%} | {b['calendar_cagr']:.2%} | {-b['max_drawdown']:.2%} |")
    lines+=['',
        f"方差差减匹配对照的日历年化差分别为{v['comparisons']['standard']['gap_minus_full_cagr']*100:.6f}／{v['comparisons']['stress']['gap_minus_full_cagr']*100:.6f}个百分点。"
        '相对原组合的较大收益差同时包含预算合同变化，不能全部归功于宏观指标。新规则回撤略高于匹配对照，成本敏感性和成交路径差异都应保留。'
        '这是同一已观察窗口的历史差异，不是独立统计验证。','',
        '六次实际hypothesis/config/scaffold/SignalEngine/backtest/link链均完成，各有一条真实SQLite初始bench；六个SDM记录disabled，hypothesis按当前50/25目标关闭为rejected。'
        '该标签不表示原论文无效或已观察正差异消失。原基准两档各7份财务文件与旧封存SHA逐字节相同。','',
        '本地假设为：每个已完成自然月，以(VIX点数/100)^2/12作固定近似月度隐含方差，减去该月全部实际XNYS日ln(SPY原始收盘/前一实际收盘)^2之和。'
        '差值严格大于0时目标预算1，否则对已知有限差值取0.5；未知保持UNKNOWN并阻止派发。没有用未来RV、去均值样本方差、252/n或波动率标准差差。'
        'SPY只读取date与quote close，忽略同CSV的dividend、total_return及其他派生字段；它仅是信号资产，没有执行SPY或改变股票账户收益口径。','',
        '42个决策全部已知，38个正值、4个非正值；非正值对应执行2023-04-03、2024-09-03、2025-05-01、2026-07-01。'
        '仅4个减仓月，不是充分独立状态样本。数据准入预先要求全42已知及每状态至少1次，没有事后放宽门槛。'
        '保持原42月度换股、股票排名、Top10/drop1和每账户实际已资助持仓；源规则与full控制仅预算不同，未变月内日历或做额外日内交易。','',
        '所有月内session及前一月末实际收盘必须齐全、有限且为正，缺一天不跳过、不补值。VIX先经原生cboe_vix和vix_inputs_at_open，'
        '完整877日执行网格再挑42月度点，强制立即前一XNYS来源。联合可用时点=max(实际股市收盘+1h,VIX当日17:15纽约)且早于真实下一开盘；'
        '不声称16:00已知该联合状态。DST、节假日及提前收盘按实际日历核对；17:15和处理缓冲是建模约定，不是历史first-seen认证。','',
        '来源固定Bollerslev／Tauchen／Zhou三作者July2008 CREATES48稿，43页PDF SHA73c6ea564ed199557902d93a9cfed03fabeec567e7aa4796f5986093836d3651。'
        '早期FEDS2007-11文件实际是两作者December2006版本，只用于版本区别。此前直接发现2次GET200、共660983字节；本批精确复制原件和方法页图片，0重下载／0重绘。'
        '原生DocReader45次：主稿43页逐页完整读取，早稿仅另读2页，全部成功且非截断。此前浏览发现不计入这2次脚本GET。','',
        '原论文RV使用SPX五分钟收益及隔夜收益，本文日线SPY价格RV会遗漏日内波动；原文也报告低频替代效果较弱。'
        '论文的IV−过去RV不同于IV−预期未来RV，本文不称EVRP。1/12是预冻近似月单位约定，零阈值及1／0.5股票预算均为本地新假设，'
        '不是论文给出的交易规则、完整2009期刊字节或原论文收益复现，也不产生期权／方差互换／卖波动收益。'
        '未调整SPY价格中的ETF除息变动；这一代理差异保留，没有新增分红采集。','',
        '原生归属为新loader monthly_variance_gap及受支持的SignalEngine资金状态选择接口，属于本地扩展；真实会计、结算、成本和成交仍归原引擎。'
        '没有新Registry定义或FA：共同宏观状态不复制成495个独立股票alpha，沿用已有Registry股票排名。原核心121及全部旧失败不变。','',
        '38项最终实现／选择器检查在真实状态及账户前通过。独立预账户审计294项、42状态与84安排准确，原报告精确保留。'
        '三固定截点实际未来价格／VIX扰动及截断一致，7次原生输入调用。全账户后独立源／目标审计986项通过，168次full与gap资金状态选择、成员、预算和target CSV误差0；'
        '879个月内日收益及全源SPY／VIX价格和时钟重读一致。4个新账户1076笔成交的开盘／期末收盘价格、滑点、费用、整股及名义金额误差0。','',
        '资金审计复用固定SHA的既有通用审计器，只从原生成交、行动、应收、现金和标记价格对账，不构建替代收益引擎。'
        '核对6账户5262行NAV／现金、1701笔成交、833笔应收及3018份报价SHA；费用和成交价误差0，NAV最大误差约USD7.28e-12、已结算现金约USD6.37e-12，'
        'T+2／T+1现金锁与整数股无杠杆约束全部一致。实际只触发各账户一次已知拆股，未触发的行动分支不冒充本批验证。','',
        '| 实际账户 | 平均多头仓位 | 显式佣金USD | 成交笔数 |','|---|---:|---:|---:|']
    for row in c['audits']:
        lines.append(f"| {row['case']} | {row['average_native_gross_exposure']:.2%} | {row['actual_fees']:.2f} | {row['actual_fill_count']} |")
    lines+=['',
        '100%为目标上限，实际持仓受整数股、费用及结算限制。4个减仓月改变成员、现金和后续成交，不能仅用两账户费用差解释年化差。'
        '标准增量约0.85个百分点在压力成本缩至约0.08，且两档回撤略高，未作为稳健新alpha或生产资格。','',
        '保留审计范围修正：首轮仅为signal原因核价，遗漏target_rebalance和终止平仓的价格核对，虽然数量／费用／名义金额已检查。'
        '已在最终封存前扩大到全部三类原因，保留首轮完整actualexit0报告与预账户报告；只修审计，未重跑或修改账户。'
        '现金审计初稿在执行前修正冻结文件路径，原未执行草稿和修正记录保留，正式一次执行通过。'
        '这些记录不计作新增经济实验或重复独立测试。','',
        '同轮协整方向只做只读合同核查：旧5固定关系探针均未准入，原现金引擎拒绝空头且缺借券和双腿成交生命周期，未伪造配对收益。'
        '该缺口没有通过本宏观实验解决。当前固定股票池、公开历史价格版本、已知事件边界及重复研究窗口均保留，不认证幸存偏差消除、历史首次可得、独立样本外或实盘获利。'
        '没有新增市场／分红／公司行动请求、订单、部署或运行服务变更；50%／25%总目标继续。','',
        '[原生结果](native_results.json) · [全部工件／SQLite核验](native_verification.json) · '
        '[独立状态与目标](independent_state_audit.json) · [独立现金](independent_cash_audit.json) · '
        '[预账户审计](independent_state_audit_preaccount.json) · [冻结协议](protocol.json) · [证据清单](evidence_manifest.json)','',
        f"来源：[主工作论文]({p['source_paper']['url']})、[Cboe官方历史说明](https://www.cboe.com/tradable-products/vix/vix-historical-data)。"]
    (HERE/'README.md').write_text('\n'.join(lines)+'\n')
    save(HERE/'results.json',dict(status='closed_goal_rejected_positive_increment_retained',account_results=r,
        comparisons=v['comparisons'],state_counts=s['state_counts'],distinct_tests_passed=38,
        preaccount_source_checks=294,final_source_target_checks=len(s['checks']),actual_selector_calls=168,
        actual_fills_checked=1701,actual_NAV_rows_checked=5262,source_DocReader_calls=45,
        current_market_requests=0,current_dividend_requests=0,current_action_requests=0,
        new_Registry=0,new_FA=0,actual_initial_benches=6,original_financial_files_exact=14,
        independent_OOS=False,goal_complete=False,orders=0,services_changed=False))
    paths=[q for q in HERE.rglob('*') if q.is_file() and '__pycache__' not in q.parts
           and q.name!='evidence_manifest.json' and not q.name.endswith(('-shm','-wal'))]
    old=set()
    for run in p['baseline_runs'].values():
        for q in (Path(run)/'artifacts').glob('ohlcv_*.csv'):
            stat=q.stat();old.add((stat.st_dev,stat.st_ino))
    inodes={(q.stat().st_dev,q.stat().st_ino):q.stat().st_blocks*512 for q in paths}
    resources=dict(logical_bytes=sum(q.stat().st_size for q in paths),unique_allocated_bytes=sum(inodes.values()),
        new_allocated_excluding_existing_quote_inodes=sum(n for i,n in inodes.items() if i not in old),free_bytes=shutil.disk_usage(HERE).free)
    assert resources['logical_bytes']<p['resources']['maximum_logical_study_bytes']
    assert resources['new_allocated_excluding_existing_quote_inodes']<p['resources']['maximum_new_allocated_bytes']
    assert resources['free_bytes']>p['resources']['minimum_free_bytes']
    save(HERE/'evidence_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),
        files={str(q.relative_to(HERE)):sha(q) for q in sorted(paths)},resources=resources,
        excludes=['__pycache__','SQLite transient -wal/-shm'],SQLite_authority='strategy_store_closed.sqlite',
        actual_accounts=6,actual_initial_benches=6,new_macro_budget_rules=1,goal_complete=False))
    print('SEALED_VARIANCE_GAP_TARGET_NOT_MET',len(paths),sha(HERE/'evidence_manifest.json'),flush=True)


if __name__=='__main__':main()
