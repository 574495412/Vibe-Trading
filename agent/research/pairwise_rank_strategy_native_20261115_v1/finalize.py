"""Seal grouped-model research, four controls and two UNKNOWN strategy paths."""
from datetime import datetime,timezone
from pathlib import Path
import hashlib,json,platform,shutil,sqlite3,subprocess
from common import HERE,ROOT,read,save,sha
def main():
    assert not(HERE/'evidence_manifest.json').exists()
    p=read(HERE/'protocol.json');f=read(HERE/'implementation_freeze.json');models=read(HERE/'independent_model_verification.json');accounts=read(HERE/'independent_account_verification.json');search=read(HERE/'runtime/search_record.json');screen=read(HERE/'screen_results.json')
    for group in ['owner_hashes','input_hashes']:
        for name,h in f[group].items():assert sha(name)==h,name
    for name,h in read(HERE/'audit_owner_freeze.json').items():assert sha(name)==h,name
    for name,h in read(HERE/'audit_import_correction.json')['new_audit_hashes'].items():assert sha(name)==h,name
    assert accounts['complete_accounts']==4 and accounts['actual_initial_benches']==4 and len(accounts['accounts'])==6
    failed=[r for r in accounts['accounts']if not r['complete']];assert len(failed)==2
    assert all('PARA.US:2025-08-07:CLASS_B_ELECTION_MERGER'in r['failure_reason']for r in failed)
    assert models['maximum_tree_prediction_error']==0 and models['native_group_NAV_points']==840
    assert models['primary_search_models']==50 and search['distinct_parameter_sets']==35
    assert '28 passed'in(HERE/'tests.log').read_text()
    dbpath=HERE/'runtime/accounts/strategy_store.db'
    backup=HERE/'runtime/strategy_store_snapshot.db'
    with sqlite3.connect(dbpath.as_uri()+'?mode=ro',uri=True)as db,sqlite3.connect(backup)as snap:
        assert db.execute('select count(*)from bench_history').fetchone()[0]==4
        assert db.execute("select count(*)from artifacts where status='disabled'").fetchone()[0]==6
        db.backup(snap)
        rows=[dict(id=r[0],status=r[1])for r in db.execute('select id,status from artifacts')]
    save(HERE/'actual_store_readback.json',dict(snapshot_path=str(backup),snapshot_sha256=sha(backup),actual_initial_benches=4,disabled_artifacts=rows,logical_snapshot_after_terminal_runs=True))
    original=read(HERE.parent/'vix_term_structure_native_20261115_v1/original_baseline_readback.json')
    for name,h in original['original14financial_files_exact'].items():assert sha(name)==h,name
    save(HERE/'original_baseline_readback.json',original)
    status=dict(status='statistical_fit_and_controls_complete_new_strategy_full_window_UNKNOWN',actual_primary_search_fits=50,distinct_parameter_sets=35,additional_selected_model_refits=1,additional_trial0_metric_config_replay=1,actual_factor_analysis_calls=6,new_Registry_definitions=0,new_accepted_stock_alphas=0,native_account_attempts=6,complete_control_accounts=4,complete_new_strategy_accounts=0,full_window_UNKNOWN_strategy_accounts=2,actual_initial_benches=4,disabled_artifacts=6,new_strategy_net_calendar_CAGR=None,new_strategy_max_drawdown=None,original14financial_files_exact=True,goal_complete=False,independent_OOS=False,production_eligible=False,orders=0,services_changed=False)
    save(HERE/'final_status.json',status)
    import numpy,pandas,xgboost,hyperopt
    save(HERE/'runtime_environment.json',dict(python=platform.python_version(),platform=platform.platform(),numpy=numpy.__version__,pandas=pandas.__version__,xgboost=xgboost.__version__,hyperopt=hyperopt.__version__,isolated_hyperopt_target=str(HERE/'runtime_deps'),shared_project_venv_modified=False))
    maximum_nav=max(r.get('max_nav_error',0)for r in accounts['accounts']);maximum_cash=max(r.get('max_cash_error',0)for r in accounts['accounts'])
    lines=['# 宏观上下文与成对排序：原生全窗口策略结果UNKNOWN','',
        '本批完成50次起点前统计搜索、6次真实factor_analysis、6次实际原生账户尝试。4个基准/可用性对照完成并记录4条实际SQLite初始bench；2个新策略路径均因PARA.US在2025-08-07的类别B选择性合并未获原生支持而中止。新策略完整窗口年化/最大回撤为UNKNOWN，不是零收益、经济拒绝或达标。未补公司行动资料、删股、缩窗或更改执行合同；没有收益改善可报告。','',
        '| 账户规则 | 标准成本年化 | 最大回撤 | 双倍成本年化 | 最大回撤 |','|---|---:|---:|---:|---:|']
    bykey={r['key']:r for r in accounts['accounts']}
    for policy,label in [('control','原股票组合'),('masked','完全同模型可用性对照')]:
        a,b=bykey[policy+'_standard'],bykey[policy+'_stress'];lines.append(f"| {label} | {a['calendar_cagr']:.2%} | {-a['max_drawdown']:.2%} | {b['calendar_cagr']:.2%} | {-b['max_drawdown']:.2%} |")
    lines+=['| 冻结成对排序策略 | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN |','',
        '## 来源、原生所有者与冻结合同','',
        '来源为[Poh/Lim/Zohren/Roberts2020v1](https://arxiv.org/abs/2012.07149v1)。12页由项目DocReader逐页非截断读取；方法、训练细节和附录已核对，渲染人工检查PDF第11页。未找到可核实的作者发布代码，不称原代码复现。成熟后端固定[dmlc/xgboost2.1.4源commit](https://github.com/dmlc/xgboost/tree/62e7923619352c4079b24303b367134486b1c84f)，原始目标/指标/排序/缓存源及Apache2许可保留供阅读；不导入网络源码。','',
        '保留原文实际rank:pairwise目标和ndcg选择字符串，以及eta七档/轮数七档/深度五档、50次Hyperopt搜索。CPUhist/XGBoost2.1.4/Hyperopt0.2.7/seed0和平均排名同值等级是明确本地适配。原文称该方法LambdaMART，不能据名称偷换rank:ndcg。固定版本的默认topk为32，所以实际选择指标是NDCG@32；首轮辅助全列表NDCG审计发现差异后，核对固定源和真实save_config，只修正辅助计算，未重搜或换模型。','',
        '选中trial2：eta0.001、depth4、80轮；50次实际拟合仅35组不同参数，不称50个独立策略。按2023-03-31前成熟标签，训练2021Mar–2022Aug共18个月，验证2022Sep–2023Feb共6个月；11826条联合训练/验证样本保持月度query连续并清理边界。以同月未来名义价格回报等级1–10训练，每月原始股票截面不跨训练/验证。之后42个决策模型权重完全冻结，没有月月重训或验证集重拟合。短历史/固定股票池并非作者1980–2019CRSP、5年校准或源100多100空/15%波动目标账户复现。','',
        '161个声明输入：既有Alpha158缓存（154Registry视图+4原始价格参考）、前一会话Cboe VIX水平与VIX3M/VIX比值、Registry报告股本净发行特征。160个字段有真实观察，VWAP0全部UNKNOWN；2个原合格股票月没有价量字段，不能靠公共宏观列救回。股本输入原单因子失败保持冻结，新联合策略不把它重命名为通过alpha。连续回测前新闻训练集不足，未将缺失新闻当0，本模型不声称新增新闻模型或新闻贡献。已有宏观/新闻结果另见[最新汇总](../macro_news_participation_native_20261115_v4/README.md)。','',
        '宏观调用先通过原生完整XNYS日历，再采样68个月末；立即前一会话观测的17:15纽约建模可用时钟早于决策日开盘，不用尚未可得的当日收盘指数。当前抓取/哈希及处理假设仍不认证历史首次可得/原始修订版本。已选模型确实出现69个VIX水平、155个期限结构和12个股本字段分裂；使用字段不证明增量盈利。','',
        '新增本地统计模块src/quantlib/pairwise_rank_learning.py负责完整月分组、成熟时钟和冻结推断，不含资金模拟。因子诊断用实际factor_analysis；本轮在拟合前明确作为完整排序策略按原生账户验收，IC只是诊断，不能将低IC分数提升为通过单因子。组合经原支持SignalEngine输入字段和持仓选择器进入hypothesis→配置→Scaffold→backtest→Link/实际bench；失败运行无Link成功或bench。注册、统计模型和分组NAV不冒充账户。','',
        '完整财务合同：2023-04-03–2026-09-30、USD10000、固定2022美国495股/8执行继承代码、无杠杆整数股、全部现金分红排除、原生结算；标准单边佣金0.3%/最低USD1/滑点0.1%，压力全部翻倍。原42月Top10/drop1和0.5–1自适应预算保持原值，仅换股票分数字段。表中365.25日历年化与bench252bar指标分别保留。','',
        '## 原生预测诊断与独立核对','',
        '| 分段 | IC | IR | 正IC比例 |','|---|---:|---:|---:|']
    for key,label in [('all','完整42月'),('first_half','前21月'),('second_half','后21月')]:
        s=screen['summaries']['ranker'][key];lines.append(f"| {label} | {s['ic_mean']:.6f} | {s['ir']:.4f} | {s['ic_positive_ratio']:.2%} |")
    lines+=['',
        '预测效力很弱，不是新的有效alpha。与原基准平均绝对Pearson未超过0.99，只完成该范围的重复检查，不称全Registry独立性认证。无事后符号、特征、网格、权重、训练/持有期或费用救回。','',
        '28项相关原生学习时钟/分组/同值等级/未知/未来前缀检查通过。真实未来特征和未成熟标签扰动、历史截断重建初始训练数组一致；冻结推断在首/中/末锚点做6次未来扰动/截断，未重拟合。逐树独立遍历50个模型的148150条验证预测、选定模型42期20379条实际预测，误差0；50个NDCG@32与真实后端误差至1.11e-16。另真实重训1次选中模型精确复核预测，以及1次trial0保存真实指标配置，不计新候选。6次FA的168行IC（重叠分段，非168独立月份）和840个诊断组NAV点独立核对。','',
        f"准备503个源CSV，既有字段在round_trip及实际默认CSV解析下均精确相等；4个对照的财务文件分别匹配原账户。独立从实际成交/原行动流水还原持仓、42月目标、费用、结算和NAV：3508行NAV、1250笔成交、1764524个目标单元，最大NAV误差{maximum_nav:.3g}USD、现金误差{maximum_cash:.3g}USD。两个中止路径各确认真实failed状态、同一原生错误、0bench。6个隔离研究记录均disabled，保存逻辑SQLite快照。原基准14个主要财务文件当前哈希精确一致，不认证其原始可变SQLite历史字节保管。",'',
        '保留预检错误：准备器字段名缺失（冻结前）、月末抽样误传要求完整日历的Cboe接口（0拟合前版本归档后纠正）；辅助审计NDCG全列表假设、复制的旧target_audit_v2导入名均保留旧文件/失败日志，只修正辅助版本，不重跑账户。两次实际策略中止不是上述辅助错误。','',
        '现有股票池/窗口已观察多次，起点前训练不把本研究变成独立样本外。没有新行情/SEC/分红/公司行动请求、交易订单、部署、运行服务变更、提交或推送。50%年化/25%回撤目标未完成；保留原34.40%/19.98%组合和全部失败/UNKNOWN。','',
        '证据：[冻结协议](protocol.json)、[实现/输入冻结](implementation_freeze.json)、[搜索记录](runtime/search_record.json)、[原生FA](screen_results.json)、[模型独立核对](independent_model_verification.json)、[实际原生尝试](native_results.json)、[实际账户独立核对](independent_account_verification.json)、[SQLite快照读回](actual_store_readback.json)、[最终状态](final_status.json)。']
    (HERE/'README.md').write_text('\n'.join(lines)+'\n')
    archived=[];dest=HERE/'owner_sources';dest.mkdir()
    for name,h in f['owner_hashes'].items():
        source=Path(name);target=dest/(h+'_'+source.name);shutil.copyfile(source,target);assert sha(target)==h;archived.append(dict(original=name,archived=str(target),sha256=h))
    save(HERE/'owner_source_archive.json',archived)
    excluded={'strategy_store.db','strategy_store.db-wal','strategy_store.db-shm','evidence_manifest.json'}
    files={str(x.relative_to(HERE)):sha(x)for x in HERE.rglob('*')if x.is_file()and '__pycache__'not in x.parts and x.name not in excluded}
    save(HERE/'evidence_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,dependencies={**f['owner_hashes'],**f['input_hashes']},primary_search_fits=50,actual_native_attempts=6,complete_accounts=4,actual_initial_benches=4,UNKNOWN_new_strategy_paths=2,goal_complete=False))
    for name,h in files.items():assert sha(HERE/name)==h,name
    print('SEALED_PAIRWISE_4CONTROLS_2UNKNOWN',len(files),sha(HERE/'evidence_manifest.json'),flush=True)
if __name__=='__main__':main()
