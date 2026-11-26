"""Native diagnostic/bench evidence, failures and statistical selection risk."""
from pathlib import Path
import sys
import shutil
import sqlite3

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
import numpy as np
import pandas as pd
from scipy.stats import ttest_1samp

from common import HERE, ROOT, read, save, sha
sys.path.insert(0,str(ROOT/'agent'))
from src.quantlib.multipletesting import benjamini_hochberg
from src.strategy_store.sqlite_store import SqliteStrategyStore
from src.strategy_store.models import ArtifactStatus
from src.hypotheses import HypothesisRegistry


def pct(value):
    return f'{100*value:.2f}%'


def main():
    p=read(HERE/'protocol.json')
    merger=read(HERE/'merger_native_validation.json')
    assert merger['source_sha256']==sha(ROOT/'agent/backtest/engines/us_cash_account.py')
    assert len(merger['fixtures'])==3
    assert sum(x['bench_rows'] for x in merger['fixtures'])==2
    assert all((x['status']=='ok')==x['expected_pass'] for x in merger['fixtures'])
    records=read(HERE/'runtime/diagnostics_v3/factor_receipts.json')
    tests=[]
    for row in records:
        result=row['result'];n=result.get('ic_count',0);probability=1.
        if result['status']=='ok' and n>=12:
            file=Path(result['output_dir'])/'ic_series.csv'
            probability=float(ttest_1samp(pd.read_csv(file,index_col=0).iloc[:,0],0).pvalue)
        tests.append({k:row[k] for k in ['cohort','horizon','offset','slice','factor']} | {'n':n,'raw_p':probability})
    fdr=benjamini_hochberg([x['raw_p'] for x in tests],fdr=.05)
    for row,q,rejected in zip(tests,fdr.adjusted_p_values,fdr.rejected,strict=True):row.update(adjusted_p=float(q),rejected=bool(rejected))
    pd.DataFrame(tests).to_csv(HERE/'multiple_testing.csv',index=False)
    diagnostic_rows=[]
    for row,test in zip(records,tests,strict=True):
        result=row['result']
        diagnostic_rows.append({**test,**{k:result.get(k) for k in ['status','ic_mean','ir','ic_positive_ratio','long_short_spread']},
                                **result.get('group_final_equity',{})})
    pd.DataFrame(diagnostic_rows).to_csv(HERE/'diagnostic_summary.csv',index=False)
    save(HERE/'selection_risk.json',{'family_size':len(tests),'rejected':fdr.n_rejected,'fdr':.05,
        'caveat':'Supplemental t/BH sensitivity under independence/appropriate dependence assumptions; not guaranteed realized FDR or independent OOS.'})
    names=p['factor_ids']+p['policies']
    labels=['Acceleration','52-week high','Risk-adjusted momentum','Low volatility','5d reversal','21d reversal','63-5 momentum',
            'Acceleration strategy','Static blend','Horizon blend','Stage switch','Causal IC blend']
    fig,axes=plt.subplots(1,2,figsize=(15,8),sharey=True)
    cmap=LinearSegmentedColormap.from_list('signed',['#b96527','#faf8f4','#225a8e'])
    for ax,cohort in zip(axes,p['cohorts'],strict=True):
        values=np.zeros((len(names),5));counts=[]
        for j,h in enumerate(p['horizons']):
            selected=[x for x in records if x['cohort']==cohort and x['horizon']==h and x['slice']=='all' and x['offset']==0]
            counts.append(selected[0]['result']['ic_count'])
            for i,name in enumerate(names):values[i,j]=next(x['result']['ic_mean'] for x in selected if x['factor']==name)
        image=ax.imshow(values,cmap=cmap,vmin=-.30,vmax=.30,aspect='auto')
        ax.set_xticks(range(5),[f'{h} sessions\nn={counts[i]}' for i,h in enumerate(p['horizons'])],fontsize=10)
        ax.set_yticks(range(len(names)),labels,fontsize=10);ax.tick_params(length=0,pad=8)
        for i in range(len(names)):
            for j in range(5):ax.text(j,i,f'{values[i,j]:+.3f}',ha='center',va='center',fontsize=9,color='white' if abs(values[i,j])>.22 else '#26333f')
        ax.axhline(6.5,color='#56616c',lw=1)
        for spine in ax.spines.values():spine.set_visible(False)
        ax.set_title(f'{cohort}: mean Rank IC\n2021-01 to 2026-09 | fixed historical cohort',fontsize=12,pad=14)
    fig.subplots_adjust(left=.20,right=.92,top=.88,bottom=.16,wspace=.18)
    fig.colorbar(image,ax=axes,fraction=.027,pad=.025,label='Mean Rank IC; before trading costs')
    fig.text(.20,.04,'Nonoverlapping observation dates. Common coverage within each cohort.\nConditional on missing/action label exclusions; historical replay is not independent OOS.',fontsize=10,color='#45515b')
    fig.savefig(HERE/'factor_horizon_ic.png',dpi=170,facecolor='white');plt.close(fig)
    evidence=read(HERE/'results.json');rows=evidence['accounts']
    pd.DataFrame([{k:v for k,v in r.items() if k!='segments'} for r in rows]).to_csv(HERE/'account_summary.csv',index=False)
    store=SqliteStrategyStore(db_path=HERE/'runtime/accounts_v1/strategy_store.db')
    hypotheses=HypothesisRegistry(path=HERE/'runtime/accounts_v1/hypotheses.json')
    lifecycle=[]
    for row in rows:
        alive=row['complete'] and row['sharpe']>.5 and row['max_drawdown']>-.30
        status=ArtifactStatus.BENCHING if alive else ArtifactStatus.DISABLED
        reason='Historical minimum metrics only; not independently qualified' if alive else ('Incomplete native evidence: UNKNOWN' if not row['complete'] else 'Historical SDM minima failed')
        store.update_status(row['artifact_id'],status,reason=reason)
        hypothesis=hypotheses.update(row['hypothesis_id'],status='testing' if alive else 'rejected',invalidation_notes=reason)
        if row['complete']:assert any(x['backtest_run_dir']==row['run_dir'] for x in hypothesis.run_cards)
        lifecycle.append({'key':row['key'],'status':status.value,'reason':reason})
    save(HERE/'lifecycle.json',{'decisions':lifecycle,'deployment_approved':0})
    lines=['# 港股扩池与长区间验证：21 日加速度及周期/阶段组合','',
        '**长区间未重复出上一轮短窗口的强信号。** 股票池从 10 只扩大为港交所 2019 年末完整 50 只固定历史队列，保留后来退市的恒生银行和停牌的碧桂园。'
        '行情从 2018 年起预热，评估 2021-01-04 至 2026-09-30；2021–2023 与 2024–2026 分开重放，不能称为独立 OOS。','',
        f"完成 {len(records):,} 次原生 factor_analysis；{evidence['native_attempts']} 个原生账户尝试，{evidence['completed']} 个完整完成并读回实际 bench，"
        f"{evidence['unknown']} 个保持 UNKNOWN。失败运行的部分成交与净值不作为完整收益，未部署或下单。",'',
        '## 加速度与持有周期','',
        '|股票池|预测交易日|平均 Rank IC|IR|非重叠观测|','|---|---:|---:|---:|---:|']
    for pool in p['cohorts']:
        for h in p['horizons']:
            r=next(x['result'] for x in records if (x['cohort'],x['horizon'],x['slice'],x['offset'],x['factor'])==(pool,h,'all',0,'core_momentum_acceleration_231_21'))
            lines.append(f"|{pool}|{h}|{r['ic_mean']:.4f}|{r['ir']:.4f}|{r['ic_count']}|")
    lines+=['','50 只队列中，21 日平均 IC≈0.0125、IR≈0.0603，未达到此前冻结的描述性门槛；63 日 IC 较高但 IR 仍不足，不能据此宣布 63 日最优。'
            '10 只旧队列在同一长区间也明显弱于上一轮约 14 个月的筛选结果。股票池、区间和每次观测数量不同，不把差异解释为扩池的因果效果。','',
            '![因子、周期与组合](factor_horizon_ic.png)','',
            '## 21 日加速度：时间与行情阶段','',
            '|切片|平均 IC|IR|观测数|','|---|---:|---:|---:|']
    for split in ['train','replay','trend','range','risk','2026']:
        r=next(x['result'] for x in records if (x['cohort'],x['horizon'],x['slice'],x['offset'],x['factor'])==('expanded50',21,split,0,'core_momentum_acceleration_231_21'))
        lines.append(f"|{split}|{r['ic_mean']:.4f}|{r['ir']:.4f}|{r['ic_count']}|")
    acceleration=next(x['result'] for x in records if (x['cohort'],x['horizon'],x['slice'],x['offset'],x['factor'])==('expanded50',21,'all',0,'core_momentum_acceleration_231_21'))
    lines+=['',f"21 日加速度正 IC 比例仅 {100*acceleration['ic_positive_ratio']:.2f}%。原生分组诊断的 G1–G5 末值依次为 "+
            '、'.join(f'{v:.4f}' for v in acceleration['group_final_equity'].values())+
            '，缺乏正向单调性。这里是非重叠标签的费用前分组诊断，不是可执行账户净值；小样本条件切片也不用于复利宣称收益。']
    lines+=['','上涨阶段略强，风险阶段接近零，震荡及 2026 单段样本偏少；2026 较高 IC 不能取代整个区间的弱证据。'
            '跨越时间切分点的标签不计入任一重放段，因此分段加权均值不必等于全区间均值。','',
            f"补充原生 BH 检验覆盖本轮 {len(tests):,} 次 IC 检验，5% FDR 下通过 {fdr.n_rejected} 项。"
            't 检验采用 IC 独立性的简化假设，BH 另有相关性条件；只作为筛选风险诊断，不保证实际 FDR 或账户收益显著。','',
            '## 原生账户与失败','',
            'HKD100,000，股票 Top5、80% 目标预算；同周期比较加速度单因子、固定三因子、按周期组合、阶段切换、已完成标签 IC 学习。'
            'expanded50 测试 5/10/21/42/63 日真实调仓；original10 在 21 日做同 Top5 匹配对照；2800 为 80% 初始预算买入持有。'
            '每项保留标准/压力费用及未知应收毛额/零估值四情景。当前整手表只作历史数量情景，不能证明 2021–2026 连续规则。','',
            '|股票池|调仓日|方法|标准毛额净 CAGR|压力毛额净 CAGR|标准毛额回撤|完整情景数|',
            '|---|---:|---|---:|---:|---:|---:|']
    groups=sorted({(r['cohort'],r['horizon'],r['policy']) for r in rows})
    for pool,h,policy in groups:
        group=[r for r in rows if (r['cohort'],r['horizon'],r['policy'])==(pool,h,policy)]
        a=next(r for r in group if r['cost']=='standard' and r['claim']=='gross');b=next(r for r in group if r['cost']=='stress' and r['claim']=='gross')
        lines.append(f"|{pool}|{h}|{policy}|{pct(a['calendar_cagr']) if a['complete'] else 'UNKNOWN'}|{pct(b['calendar_cagr']) if b['complete'] else 'UNKNOWN'}|{pct(-a['max_drawdown']) if a['complete'] else 'UNKNOWN'}|{sum(r['complete'] for r in group)}/4|")
    lines+=['','### 完整情景的成本与应收敏感性','',
            '|扩池组合|标准毛额 CAGR|压力毛额 CAGR|标准零估值 CAGR|压力零估值 CAGR|标准/压力零估值回撤|',
            '|---|---:|---:|---:|---:|---:|']
    for h,policy in [(21,'stage'),(21,'learned'),(63,'static'),(63,'horizon')]:
        group=[r for r in rows if (r['cohort'],r['horizon'],r['policy'])==('expanded50',h,policy)]
        cases=[next(r for r in group if r['cost']==cost and r['claim']==claim) for cost,claim in [('standard','gross'),('stress','gross'),('standard','zero'),('stress','zero')]]
        values=[pct(r['calendar_cagr']) if r['complete'] else 'UNKNOWN' for r in cases]
        dd='/'.join(pct(-r['max_drawdown']) if r['complete'] else 'UNKNOWN' for r in cases[2:])
        lines.append(f"|{h} 日 {policy}|"+'|'.join(values)+f'|{dd}|')
    lines+=['','63 日 horizon（低波动/风险调整动量）四情景完整，净年化约 2.95%–4.63%，回撤约 6.97%–8.93%；'
            '它不含加速度，不能作为加速度有效的证据。63 日 static 的零估值账户失败，不能只取毛额账户认定稳健。'
            '21 日阶段切换在费用与应收零估值共同压力下年化约 0.92%，学习组合约 -0.14%。'
            '这些是本轮内观察结果，不是挑选后的独立验证。','',
            '应收毛额仅计入净值、没有当作可花资金；零估值也不等于确认损失或实际分红为零。'
            '2800 的同口径控制保留相同现金及股息限制；不能把这一 80% 初始预算控制称为市场指数本身的总回报。'
            '各策略实际持仓敞口不同，均值见 account_summary.csv，收益/回撤差异未做风险暴露匹配。']
    lines+=['','### 调仓间隔与实际持有时间','',
            '预测标签的 h、调仓间隔 h 与已成交持仓年龄是不同概念：连续入选会继续持有，整手、现金与结算也会改变实际持仓。'
            '以下只展示标准成本/毛额完整原生账户；原生 metrics 的旧字段 avg_holding_days 实际来自 avg_holding_bars，日频这里按交易 bar 解释。','',
            '|组合|调仓交易日|已平仓交易平均持有 bar|平均股票总敞口|2021–2023 累计收益|2024–2026 重放累计收益|',
            '|---|---:|---:|---:|---:|---:|']
    for h,policy in [(21,'stage'),(21,'learned'),(63,'horizon')]:
        row=next(r for r in rows if (r['cohort'],r['horizon'],r['policy'],r['cost'],r['claim'])==('expanded50',h,policy,'standard','gross'))
        lines.append(f"|{policy}|{h}|{row['native_average_closed_trade_holding_bars']:.1f}|{pct(row['average_gross_exposure'])}|{pct(row['segments']['train']['total_return'])}|{pct(row['segments']['replay']['total_return'])}|")
    lines+=['','实际平均股票敞口约 26%–30%，明显低于 80% 目标预算，所以较小回撤不能直接解释为单位风险效率优于基准。'
            '分段是同一连续原生净值路径的拆分，未在分界重新清仓或重置资金，仍是历史重放。']
    failures=pd.Series([r['failure_reason'] for r in rows if not r['complete']]).value_counts()
    save(HERE/'failure_counts.json',failures.to_dict())
    lines+=['','主要失败原因（完整逐账户回执见 results.json）：','']
    for reason,count in failures.items():lines.append(f'- {count} 个：`{reason}`')
    lines+=['','UNKNOWN 表示该完整账户缺乏成立的收益证据，不等于已证明亏损。'
            '没有提高成交量参与率、移除失败股票、免除实物分派或把未完成清仓当作成功。'
            'HKD100,000/Top5 的单股预算为约 HKD16,000，部分高价整手会被原生分配器舍弃，实际敞口与名义股票数另见账户指标表。','',
            '## 原生扩展与数据核验','',
            '本轮在既有原生现金账户模块增加显式港股现金合并契约：已公告停止交易期间只保留最后观察到的估值、不生成报价或交易；'
            '生效日按每股 HKD155 转为不可花用应收。公告仅给支付/寄出最迟日期，没有把它当作本账户实际到账日期。'
            '终点仍停牌或交付尚未完成时保持失败，未通过过期报价强制平仓。未声明该契约的港股非现金行动保持原有 fail-closed 行为。','',
            '现金合并的独立原生技术验证使用真实冻结报价：毛额与零估值各完成 1 个实际 bench；终点落在停牌期的用例按预期失败且无 bench。'
            '它们不计入 124 个策略场景。首次技术尝试因 ETF 预算不足一整手而未产生已平仓交易、bench 被跳过；保留该失败，第二次仅调整技术用例预算以覆盖完整流程。','',
            '还区分未持仓的非终止型未知行动与终止事件，避免一次已过去、未持有的未知行动永久删除公司。'
            '腾讯京东/美团实物分派已计入经济信号指数；账户若持有却缺交付、碎股和现金证据，仍原生失败。'
            '拆股份额来自显式事件，不从复权系数推断股数；煤气历史股息单位修复及各输入缺口记录在数据文件和代码中。','',
            '对照 HKEX 全日停市公告，统一剔除 2023-07-17、09-01、09-08。原始供应商占位行保留。'
            'Yahoo 零成交量占位收盘不能用来推翻有成交的主报价；双方都有真实成交时仍未解决的差异保持未知。'
            '两次早期诊断尝试保留，正式证据为 diagnostics_v3 和 accounts_v1。','',
            '学习器最少 12 条已完成的非重叠标签，训练窗为 max(504,14×h) 个交易日。'
            '这是在查看扩池因子结果前修复的样本容量问题：固定 504 日根本容不下 42/63 日的 12 条标签。'
            '保存每次权重、状态、成熟标签数量和回退原因，并扰动未来行情/标签确认前缀不变。','',
            f"完整账户核对 {evidence['equity_rows']:,} 行净值、{evidence['fills_checked']:,} 笔成交、{evidence['target_cells_checked']:,} 个目标权重单元；108 项相关测试通过。"
            'Registry/factor_analysis/假设/配置/SignalEngine/backtest/关联/实际 SQLite bench 是主要证据；账本脚本只核对已发生的原生记录，不产生替代模拟收益。','',
            '## 来源与边界','',
            '[HKEX 2019 Fact Book，PDF第33页](https://www.hkex.com.hk/-/media/HKEX-Market/Market-Data/Statistics/Consolidated-Reports/HKEX-Fact-Book/HKEX-Fact-Book-2019/FB_2019.pdf) 确定历史 50 只队列；'
            '[HSBC 私有化文件](https://www.hsbc.com/investors/hsbc-proposal-to-privatise-hang-seng-bank) 支持恒生银行事件。'
            '主报价为冻结腾讯数据；Yahoo 为对照及股息/拆股事件源，恒生银行股息以 Digrin 与 S&P Global 表交叉核对。'
            '当前供应商历史修订、固定队列与公司行动缺口仍限制结论；不能声称全港股无偏复现或真实容量已认证。','',
            '下一步证据缺口：取得历史整手和券商实际公司行动到账/交付证据；在原生分配器内验证整手容量约束下的部分成交与未成交保留规则；'
            '扩展固定队列之外的历史纳入/退出股票，并把任何新规则另冻协议再完整回测。当前 65 个失败不会被这些计划覆盖为成功。','',
            'Vibe-Trading 0.1.18 原生工作流配合明确标注的本地现金账户、完整目标面板、因子阶段组合扩展。'
            '不把本地新增接口称作上游功能，不将旧独立账户追认为原生回测。当前结果不支持进入部署。','',
            '[协议](protocol.json) · [股票池](universe.json) · [完整账户及失败](results.json) · [统计修正](selection_risk.json) · '
            '[诊断指标及分组](diagnostic_summary.csv) · [账户指标](account_summary.csv) · [数据质量](data_quality.json) · [诊断核验](diagnostic_verification.json) · [生命周期](lifecycle.json)。','']
    (HERE/'README.md').write_text('\n'.join(lines))
    bindings={**read(HERE/'prepared.json')['source_hashes'],**read(HERE/'runtime/accounts_v1/manifest.json')['source_hashes']}
    for source,digest in bindings.items():
        assert sha(source)==digest,source
        snapshot=HERE/'runtime/source_snapshot'/Path(source).relative_to(ROOT)
        snapshot.parent.mkdir(parents=True,exist_ok=True)
        if not snapshot.exists():shutil.copyfile(source,snapshot)
        assert sha(snapshot)==digest
    native_files={}
    for row in rows:
        run=Path(row['run_dir'])
        for name in ['config.json','code/signal_engine.py','data_bridge.yaml','state.json','run_card.json','backtest_tool_receipt.json',
                     'bench_readback.json','research_provenance.json','artifacts/equity.csv','artifacts/fills.jsonl',
                     'artifacts/target_positions.csv','artifacts/metrics.csv','artifacts/cash_account_journal.json',
                     'artifacts/corporate_action_journal.json','artifacts/cash_receivables.json']:
            file=run/name
            if file.is_file():native_files[str(file.relative_to(HERE))]=sha(file)
    for row in records:
        if row['result']['status']=='ok':
            for name in row['result']['files']:
                file=Path(row['result']['output_dir'])/name
                native_files[str(file.relative_to(HERE))]=sha(file)
    # Hash a SQLite backup, not a live WAL database's mutable main file.
    snapshot=HERE/'runtime/strategy_store_snapshot.db'
    with sqlite3.connect(snapshot) as copied:
        store._conn.backup(copied)
        assert copied.execute('select count(*) from bench_history').fetchone()[0]==evidence['completed']
    save(HERE/'native_artifact_seal.json',{'files':native_files,'strategy_store_snapshot':str(snapshot.relative_to(HERE)),
        'strategy_store_sha256':sha(snapshot),
        'hypotheses_sha256':sha(HERE/'runtime/accounts_v1/hypotheses.json'),'source_snapshot':bindings})
    save(HERE/'completion.json',{'native_factor_requests':len(records),'native_attempts':len(rows),'native_complete':evidence['completed'],
        'unknown':evidence['unknown'],'actual_bench_rows':evidence['actual_bench_rows'],'expanded_historical_members':50,
        'account_period':[p['evaluation_start'],p['end']],'tests_passed':108,'independent_oos':False,'orders_submitted':0,'deployed':False,'separate_merger_technical_fixtures':3,'separate_merger_technical_benches':2})
    save(HERE/'evidence_seal.json',{'files':{str(f.relative_to(ROOT)):sha(f) for f in HERE.iterdir() if f.is_file() and f.name!='evidence_seal.json' and f.suffix!='.log'},
        'canonical_source_snapshot':{str(f):sha(f) for f in (HERE/'sources').rglob('*') if f.is_file()},
        'native_manifest_sha256':sha(HERE/'runtime/accounts_v1/manifest.json')})


if __name__=='__main__':main()
