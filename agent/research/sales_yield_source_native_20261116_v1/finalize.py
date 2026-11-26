"""Read actual study state,correct descriptive metadata and report rejection."""
from dataclasses import asdict,replace
import json,os,sqlite3
from pathlib import Path
from common import HERE,ROOT,read,save,sha


def main():
    assert not(HERE/'results.json').exists()
    screen=read(HERE/'screen_results.json');audit=read(HERE/'independent_verification.json')
    assert not screen['conditional_account_admission']and not screen['predictive_gate']
    assert screen['actual_factor_analysis_calls']==3 and audit['actual_bench_rows']==0
    out=HERE/'runtime/analysis';home=out/'sdm'
    os.environ.update(VIBE_TRADING_HOME=str(home),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(home/'strategy_store.db'))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.strategy_store._shared import get_store
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.factors.registry import Registry
    store=get_store();assert store.db_path.resolve()==(home/'strategy_store.db').resolve()
    artifact_id=read(out/'sdm_registration.json')['artifact']['id'];artifact=store.get_artifact(artifact_id)
    assert artifact.status.value=='disabled'and artifact.decay_horizon==20
    before=asdict(artifact)
    # Primary frozen helper omitted this descriptive field and used tool default20.
    # Repair the isolated record through the owning store API;never rerun scores/FA.
    updated=store.update_artifact(replace(artifact,decay_horizon=21));after=asdict(updated)
    changes={key:[before[key],after[key]]for key in before if before[key]!=after[key]}
    assert set(changes)<={'decay_horizon','updated_at'}and updated.status.value=='disabled'
    save(HERE/'registration_metadata_correction.json',dict(before=before,after=after,changes=changes,
        native_api='SqliteStrategyStore.update_artifact',reason='Frozen registration helper omitted decay_horizon;actual default20 corrected to Registry21',
        Registry_definition_changed=False,scores_FA_labels_or_decision_rules_changed=False,primary_stage_rerun=False))
    detail=json.loads(SdmStatusTool().execute(action='detail',artifact_id=artifact_id));assert detail['status']=='ok'
    save(HERE/'actual_store_detail.json',detail)
    snapshot=home/'strategy_store.snapshot.sqlite';assert not snapshot.exists()
    with sqlite3.connect((home/'strategy_store.db').as_uri()+'?mode=ro',uri=True)as source:
        with sqlite3.connect(snapshot)as target:source.backup(target)
    with sqlite3.connect(snapshot.as_uri()+'?mode=ro',uri=True)as db:
        rows=db.execute('SELECT id,status,decay_horizon FROM artifacts').fetchall()
        assert rows==[(artifact_id,'disabled',21)]and db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==0
    original=read(HERE.parent/'vix_term_structure_native_20261115_v1/original_baseline_readback.json')
    for path,digest in original['original14financial_files_exact'].items():assert sha(path)==digest,path
    save(HERE/'original_baseline_readback.json',dict(original14financial_files_exact=original['original14financial_files_exact'],
        scope='Only financial files;not historic mutable SQLite custody'))
    registry=Registry();core=registry.list(zoo='core');stages={stage:sum(registry.get(n).meta['stage']==stage for n in core)for stage in ['upstream','research','validated']}
    assert len(core)==109 and stages==dict(upstream=3,research=100,validated=6)
    coverage=read(HERE/'input_verification.json');counts=list(coverage['known_by_decision'].values());peers=read(out/'deduplication.json')
    result=dict(status='rejected_predictive_gate',actual_Registry_primary_calls=1,actual_Registry_prefix_recomputations=6,
        actual_factor_analysis_calls=3,summaries=screen['summaries'],input_coverage_gate=True,
        eligible_stocks_min=min(counts),eligible_stocks_max=max(counts),finite_scores=coverage['raw_finite_cells'],
        dedup_compared=len(peers['compared']),dedup_skipped=len(peers['skipped']),dedup_max=peers['compared'][0],
        duplicate=peers['duplicate'],new_Registry_research_definitions=1,new_accepted_stock_alphas=0,
        core_inventory=stages,native_accounts=0,actual_initial_benches=0,calendar_cagr=None,max_drawdown=None,
        actual_SQLite_artifacts=rows,SQLite_snapshot_sha256=sha(snapshot),independent_verification=audit,
        original_financial_files_unchanged=14,source_and_input_limitations_retained=True,
        registration_metadata_only_correction=True,primary_rules_retuned=False,independent_oos=False,
        goal_complete=False,production_eligible=False,new_financial_market_dividend_action_requests=0,
        orders_submitted=0,services_changed=0)
    save(HERE/'results.json',result)
    lines=['# 年度销售估值：原生预测筛选未通过','',
        '固定原42个月末、2022年美国495股和原基准资格，新增本地销售估值适配：',
        '**当时已知年度销售额／已披露股数与当期名义价格构成的市值代理**。',
        f"每期{min(counts)}–{max(counts)}只股票、累计{coverage['raw_finite_cells']:,}个有限分数。",'',
        '| 原生预测区间 | IC均值 | IR | 正IC比例 | 结果 |','|---|---:|---:|---:|---|']
    labels={'all':'全42期','first_half':'前21期','second_half':'后21期'}
    for split,a in screen['summaries'].items():lines.append(f"| {labels[split]} | {a['ic_mean']:.6f} | {a['ir']:.4f} | {a['ic_positive_ratio']:.2%} | 未通过 |")
    lines+=['','三个区间均须满足事先冻结IC>0.03、IR>0.5、正IC比例>55%，且至少24/12/12期。',
        '覆盖与去重通过，预测门槛未通过；停止进入组合及资金账户，新增账户／bench均0，',
        'CAGR与最大回撤为null。保留失败，不改方向、分母、窗口、阈值或组合权重。','',
        '## 来源及本地差异','',
        '[OpenSourceAP SP源码](https://github.com/OpenSourceAP/CrossSection/blob/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/Predictors/SP.py)',
        '固定提交9f053398c4995651d822e90d81526d0644c6f3e5，GPL-2.0只读参考。',
        'Python公式为sale/mve_permco，旧Stata为sale/mve_c，SignalDoc正方向且为2_likely Predictor，',
        '依据是Barbee/Mukherji/Raines1996表2多变量回归。未读取原论文全文或复现其组合。',
        '两次HTTP200源码均与固定树Git blob SHA1吻合；SignalDoc、许可证和树从已固定来源复用。',
        '六份非截断DocReader收据覆盖两份源码、选定元数据和完整GPL三个文本段。下载代码未导入或执行。','',
        '项目已有CN fund_ps_ttm使用负zscore的P/S和中国数据。此处是相关估值机制的美股输入适配，',
        '不是独立新机制，更不是新增有效股票alpha。Registry新增research定义一项；',
        'core总109=3 upstream＋100 research＋6 validated crypto，不等于109个有效股票因子。','',
        '原生annual_operating_inputs选择最新已知财政年度／版本，严格同accession/form/filed、',
        '330–400天USD销售额、acceptance+1小时和550天年龄；三种收入标签须一致。',
        '不要求SG&A，不补零，不用季度TTM，不回退较旧报告；明确报告的零及负销售保留来源原义。',
        '原生industry_peer_inputs复用183天披露股数、单一股份类别、已知整数拆股和精确名义报价绑定。',
        '2217格原始报价绑定差异继续未知，没有为增加覆盖放宽容差。分母不是认证的当期真实公司市值。',
        '重建的销售额和市值代理面板与先前原生准入值逐格一致；CompanyFacts历史首次可见仍未认证。','',
        '预测标签为下一实际XNYS月末的价格收益，19–23交易日、排除全部现金分红；',
        '不是固定21交易日，也不等于持仓期限。源方法六月／12个月组合惯例未复制。',
        '只有全部门槛通过才会按冻结75/25混合和同掩码控制建立原Top10/drop1资金账户，本次没有运行这些账户。','',
        '## 核验与保留记录','',
        f"63项测试通过。独立重读{audit['stock_month_states_checked']:,}个股票月状态、",
        f"{audit['exact_original_sales_fact_rows']:,}个原始销售事实，核对{audit['independent_Decimal_ratios']:,}个Decimal比值；最大因子误差{audit['maximum_factor_error']:.3g}。",
        f"84行实际IC（含重叠半段）和420个原生五组净值点复核，误差上界分别{audit['maximum_IC_error']:.3g}、{audit['maximum_NAV_error']:.3g}。",
        f"459个发行人确有{audit['actual_future_rows']:,}条未来收入事实；原生未来截断／扰动与3个Registry前缀均通过。",
        f"缓存去重{len(peers['compared'])}个有支持的面板、{len(peers['skipped'])}个跳过；最大平均绝对Pearson{peers['compared'][0]['mean_abs_pearson']:.6f}。",
        '限定缓存未触发>0.99重复不等于整个Registry独立性认证。分组净值没有交易成本，不能当作资金账户收益。','',
        '首轮测试62通过1失败，仅修正缺字段实际应抛SkipAlpha的测试预期；',
        '保留许可证15000字符截断、文本段数量及空白匹配的预检失败。均发生在真实特征和FA前。',
        '原始SDM注册回执默认decay_horizon20，与Registry21不一致；已通过原生store API只修正隔离记录的描述元数据，',
        '保存前后记录及改动，disabled状态保持。没有重算分数、标签、FA或修改冻结主脚本。',
        '该描述字段也不定义本次实际月末标签或资金账户调仓周期。','',
        'SQLite实际一条因子记录disabled、bench_history0；稳定只读快照留存。',
        '原34.40%年化／19.98%回撤基准的14份资金文件SHA未变；50%年化／25%回撤总目标仍未完成。',
        '没有新增财务、行情、分红或公司行动采集，没有订单、部署或运行服务变更。','',
        '证据：[协议](research_protocol.json)、[实际FA](screen_results.json)、[结果](results.json)、',
        '[独立核验](independent_verification.json)、[输入](input_verification.json)、',
        '[注册描述修正](registration_metadata_correction.json)、[测试](test_receipt.json)。','']
    (HERE/'README.md').write_text('\n'.join(lines))
    for path,h in {**read(HERE/'implementation_freeze.json')['owner_hashes'],**read(HERE/'implementation_freeze.json')['input_hashes']}.items():assert sha(path)==h,path
    print('FINALIZED_SALES_REJECTION',result['finite_scores'],result['eligible_stocks_min'],result['eligible_stocks_max'],flush=True)


if __name__=='__main__':main()
