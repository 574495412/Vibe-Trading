"""Read current native accounts/bench rows and distinguish incomplete inputs."""
from datetime import datetime,timezone
from pathlib import Path
import hashlib,json,sqlite3
import numpy as np
import pandas as pd
HERE=Path(__file__).resolve().parent
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
STUDIES=['macro_news_native_20261112_v1','bls_macro_state_repair_native_20261112_v1','macro_response_native_20261112_v1','company_news_daily_native_20261112_v1','fomc_text_response_native_20261112_v1','us_macro_forest_native_20261112_v1','us_epu_vintage_native_20261112_v1','us_nowcast_error_native_20261112_v1','us_gpr_vintage_native_20261113_v1','company_finbert_text_native_20261112_v1','earnings_tone_change_native_20261113_v1','fomc_cycle_source_native_20261114_v1','vix_term_structure_native_20261115_v1','pairwise_rank_strategy_native_20261115_v1','pairwise_para_completion_native_20261115_v2','markov_regime_source_native_20261116_v3']
def main():
    assert not(HERE/'evidence_manifest.json').exists()
    accounts=[];unknown=[];seen=set();sourcehashes={};counts=[]
    for study in STUDIES:
        folder=HERE.parent/study;p=folder/('native_results.json'if(folder/'native_results.json').exists()else'results.json');result=read(p);sourcehashes[str(p)]=sha(p)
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
                db.row_factory=sqlite3.Row;benches=[dict(r)for r in db.execute('SELECT *FROM bench_history WHERE artifact_id=?',(row['artifact_id'],))]
                assert db.execute('SELECT status FROM artifacts WHERE id=?',(row['artifact_id'],)).fetchone()[0]=='disabled'
            a=dict(study=study,policy=row['policy'],cost=row['cost'],run_dir=str(run),artifact_id=row['artifact_id'])
            for n in ['config.json','state.json','backtest_tool_receipt.json']:sourcehashes[str(run/n)]=sha(run/n)
            status=row.get('native_status',row.get('status'))
            if status!='ok':
                assert state['status']in ['failed','failure']and not benches
                a.update(calendar_cagr=None,max_drawdown=None,evidence='UNKNOWN_FULL_WINDOW');unknown.append(a);continue
            assert state['status']=='success'and len(benches)==1 and receipt['bench_record']['status']=='recorded'
            assert benches[0]['bench_type']=='initial'and benches[0]['run_dir']==str(run)
            eqpath=run/'artifacts/equity.csv';eq=pd.read_csv(eqpath,index_col=0,parse_dates=True,float_precision='round_trip')
            assert len(eq)==877 and str(eq.index[0].date())=='2023-04-03'and str(eq.index[-1].date())=='2026-09-30'
            nav=np.r_[10000.,eq.equity.to_numpy()];cagr=float((nav[-1]/10000.)**(365.25/(eq.index[-1]-eq.index[0]).days)-1);dd=float((nav/np.maximum.accumulate(nav)-1).min())
            assert abs(cagr-row['calendar_cagr'])<1e-12 and abs(dd-row['max_drawdown'])<1e-12
            assert abs(benches[0]['max_drawdown']-dd)<2e-6
            metric=pd.read_csv(run/'artifacts/metrics.csv').iloc[0];annual=float((nav[-1]/10000.)**(252/len(eq))-1)
            assert abs(metric.annual_return-annual)<2e-6 and abs(benches[0]['annual_return']-annual)<2e-6
            sourcehashes[str(eqpath)]=sha(eqpath);a.update(calendar_cagr=cagr,max_drawdown=dd,meets_50_25=bool(cagr>=.5 and dd>=-.25),actual_initial_bench=benches[0]);accounts.append(a);complete+=1
        counts.append(dict(study=study,attempts=len(rows),complete=complete,unknown=len(rows)-complete))
    consensus=read(HERE.parent/'macro_surprise_admission_native_20261112_v1/results.json')
    input_receipts={}
    for name,filename in [('macro_surprise_admission_native_20261112_v1','results.json'),('policy_news_links_native_20261113_v1','results.json'),('earnings_uncertainty_source_native_20261115_v1','screen_results.json'),('earnings_tone_innovation_source_native_20261113_v1','results.json'),('policy_semantic_202510_native_20261114_v1','results.json')]:
        p=HERE.parent/name/filename;input_receipts[name]=dict(path=str(p),sha256=sha(p),result=read(p))
    save(HERE/'verification.json',dict(checked_at=datetime.now(timezone.utc).isoformat(),studies=counts,attempts=len(seen),completed_native_accounts=len(accounts),actual_initial_benches=len(accounts),unknown_accounts=unknown,accounts=accounts,source_file_hashes=sourcehashes,input_only_evidence=input_receipts,historical_consensus_rows=consensus['historical_consensus_rows'],new_accounts_created_by_this_reconciliation=0,new_benches_created_by_this_reconciliation=0,goal_complete=any(a['meets_50_25']for a in accounts),independent_OOS=False,orders=0,services_changed=False))
    chosen=[('原股票组合',0,'baseline'),('FOMC事件',0,'fomc'),('通胀仓位上限',1,'inflation_cap'),('公布后个股反应',2,'macro_response'),('新闻覆盖/文档语调',3,'mixed'),('FOMC文本/个股反应',4,'text_response'),('VIX/股票特征森林',5,'blend'),('EPU新闻不确定性',6,'epu_switch'),('通胀模型预测误差',7,'nowcast_switch'),('GPR地缘新闻风险',8,'gpr_switch'),('公告FinBERT语调',9,'text_blend'),('公告语调变化',10,'text_blend'),('宏观联合成对排序（执行补全）',14,'ranker')]
    # Additional calendar/risk rules retain their own same-calendar controls.
    for idx in [11,12,15]:
        for policy in sorted({a['policy']for a in accounts if a['study']==STUDIES[idx]}):
            chosen.append((('FOMC周期:'if idx==11 else'VIX期限:'if idx==12 else'Markov状态:')+policy,idx,policy))
    lines=['# 宏观事件、新闻与股票组合：原生证据更新','',f"本次读回{len(STUDIES)}批研究、{len(seen)}次账户尝试，其中{len(accounts)}个完整账户/{len(accounts)}条实际SQLite初始bench，{len(unknown)}个完整窗口UNKNOWN。包括基准、固定预算和缺失掩码对照，不等于独立策略数量。汇总本身新建账户0；本轮Markov研究新完成8个账户/8条bench，含4个同日历预算对照。此前执行补全6个账户单列保留。旧6次UNKNOWN尝试仍保留，不改写成历史成功。",'',
        '同口径：2023-04-03至2026-09-30、USD10000、固定2022美国495股及原8个执行继承代码；补全批另有1个不参与选股的执行代码、无杠杆整数股、原结算、全部现金分红排除、标准佣金/滑点及其双倍压力情景。表中年化为365.25/实际日历跨度；bench的252bar年化分别保留。','',
        '| 规则 | 标准年化 | 最大回撤 | 双倍成本年化 | 最大回撤 |','|---|---:|---:|---:|---:|']
    for label,idx,policy in chosen:
        matches={a['cost']:a for a in accounts if a['study']==STUDIES[idx]and a['policy']==policy}
        if set(matches)!={'standard','stress'}:continue
        a,b=matches['standard'],matches['stress'];lines.append(f"| {label} | {a['calendar_cagr']:.2%} | {-a['max_drawdown']:.2%} | {b['calendar_cagr']:.2%} | {-b['max_drawdown']:.2%} |")
    lines+=['','宏观和新闻已经实际参与研究；加入数据不等于提高收益。FOMC事件规则仅小幅优于原基准，EPU/GPR主要降低回撤并牺牲收益；额外择时须查看各批同日历、固定预算对照。冻结失败全部保留，不反转符号或重调权重。Markov门控标准仅5.73%/19.86%，匹配原预算对照34.85%/20.87%；40.38%/21.64%为同日历满仓对照，不能归功于门控，也未达到50%目标。','',
        '原排序批两次PARA中止/UNKNOWN保留。独立执行补全批按Class B未作选择1:1条款、完成公告+1h在09:48可得的时钟，扩展原生收盘确认/次日处理，新增仅2天PSKY行情，不重训或改信号。6个新账户全完成，排序标准年化12.91%/回撤28.61%，双倍成本11.05%/28.83%，经济拒绝。','',
        '## 现有能力和明确缺口','',
        '- 宏观事件：会议日历、历史声明文本、BLS初次公布值/模型预测误差；共同状态经原生SignalEngine用于仓位或组合上下文，不复制为数百个独立股票IC。',
        '- 新闻风险：EPU/GPR按历史版本/时钟准入。公司公告FinBERT、语调变化及LM不确定性另保留原生诊断和失败。LM在5678份既有原始公告摘录上完成6次FA，完整IC−0.000318、IR−0.0065，未过门槛；其他文本指标分别见各原始报告，不混为新有效alpha。',
        '- 政策/监管与公司关系：初始原生接口已验证2份NVIDIA披露；其后多批手工回溯关系审核另见policy_semantic_202510检查点。实际人工审核在2026年，不能当作2023–2026已有自动分类器或连续新闻因子；公司直接关系及附条件状态仍须区分。',
        '- 真正公布前市场一致预期仍为0条。168个初次公布数值不能称168个超预期；模型预测不冒充市场一致预期。',
        '- 公司新闻仅41/42个抽样源日，不是连续历史；缺失不计为中性。完整且有历史实体关联的连续政策/公司新闻仍待补齐。',
        '- 冻结联合排序实际接入161个声明输入：158个价量字段、2个前一会话Cboe输入、1个报告股本发行特征；160个有真实观察，VWAP仍UNKNOWN。该模型没有完整回测前新闻训练集，不声称新增公司新闻模型或新闻贡献；该排序补全批只补执行，不新增FA或拟合；本轮另验证Markov共同状态，不增加股票Registry因子。',
        '- 排序只在2023-03-31前成熟数据上选参：18训练月/6验证月、50次真实拟合（35组不同参数），选定后冻结42月；实际固定版本ndcg语义为NDCG@32。原假设/算法/特征/费用未在发现兼容差异后调整。','',
        '## 本轮模型和数据边界\n\nMarkov采用源最终756收盘/755收益、2状态、BFGS/EM，无参数搜索；先核对state0确为低方差、收敛与最后filter/smoother一致，再按前一已完成收盘+1h进入后续开盘。复用876个冻结拟合、原生补算1条后，共877端点及6次真实未来/截断重算通过；51项相关检查通过。0新股票FA/Registry定义。原日历预检875次MLE前失败/2次真实拟合、随后877拟合中1个概率单ULP边界拒绝均封存，未回写旧UNKNOWN；数值修复不改模型或source argmax。\n\n另行阅读的In & Out需要11个完整资产输入，首次SPY请求HTTP429后停止，Stooq浏览器挑战也未绕过；该来源数据准入未知，0资金账户，不能加入上述账户UNKNOWN计数。\n\n## 后续验收','',
        '连续政策/监管新闻先补原始覆盖、发布时间、去重、公司/产品直接关系和限定说明；宏观超预期先补具名提供者的公布前预测快照。冻结新假设后，个股因子走Registry/factor_analysis，组合走hypothesis/config/SignalEngine/backtest/link/实际bench，再核对原组合、同可用性对照和双倍成本。仍以净年化至少50%、最大回撤不超过25%为目标；当前重复观察窗口不是独立样本外。','',
        '当前哈希与建模可用时钟不认证历史首次可得。执行补全只核实阻断事件、请求2天继承股票行情，不补分红。新增执行代码改变自动等权参考指数/active_ret，跨接口不使用这些相对指标；对照账户实际NAV、成交和现金保持精确一致。次日股票可卖出为研究交收模型，未经券商认证。没有订单、部署或服务变更。','',
        '逐账户执行状态、实际SQLite bench和重算指标见[verification.json](verification.json)。原模型及旧UNKNOWN见[原冻结报告](../pairwise_rank_strategy_native_20261115_v1/README.md)；新完整排序账户见[执行补全报告](../pairwise_para_completion_native_20261115_v2/README.md)；本轮模型和8个完整资金账户见[Markov报告](../markov_regime_source_native_20261116_v3/README.md)。']
    (HERE/'README.md').write_text('\n'.join(lines)+'\n')
    save(HERE/'readback_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files={str(p.relative_to(HERE)):sha(p)for p in HERE.iterdir()if p.is_file()and p.name!='evidence_manifest.json'},source_file_hashes=sourcehashes,goal_complete=any(a['meets_50_25']for a in accounts)))
    print('MACRO_NEWS_CURRENT_READBACK',len(seen),len(accounts),len(unknown),flush=True)
if __name__=='__main__':main()
