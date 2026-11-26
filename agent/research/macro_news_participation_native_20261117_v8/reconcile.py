"""Read actual native accounts/SQLite; update coverage without new backtests."""
from datetime import datetime,timezone
from pathlib import Path
import hashlib,json,sqlite3
import numpy as np
import pandas as pd
HERE=Path(__file__).resolve().parent
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
STUDIES=['macro_news_native_20261112_v1','bls_macro_state_repair_native_20261112_v1','macro_response_native_20261112_v1','company_news_daily_native_20261112_v1','fomc_text_response_native_20261112_v1','us_macro_forest_native_20261112_v1','us_epu_vintage_native_20261112_v1','us_nowcast_error_native_20261112_v1','us_gpr_vintage_native_20261113_v1','company_finbert_text_native_20261112_v1','earnings_tone_change_native_20261113_v1','fomc_cycle_source_native_20261114_v1','vix_term_structure_native_20261115_v1','pairwise_rank_strategy_native_20261115_v1','pairwise_para_completion_native_20261115_v2','markov_regime_source_native_20261116_v3','fomc_lexicon_source_native_20261116_v1','sahm_vintage_native_20261117_v1','cftc_positioning_native_20261117_v1']


def main():
    assert not(HERE/'evidence_manifest.json').exists()
    accounts=[];unknown=[];seen=set();sourcehashes={};counts=[]
    for study in STUDIES:
        folder=HERE.parent/study
        p=folder/('native_results.json'if(folder/'native_results.json').exists()else'results.json')
        result=read(p);sourcehashes[str(p)]=sha(p)
        rows=result['accounts']+result.get('failed_accounts',[]);complete=0
        for row in rows:
            run=Path(row['run_dir']);assert str(run)not in seen;seen.add(str(run))
            cfg=read(run/'config.json');state=read(run/'state.json');receipt=read(run/'backtest_tool_receipt.json')
            assert cfg['initial_cash']==10000 and cfg['evaluation_start_date']=='2023-04-03'and cfg['end_date']=='2026-09-30'
            assert cfg['leverage']==1 and cfg['us_cash_account']and cfg['us_whole_shares']
            assert cfg['research_account_return_basis']=='net_price_return_excluding_all_cash_dividends'
            assert not any(e['kind']in {'dividend','cash_dividend'}for e in cfg['us_corporate_actions'])
            path=run.parents[1]/'strategy_store.db'
            with sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)as db:
                db.row_factory=sqlite3.Row
                benches=[dict(r)for r in db.execute('SELECT *FROM bench_history WHERE artifact_id=?',(row['artifact_id'],))]
                assert db.execute('SELECT status FROM artifacts WHERE id=?',(row['artifact_id'],)).fetchone()[0]=='disabled'
            a=dict(study=study,policy=row['policy'],cost=row['cost'],run_dir=str(run),artifact_id=row['artifact_id'])
            for n in ['config.json','state.json','backtest_tool_receipt.json']:sourcehashes[str(run/n)]=sha(run/n)
            status=row.get('native_status',row.get('status'))
            if status!='ok':
                assert state['status']in ['failed','failure']and not benches
                a.update(calendar_cagr=None,max_drawdown=None,evidence='UNKNOWN_FULL_WINDOW');unknown.append(a);continue
            assert state['status']=='success'and len(benches)==1 and receipt['bench_record']['status']=='recorded'
            assert benches[0]['bench_type']=='initial'and benches[0]['run_dir']==str(run)
            eqpath=run/'artifacts/equity.csv'
            eq=pd.read_csv(eqpath,index_col=0,parse_dates=True,float_precision='round_trip')
            assert len(eq)==877 and str(eq.index[0].date())=='2023-04-03'and str(eq.index[-1].date())=='2026-09-30'
            nav=np.r_[10000.,eq.equity.to_numpy()]
            cagr=float((nav[-1]/10000.)**(365.25/(eq.index[-1]-eq.index[0]).days)-1)
            dd=float((nav/np.maximum.accumulate(nav)-1).min())
            annual=float((nav[-1]/10000.)**(252/len(eq))-1)
            assert abs(cagr-row['calendar_cagr'])<1e-12 and abs(dd-row['max_drawdown'])<1e-12
            assert abs(benches[0]['max_drawdown']-dd)<2e-6 and abs(benches[0]['annual_return']-annual)<2e-6
            assert abs(pd.read_csv(run/'artifacts/metrics.csv').iloc[0].annual_return-annual)<2e-6
            sourcehashes[str(eqpath)]=sha(eqpath)
            a.update(calendar_cagr=cagr,max_drawdown=dd,meets_50_25=bool(cagr>=.5 and dd>=-.25),actual_initial_bench=benches[0])
            accounts.append(a);complete+=1
        counts.append(dict(study=study,attempts=len(rows),complete=complete,unknown=len(rows)-complete))
    inputs={}
    for name,filename in [('factset_cpi_window_native_20261116_v2','results_v4.json'),('fomc_roberta_source_native_20261117_v1','results.json'),('fomc_nli_source_native_20261117_v1','results_final.json'),('mufg_calendar_consensus_native_20261117_v1','results.json')]:
        path=HERE.parent/name/filename;inputs[name]=read(path);sourcehashes[str(path)]=sha(path)
    cpi=inputs['factset_cpi_window_native_20261116_v2']
    nli=inputs['fomc_nli_source_native_20261117_v1']
    assert cpi['source_admitted_documents']==27 and cpi['admitted_surprise_rows']==54 and not cpi['account_admission']
    assert nli['started_native_accounts']==0 and not nli['input_verification']['support_gate_passed']
    nli_manifest=HERE.parent/'fomc_nli_source_native_20261117_v1/evidence_manifest_v2.json'
    # Prior semantic closure manifest is referenced, not recertified against later shared owner edits.
    sourcehashes[str(nli_manifest)]=sha(nli_manifest)
    baseline=read(HERE.parent/'vix_term_structure_native_20261115_v1/original_baseline_readback.json')['original14financial_files_exact']
    for path,digest in baseline.items():assert sha(path)==digest,path
    sourcehashes.update(baseline)
    assert len(STUDIES)==19 and len(seen)==128 and len(accounts)==122 and len(unknown)==6
    assert not any(a['meets_50_25']for a in accounts)
    save(HERE/'verification.json',dict(checked_at=datetime.now(timezone.utc).isoformat(),studies=counts,
        attempts=len(seen),completed_native_accounts=len(accounts),actual_initial_benches=len(accounts),
        unknown_accounts=unknown,accounts=accounts,source_file_hashes=sourcehashes,input_only_evidence=inputs,
        current_original_consensus_measurements=54,current_original_consensus_documents=27,
        current_CPI_known_decision_months=27,current_CPI_unknown_decision_months=15,
        new_accounts_created_by_this_reconciliation=0,new_benches_created_by_this_reconciliation=0,
        prior_unknowns_preserved=True,original14financial_files_exact=True,goal_complete=False,
        independent_OOS=False,orders=0,services_changed=False))
    chosen=[('原股票组合',0,'baseline'),('FOMC事件',0,'fomc'),('EPU新闻不确定性',6,'epu_switch'),
            ('GPR地缘新闻风险',8,'gpr_switch'),('公告FinBERT语调',9,'text_blend'),
            ('FOMC词典语调变化',16,'tone_shift'),('词典同掩码满仓对照',16,'full_control'),
            ('实时Sahm衰退预警',17,'sahm_switch'),('Sahm同掩码满仓对照',17,'full_control'),('CFTC非商业净持仓',18,'cot_switch'),('CFTC同掩码满仓对照',18,'full_control')]
    lines=['# 宏观事件与新闻：更新至CFTC持仓与公布前预期核验','',
        '宏观和新闻已实际加入原生研究；目前仍未达到扣费年化至少50%、最大回撤不超过25%。本次只重读已有账户与更新输入证据，没有新建资金账户。','',
        '当前读回19批、128次账户尝试：122个完整账户及122条实际SQLite初始bench，另6次完整窗口UNKNOWN保留。含基准、仓位/缺失掩码对照，不能视为122种独立策略。','',
        '同口径为USD10000、2023-04-03至2026-09-30、877个NAV日、固定2022美国495股及原执行继承代码，无杠杆整数股、原结算；全程排除现金分红。标准佣金0.3%/至少USD1、滑点0.1%，压力全部双倍。执行补全批另有一个不参与选股的继承代码，保留其边界。年化用实际日历跨度，原生bench的252bar年化另保留。','',
        '| 规则 | 标准年化 | 最大回撤 | 双倍成本年化 | 最大回撤 |',
        '|---|---:|---:|---:|---:|']
    for label,index,policy in chosen:
        rows=[a for a in accounts if a['study']==STUDIES[index]and a['policy']==policy]
        standard=next(a for a in rows if a['cost']=='standard');stress=next(a for a in rows if a['cost']=='stress')
        lines.append(f"| {label} | {standard['calendar_cagr']:.2%} | {-standard['max_drawdown']:.2%} | {stress['calendar_cagr']:.2%} | {-stress['max_drawdown']:.2%} |")
    lines.extend(['',
        '新增CFTC持仓状态参与仓位预算，原生标准年化19.75%/回撤21.89%，双倍成本17.40%/22.51%，显著低于原组合及同掩码满仓对照。四个实际账户与四条bench已完成且假设均拒绝；243周观察、24个特殊发布时间保守绑定仍不等于历史首次公开版本认证。详见[CFTC研究](../cftc_positioning_native_20261117_v1/README.md)。','',
        '另补充MUFG公布前日历预期：29份预选报告只得到7条可比headline CPI同比预测，7个非正向、0个正向，35个月未知，未过事前样本门槛，0账户/bench。它与FactSet提供者、测量及统计口径分别保留，不能混填来达标。详见[MUFG研究](../mufg_calendar_consensus_native_20261117_v1/README.md)。','',
        '词典规则和Sahm规则均低于各自同掩码满仓对照。因此，不能把高于原34.40%基准的全部差额归因于新闻或宏观信息。此前Markov满仓日历对照40.38%也不是门控收益。各失败、低收益、数据缺失和六次UNKNOWN均保留。','',
        '本次语义研究：固定到回测前公开的通用NLI模型，38份原始美联储声明、42个月末状态；六个简单语义例句全部正确，但实际月末分类38收紧、4中性、0宽松，未通过事前冻结的双向样本门槛。没有启动四个计划账户，没有新增bench和收益值；56项相关检查与独立重载核验只支持实现/输入结论。模型提示词、分块、门槛未为历史结果重调。详见[语义研究](../fomc_nli_source_native_20261117_v1/README.md)，当前有效封存清单为[evidence_manifest_v2.json](../fomc_nli_source_native_20261117_v1/evidence_manifest_v2.json)，旧日志清单修正记录保留。','',
        '市场一致预期覆盖已从旧汇总的0条更新为：FactSet原始27份CPI预告、54个headline/core预测与初次公布配对，覆盖27个决策月，15月未知。仍低于预先冻结的至少32个已知月，故0资金账户，不能用缺失为零或其他提供者混填。模型nowcast误差仍不冒充市场预期。','',
        '专用FOMC-RoBERTa来源未获准入：授权/历史权重及训练截止无法核实，0推理/账户，未绕过限制。连续历史公司新闻仍只有抽样日证据；2026年人工政策关系审核不能冒充回测前已有自动分类器。宏观共同状态用于组合上下文，个股事件/新闻因子才走Registry/factor_analysis；收益必须再经hypothesis/config/SignalEngine/backtest/实际bench。','',
        '后续优先补完整、具历史发布时间的公布前预期和公司关联事件，再冻结独立假设。现有重复观察窗口不是独立样本外；没有订单、部署或服务变更。本轮没有新增分红或公司行动数据请求。','',
        '完整逐账户状态、SQLite bench、重算日历年化/回撤与输入边界见[verification.json](verification.json)。'])
    (HERE/'README.md').write_text('\n'.join(lines)+'\n')
    files={str(p):sha(p)for p in HERE.iterdir()if p.is_file()and p.name not in ['reconcile.log','evidence_manifest.json']}
    files.update(sourcehashes)
    save(HERE/'evidence_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,
        new_accounts=0,actual_existing_benches_read=122,old_unknown_attempts_preserved=6,goal_complete=False))
    for path,digest in read(HERE/'evidence_manifest.json')['files'].items():assert sha(path)==digest,path
    print('MACRO_NEWS_READBACK',len(seen),len(accounts),len(unknown),sha(HERE/'evidence_manifest.json'),flush=True)


if __name__=='__main__':main()
