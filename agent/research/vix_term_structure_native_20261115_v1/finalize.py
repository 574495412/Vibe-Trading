"""Seal actual native eight-account term-filter rejection and source limits."""
from datetime import datetime,timezone
from pathlib import Path
import json,hashlib,sqlite3,shutil
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def main():
    assert not(HERE/'evidence_manifest.json').exists()
    r=read(HERE/'native_results.json');v=read(HERE/'independent_verification.json');s=read(HERE/'signal_prefix_verification.json');prep=read(HERE/'prepared.json');p=read(HERE/'protocol.json')
    assert r['attempts']==r['actual_completed_accounts']==r['actual_initial_benches']==8
    assert v['actual_completed_accounts']==v['actual_initial_benches']==v['disabled_research_artifacts']==8
    assert v['NAV_rows_checked']==7016 and v['fills_checked']==3732 and v['target_cells_checked']==3529048
    assert all(not a['meets_50_25']for a in r['accounts'])and '53 passed'in(HERE/'tests.log').read_text()
    for group in ['owner_hashes','input_hashes']:
        for name,h in read(HERE/'implementation_freeze.json')[group].items():assert sha(name)==h,name
    for link in read(HERE/'storage_links.json'):assert sha(link['path'])==sha(link['source'])==link['sha256']
    source_manifest=HERE.parent/'us_momrev_bridge_native_20261113_v2/evidence_manifest.json';original=read(source_manifest)['files'];baseline={}
    names=['equity.csv','positions.csv','target_positions.csv','fills.jsonl','trades.csv','cash_account_journal.json','corporate_action_journal.json']
    for cost,run in p['baseline_runs'].items():
        for name in names:
            path=Path(run)/'artifacts'/name;assert sha(path)==original[str(path)],str(path);baseline[str(path)]=sha(path)
    save(HERE/'original_baseline_readback.json',dict(parent_sealed_manifest=str(source_manifest),parent_manifest_sha256=sha(source_manifest),original14financial_files_exact=baseline,scope='Only the2originalfinancial accounts;do not certify originalmutableSQLitebytecustody'))
    dbpath=HERE/'runtime/strategy_store.db'
    with sqlite3.connect(dbpath.as_uri()+'?mode=ro',uri=True)as source:
        assert source.execute('SELECT count(*)FROM bench_history').fetchone()[0]==8
        assert source.execute("SELECT count(*)FROM artifacts WHERE status='disabled'").fetchone()[0]==8
        with sqlite3.connect(HERE/'runtime/strategy_store_snapshot.db')as target:source.backup(target)
    save(HERE/'process_receipts.json',dict(initial_capture=dict(session_id=96935,actual_exit_code=1,denied_API_status=403,retried_API=False),public_git_pin=dict(session_id=34155,actual_exit_code=0),capture_recovery=dict(session_id=70125,actual_exit_code=0,successful_native_HTTP_captures=4),test_and_freeze=dict(session_id=17426,actual_exit_code=0,passed=53),native_prepare=dict(session_id=62315,actual_exit_code=0),native8accounts=dict(session_id=22817,actual_exit_code=0),independent_cash_target_NAV_audit=dict(session_id=58938,actual_exit_code=0),actual_signal_prefix_audit=dict(session_id=75363,actual_exit_code=0),new_dividend_or_action_requests=0,orders=0,services_changed=False))
    owner=HERE/'owner_sources';owner.mkdir()
    for name in ['agent/backtest/loaders/cboe_term_structure.py','agent/backtest/loaders/cboe_term_structure.md','agent/backtest/loaders/cboe_vix.py','agent/src/quantlib/fomc_cycle.py','agent/tests/test_cboe_term_structure.py','agent/src/skills/strategy-dev-manager/SKILL.md','agent/src/skills/event-driven/SKILL.md']:
        dst=owner/name;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/name,dst)
    rows={a['key']:a for a in v['accounts']};max_nav=max(a['max_nav_error']for a in v['accounts']);max_cash=max(a['max_cash_error']for a in v['accounts'])
    lines=['# VIX／三个月隐含波动率期限结构：原生账户拒绝','',
        '完成8个完整原生资金账户及8条实际SQLite初始bench，逐一完成hypothesis→GenerateConfig→Scaffold/SignalEngine→backtest→Link和SQLite读回，8个隔离研究策略记录均disabled。没有新增Registry因子或factor_analysis：共同宏观状态用于目标仓位，不复制成503份独立横截面因子。全部未达50%年化／25%回撤，保留失败，不改阈值、方向、预算、日历、成本或权重挽救。','',
        '| 固定规则 | 标准成本日历年化 | 最大回撤 | 双倍成本日历年化 | 最大回撤 |','|---|---:|---:|---:|---:|']
    for policy,label in [('calendar_adaptive','原自适应预算／同日历对照'),('gate_adaptive','原预算×期限结构过滤'),('calendar_full','100%目标预算／同日历对照'),('gate_full','100%目标预算×期限结构过滤')]:
        a=rows[policy+'_standard'];b=rows[policy+'_stress'];lines.append(f"| {label} | {a['calendar_cagr']:.2%} | {-a['max_drawdown']:.2%} | {b['calendar_cagr']:.2%} | {-b['max_drawdown']:.2%} |")
    lines += ['',
        '原月度基准34.40%／19.98%（压力32.88%／20.33%）仅作参考；原两份账户14个主要财务文件与旧封存SHA逐字节一致。本表均为同73个执行日的配对；100%目标预算与原自适应预算分别比较，不把提高预算的对照收益归功于新信号。实际持仓受整股／资金约束，100%目标不等于实际100%持仓。',
        '',
        '## 冻结规则与来源质量','',
        '归档完整阅读Filip303/Simple-Strategy@72c0344217109e67aff442803d9df65a9e1b01ae的README和strategy.py，只提取VIX3M／VIX>1.0过滤数学规则。该仓库是小型透明示例，没有充分独立验证，许可未核实；源码仅本地阅读归档，没有复制、执行或导入其账户算法，未称成熟盈利策略。原例SPY调整后收盘、10%波动率目标、2倍杠杆、1bp简化成本及合成close-to-close收益不用于本地结果。','',
        '初始GitHub API因rate-limit403拒绝，没有重试API。通过公开git ls-remote正常只读取得HEAD（实际exit0），再抓取固定commit的两份原始文本；不声称Git blob树核验。Cboe官方两份CSV均HTTP200，原始字节／哈希保留。4份成功原生HTTP捕获与1次API失败分别计数，公开Git操作不冒充一次HTTP捕获。','',
        '新本地原生cboe_term_structure加载模块复用cboe_vix的严格OHLC／哈希／日历及vix_inputs_at_open的立即前一XNYS会话输入。等于1为OFF；缺失保持UNKNOWN且任何缺失都在派发账户前拒绝。本轮877个开盘时点全部已知：829个ON、48个OFF、34次切换，结合原42个月度执行共73日。没有旧值回填、无新闻即零或缺失即空仓。原始源区间之外坏行／非XNYS行计数保留，不称完整历史每行都有效。','',
        '时钟沿用来源观测日17:15纽约的既有建模约定，并逐个对真实XNYS开盘校验（含DST）。参考源用前一观测配当日close-to-close收益；本地实际下一开盘执行。最初采集计划曾建议额外以先前16:00close截止，核对原生vix_inputs_at_open及开盘funded-state接口后，在任何新派生期限状态／账户之前明确为已在开盘前已知的前一观测；不是依据收益改时点。当前文件／17:15假设不认证历史首次可得、原始版本或真实数据馈送。','',
        '## 本地股票／预算合同','',
        '完整窗口2023Apr3–2026Sep30、USD10000、固定2022美国495股及8个执行继承代码、无杠杆、整数股、原生结算、全部现金分红排除。单边佣金0.3%／最低USD1、滑点0.1%；压力情景全部翻倍。表中按365.25／实际日历跨度年化，原生bench另保留252bar口径。未使用参考源的较低费用或调整后SPY收益替换。','',
        '只在原42个月度决策换股，沿用原排名及Top10/drop1。状态切换后的非月度执行按实际已资助持仓当日开盘市值比例调整；空仓重入采用当时最近已知月度排名。源阈值不重新估计。股票目标经既有cycle_stock_targets支持接口进入实际原生现金账户，会计／费用／结算／执行均由原引擎负责，没有独立模拟器替代。','',
        '原预算A及固定目标1分别设置同日历控制与gate控制，实际均为单个净额现金账户。过滤使账户路径、重入持仓、资金可用性和费用不同，不能仅把费用相减归因；目标四舍五入后未成交的股票保留为实际结果，没有强制补单或改资金以消除差异。','',
        '| 标准成本配对 | 实际平均多头仓位 | 总佣金USD | 实际成交数 |','|---|---:|---:|---:|']
    for policy,label in [('calendar_adaptive','原预算对照'),('gate_adaptive','原预算过滤'),('calendar_full','100%目标对照'),('gate_full','100%目标过滤')]:
        a=rows[policy+'_standard'];lines.append(f"| {label} | {a['average_gross_exposure']:.2%} | {a['fees']:.2f} | {a['fill_count']} |")
    lines += ['',
        '## 对账与证据','',
        f"53项相关检查通过，其中7个新期限结构／源身份／未知／时钟／未来案例，46个既有VIX与资助持仓检查。独立从源CSV核对877个比值与状态，真实未来VIX3M变动及历史截断前缀一致。三个实际原生SignalEngine首／中／末快照，在变更当日未完成及以后股票得分、限制已知月度上下文并截断历史后，目标不变，比较{s['past_signal_cells_compared']}个过去信号单元。该前缀验证不是所有状态或历史首次可得证明。",'',
        f"从实际成交／行动流水独立还原持仓、73次目标、费用、未结算现金及净值；共核对7016行NAV、3732笔成交、3529048个目标单元。最大净值误差{max_nav:.3g}USD、现金误差{max_cash:.3g}USD。核对八份实际成功状态、Link与初始bench，禁用8个研究记录并保存稳定SQLite备份。只对内容相同且逐字节一致的OHLC导出作硬链接，财务输出未替换。",'',
        '期限结构在本已观察窗口降低回撤，同时显著损失收益且增加换仓成本；这不是独立超额收益或50%目标方案。未做独立样本外、纸面执行或实盘认证。没有新分红／公司行动采集、下单、部署、提交推送或运行服务变更。','',
        '证据：protocol.json、implementation_freeze.json、input_admission.json、prepared.json、native_results.json、independent_verification.json、signal_prefix_verification.json、original_baseline_readback.json、process_receipts.json、tests.log及evidence_manifest.json。完成目录禁止覆盖重跑。','',
        '来源：[固定规则参考](https://github.com/Filip303/Simple-Strategy/tree/72c0344217109e67aff442803d9df65a9e1b01ae)、[Cboe官方历史数据](https://www.cboe.com/tradable-products/vix/vix-historical-data)。']
    (HERE/'README.md').write_text('\n'.join(lines)+'\n')
    files={str(x.relative_to(HERE)):sha(x)for x in HERE.rglob('*')if x.is_file()and '__pycache__'not in x.parts and x.name!='evidence_manifest.json'and x.name not in {'strategy_store.db','strategy_store.db-wal','strategy_store.db-shm'}}
    save(HERE/'evidence_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,actual_attempts=8,actual_complete_accounts=8,actual_initial_benches=8,new_factor_analysis_calls=0,goal_complete=False))
    print('SEALED_NATIVE_TERM_FILTER_REJECTION',len(files),sha(HERE/'evidence_manifest.json'),flush=True)
if __name__=='__main__':main()
