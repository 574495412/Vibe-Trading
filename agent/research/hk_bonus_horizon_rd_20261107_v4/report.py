"""Audited native scenario comparisons; unknown custody is never a success claim."""
from pathlib import Path
import shutil
import sqlite3
import sys
import numpy as np
import pandas as pd
from scipy.stats import ttest_1samp
from common import HERE,ROOT,PRIOR,DATA,read,save,sha
sys.path.insert(0,str(ROOT/'agent'))
from src.quantlib.multipletesting import benjamini_hochberg
from src.strategy_store.sqlite_store import SqliteStrategyStore
from src.strategy_store.models import ArtifactStatus
from src.hypotheses import HypothesisRegistry


def pct(value):return f'{100*value:.2f}%'
def value(row,field='calendar_cagr'):return pct(row[field]) if row['complete'] else 'UNKNOWN'


def main():
    p=read(HERE/'protocol.json');e=read(HERE/'results.json');rows=e['accounts']
    diagnostic=read(HERE/'runtime/diagnostics/factor_receipts.json');tests=[];joint_p=[];unique_tests={}
    for family,records in [('v2',read(DATA/'runtime/diagnostics_v3/factor_receipts.json')),
        ('v3',read(PRIOR/'runtime/diagnostics/factor_receipts.json')),('v4',diagnostic)]:
        for row in records:
            result=row['result'];prob=1.
            if result['status']=='ok' and result['ic_count']>=12:
                series=pd.read_csv(Path(result['output_dir'])/'ic_series.csv',index_col=0).iloc[:,0]
                prob=float(ttest_1samp(series,0).pvalue)
                if not np.isfinite(prob):prob=1.
            signature=(row['factor_sha256'],row['label_sha256'],result.get('n_groups',5))
            if signature in unique_tests:assert abs(unique_tests[signature]-prob)<1e-10
            else:unique_tests[signature]=prob
            joint_p.append(prob)
            if family=='v4':tests.append({k:row[k] for k in ['horizon','offset','slice','factor']}|
                {k:result.get(k) for k in ['status','ic_mean','ir','ic_count','ic_positive_ratio','long_short_spread']}|
                result.get('group_final_equity',{})|{'raw_p':prob})
    current=benjamini_hochberg([r['raw_p'] for r in tests],fdr=.05);joint=benjamini_hochberg(joint_p,fdr=.05)
    deduplicated=benjamini_hochberg(list(unique_tests.values()),fdr=.05)
    for row,q,passed in zip(tests,current.adjusted_p_values,current.rejected,strict=True):row.update(adjusted_p=float(q),rejected=bool(passed))
    pd.DataFrame(tests).to_csv(HERE/'factor_summary.csv',index=False)
    save(HERE/'selection_risk.json',{'current_family':len(tests),'current_bh_rejections':current.n_rejected,
        'v2_v3_v4_family':len(joint_p),'joint_bh_rejections':joint.n_rejected,
        'unique_input_family':len(unique_tests),'unique_input_bh_rejections':deduplicated.n_rejected,
        'deduplication':'Exact factor CSV hash, label CSV hash, group count; repeated identical tests are not new evidence',
        'caveat':'Supplemental IC t/BH sensitivity; independence/dependence conditions not guaranteed. Scenarios reuse history and are not independent samples. No independent OOS qualification.'})
    pd.DataFrame([{k:v for k,v in row.items() if k!='segments'} for row in rows]).to_csv(HERE/'account_summary.csv',index=False)
    def case(window,h,offset,policy,cost,claim,halt='last',group='primary'):
        return next(row for row in rows if (row['window'],row['horizon'],row['offset'],row['policy'],row['cost'],row['claim'],row['halt'],row['group'])==
            (window,h,offset,policy,cost,claim,halt,group))
    primary=[r for r in rows if r['group']=='primary'];conditional=[r for r in rows if r['complete'] and r['pending_bonus_quantity']>0]
    prior_failed=[r for r in read(PRIOR/'results.json')['accounts'] if not r['complete']]
    assert len(prior_failed)==40
    comparisons=[]
    for r in prior_failed:
        new=case('full',r['horizon'],0,r['policy'],r['cost'],r['claim'],r['halt'])
        comparisons.append({'prior_key':r['key'],'prior_failure':r['failure_reason'],'new_key':new['key'],
            'new_native_complete':new['complete'],'new_native_cagr':new.get('calendar_cagr'),'pending_bonus_quantity':new.get('pending_bonus_quantity'),
            'broker_delivery_confirmed':False,'actual_custody_reproduction':'UNKNOWN','new_failure':new.get('failure_reason',''),
            'meaning':'Conditional pending-right scenario does not retroactively resolve delivery uncertainty'})
    pd.DataFrame(comparisons).to_csv(HERE/'prior_unknown_map.csv',index=False)
    attrs=pd.read_csv(HERE/'stage_attribution.csv')
    failures=pd.Series([r['failure_reason'] for r in rows if not r['complete']],dtype=object).value_counts().to_dict()
    save(HERE/'failure_counts.json',failures)
    lifecycle=[];snapshots=[];source_bindings={**read(HERE/'prepared.json')['source_hashes']}
    for store_name in e['stores']:
        out=HERE/'runtime'/store_name;store=SqliteStrategyStore(db_path=out/'strategy_store.db');hyp=HypothesisRegistry(path=out/'hypotheses.json')
        cases=read(out/'accounts.json')
        for r in cases:
            verified=next(x for x in rows if x['key']==r['key'])
            qualified_min=verified['complete'] and verified.get('pending_bonus_quantity',0)==0 and verified['sharpe']>.5 and verified['max_drawdown']>-.30
            status=ArtifactStatus.BENCHING if qualified_min else ArtifactStatus.DISABLED
            reason='Historical native minima only; no independent qualification' if qualified_min else (
                'Custody UNKNOWN; conditional nontradable bonus valuation only' if verified['complete'] and verified.get('pending_bonus_quantity',0)>0 else
                'Native account incomplete or historical minima failed')
            store.update_status(r['artifact_id'],status,reason=reason)
            h=hyp.update(r['hypothesis_id'],status='testing' if qualified_min else 'rejected',invalidation_notes=reason)
            if verified['complete']:assert any(c['backtest_run_dir']==r['run_dir'] for c in h.run_cards)
            lifecycle.append({'key':r['key'],'status':status.value,'reason':reason})
        for orphan in read(HERE/'recovery_plan.json')['orphan_attempts']:
            if Path(orphan['run_dir']).parent.parent!=out:continue
            cfg=read(Path(orphan['run_dir'])/'config.json');artifact=store.get_artifact(cfg['artifact_id'])
            if artifact is not None:store.update_status(artifact.id,ArtifactStatus.DISABLED,reason='ENOSPC before complete execution evidence; preserved orphan, excluded from frozen outcomes')
        snapshot=HERE/'runtime'/f'store_snapshot_{store_name}.db';copied=sqlite3.connect(snapshot);store._conn.backup(copied)
        assert copied.execute('select count(*) from bench_history').fetchone()[0]==sum(r['complete'] for r in rows if r['key'] in {c['key'] for c in cases})
        copied.execute('PRAGMA journal_mode=DELETE');copied.close();snapshots.append({'store':store_name,'path':str(snapshot.relative_to(HERE)),'sha256':sha(snapshot)})
        source_bindings.update(read(out/'manifest.json')['source_hashes'])
    save(HERE/'lifecycle.json',{'decisions':lifecycle,'deployment_approved':0,'pending_custody_cases_disabled':len(conditional)})
    lines=['# 港股红股权益、持有周期与行情阶段：原生研发 v4','',
        '**发行已确认，券商交付仍未知；条件模型结果不等于实账户复现。** 本轮核验煤气0003的每20股获1股红股、除权/登记、发行与碎股安排，'
        '扩展原生现金账户为未确认交付权益建账；没有把股票寄出日、开始交易日或发行披露当作本账户实际到账日。','',
        f"冻结并执行 {e['native_attempts']} 个正式原生场景：{e['native_execution_complete']} 个完整原生模型运行和实际bench，{e['native_failed']} 个原生失败。"
        f"其中 {len(conditional)} 个运行仍持有未交付红股权益，收益只能作为条件情景；券商交付未证实。"
        '上轮40个UNKNOWN及全部旧失败、协议、bench保留，不能追认为成功。未部署、未下单、未修改运行服务。','',
        '## 官方证据与原生处理','',
        '煤气通函确认每20股获1股，2021-06-04除权、06-10登记，证书计划06-21寄出、06-22开始交易；'
        '零碎权益由公司汇集出售、净款归公司，不能伪造持有人现金补偿。下一日披露确认06-21发行888,565,242股。'
        '这些公开文件没有账户级券商交付证明。公告/发行材料身份、比例及股份总量算术核验见 source_review.json。','',
        '原生实现保留原持仓数量和成本，把整股红股数量记为不可交易的权益应收，随实测开/收盘价估值或记零。'
        '每次估值变动只改变净值及被锁定的权益金额，不增加可用资金。原股卖出后权益仍保留；有已观察发行证据后，后续分红按原股及待交付权益分别核对。'
        '不把50股权益与1000股整手合并后当作可卖库存；不制造碎股成交、交付或到账。非整股受益分配及后续未支持行动保持失败。','',
        '这里的毛额/零值是估值与流动性敏感性情景。协议中的“bounds”不表示能够严格包住真实交付、卖出和再投资后的策略收益；'
        '不同估值也会改变原生目标数量和后续路径；本模型只扣配置的交易费用，没有宣称未知券商红股处理费已确认。期末原股可已清仓，待交付红股仍未卖出，不能称为全部资产已清算的现金收益。','',
        '## 研究范围与完整性','',
        'Vibe-Trading0.1.18，固定2019年末50只历史队列，名义报价/经济回报指数沿用v2冻结来源，从2018年预热。'
        '协议中继承的旧repair说明及learner注记仅为父实验背景，v4实际契约以bonus_event、rules、windows和本轮桥接为准；原协议未改写，详见protocol_clarifications.json。'
        '全区间2021-01-04至2026-09-30；另建2021–2023及2024–2026初始HKD100,000账户。'
        '比较5/10/21/42/63日调仓、0及半周期起点、两个单因子、等权及固定阶段倾斜。'
        '标准/压力费用、未知现金应收与停牌估值交叉保留；额外8例固定现金毛额而只将红股记零，隔离红股估值影响。','',
        'HKD100,000、Top5、80%目标预算；标准双边费用50bp/最低15、滑点10bp，压力100bp/最低30、滑点20bp。'
        '整手、前一交易日0.1%容量、部分成交、T+2和已公告停复牌规则保持。起点偏移前先持现金，不能将敞口差异解释为因果改善；其他股票的历史整手仍未连续认证。','',
        '|场景组|数量|原生模型完整且实际bench|原生失败|','|---|---:|---:|---:|']
    for group in ['primary','control','ablation','strict_guard']:
        group_rows=[r for r in rows if r['group']==group];lines.append(f"|{group}|{len(group_rows)}|{sum(r['complete'] for r in group_rows)}|{sum(not r['complete'] for r in group_rows)}|")
    lines+=['','严格对照保留旧split事件及拒绝行为，不能因有公开发行公告就自动执行无交付证据的股份。另有两项原生技术预检不计入469项。'
        '首次预检在运行任何策略前发现网格数量算术错误（训练/重放各有两起点，均为64而非32），保留原协议和失败；'
        '修正计数为469，没有根据收益改变参数、行情或诊断。','',
        '## 63日：两单因子、等权与阶段倾斜','',
        '以下为全区间、末次成交价停牌情景。lowvol为注册63日低波动；riskadj为注册252/21风险调整动量；'
        'blend为各50%截面百分位；tilt在已观察上涨/震荡/风险阶段将低波动/动量置为25/75、50/50、75/25，未经本轮收益拟合。'
        'pending列大于零时整行均有交付未知限制；零估值没有消灭实际权益数量。','',
        '|方法|起点偏移|标准毛额CAGR|压力毛额CAGR|标准零值CAGR|压力零值CAGR|标准毛额回撤|标准毛额pending股数|',
        '|---|---:|---:|---:|---:|---:|---:|---:|']
    for policy in p['policies']:
        for offset in (0,31):
            group=[case('full',63,offset,policy,c,q) for c,q in [('standard','gross'),('stress','gross'),('standard','zero'),('stress','zero')]]
            a=group[0];lines.append(f'|{policy}|{offset}|'+ '|'.join(value(r) for r in group)+'|'+
                (pct(-a['max_drawdown']) if a['complete'] else 'UNKNOWN')+'|'+(str(a['pending_bonus_quantity']) if a['complete'] else 'UNKNOWN')+'|')
    a=case('full',63,0,'blend','stress','zero');b=case('full',63,31,'blend','stress','zero')
    lines+=['',f"**63日等权尚未证明稳健优势：** 压力成本+零应收情景下，原起点年化 {value(a)}，"
        f"半周期偏移后 {value(b)}，回撤分别为 {pct(-a['max_drawdown']) if a['complete'] else 'UNKNOWN'} / {pct(-b['max_drawdown']) if b['complete'] else 'UNKNOWN'}。"
        '起点差异也改变了初始现金等待及后续持仓，不能解释为持有周期本身的因果收益。'
        '风险调整动量与阶段倾斜亦随起点和区间变化，当前仅两个固定起点与已观察历史，不支持宣布63日最优或策略已独立验证。']
    lines+=['','## 等权组合：持有/调仓周期与起点','',
        '|调仓日|偏移|标准毛额CAGR|压力毛额CAGR|压力零值CAGR|压力零值回撤|标准毛额可交易股票平均敞口|已平仓平均持有bar|',
        '|---|---:|---:|---:|---:|---:|---:|---:|']
    for h in p['horizons']:
        for offset in (0,h//2):
            a=case('full',h,offset,'blend','standard','gross');b=case('full',h,offset,'blend','stress','gross');c=case('full',h,offset,'blend','stress','zero')
            lines.append(f'|{h}|{offset}|{value(a)}|{value(b)}|{value(c)}|'+(pct(-c['max_drawdown']) if c['complete'] else 'UNKNOWN')+'|'+
                (pct(a['average_gross_exposure']) if a['complete'] else 'UNKNOWN')+'|'+(f"{a['native_average_closed_trade_holding_bars']:.1f}" if a['complete'] else 'UNKNOWN')+'|')
    lines+=['','调仓间隔不等于实际持有时间；原生avg_holding_days旧字段指已平仓交易bar，未包括仍未交付的红股权益。'
        '平均可交易股票敞口及额外红股权益名义/估值敞口均在account_summary.csv，低回撤未进行风险暴露匹配。','',
        '## 时间区间：重新初始化账户','',
        '训练/重放窗口均重新注入100,000现金，使用此前真实历史预热，但不继承旧持仓、现金应收或红股权益。'
        '因此不同区间也有初始状态和交易日历变化，不能只归因为市场阶段；历史已经看过，所有窗口均不是独立OOS。','',
        '|区间|方法|偏移|标准毛额CAGR|压力毛额CAGR|压力零值CAGR|标准毛额回撤|','|---|---|---:|---:|---:|---:|---:|']
    for window in ['train','replay']:
        for policy in p['policies']:
            for offset in (0,31):
                a=case(window,63,offset,policy,'standard','gross');b=case(window,63,offset,policy,'stress','gross');c=case(window,63,offset,policy,'stress','zero')
                lines.append(f'|{window}|{policy}|{offset}|{value(a)}|{value(b)}|{value(c)}|'+(pct(-a['max_drawdown']) if a['complete'] else 'UNKNOWN')+'|')
    lines+=['','## 63日阶段与成本后的归因','',
        '同一连续原生账户的每日净收益按前收盘已观察的2800阶段归因；下表为平均日log净收益bp，避免将不等长阶段累计收益直接比较。'
        '不拼成独立可交易阶段账户，不年化不连续日期。全区间、等权、末价停牌；所有政策/周期/费用组合见stage_attribution.csv。','',
        '|偏移|费用|应收|上涨日均log bp/日数|震荡日均log bp/日数|风险日均log bp/日数|','|---|---|---|---:|---:|---:|']
    for offset in (0,31):
        for cost in p['costs']:
            for claim in p['claim_cases']:
                row=case('full',63,offset,'blend',cost,claim);values=[]
                for stage in ['trend','range','risk']:
                    a=attrs[(attrs.key==row['key'])&(attrs.state==stage)]
                    values.append(f"{a.iloc[0].mean_log_bps:.3f}/{int(a.iloc[0].sessions)}" if len(a) else 'UNKNOWN')
                lines.append(f'|{offset}|{cost}|{claim}|'+ '|'.join(values)+'|')
    lines+=['','等权组合各周期的标准成本、毛额情景，平均日log净收益bp如下；两起点都保留，不选择较好的起点。','',
        '|调仓日|偏移|上涨log bp|震荡log bp|风险log bp|','|---|---:|---:|---:|---:|']
    for horizon in p['horizons']:
        for offset in (0,horizon//2):
            row=case('full',horizon,offset,'blend','standard','gross');values=[]
            for state in ['trend','range','risk']:
                a=attrs[(attrs.key==row['key'])&(attrs.state==state)]
                values.append(f"{a.iloc[0].mean_log_bps:.3f}" if len(a) else 'UNKNOWN')
            lines.append(f'|{horizon}|{offset}|'+ '|'.join(values)+'|')
    lines+=['','## 基准与红股估值分离','',
        '|窗口|费用|现金应收|2800控制CAGR|控制回撤|','|---|---|---|---:|---:|']
    for r in rows:
        if r['group']=='control':lines.append(f"|{r['window']}|{r['cost']}|{r['claim']}|{value(r)}|"+(pct(-r['max_drawdown']) if r['complete'] else 'UNKNOWN')+'|')
    lines+=['','2800控制为80%初始预算买入持有，使用同样现金/费用约束，不等于指数总回报，也未对股票策略做风险敞口匹配。','',
        '|低波动63日偏移|费用|现金毛额+红股毛额CAGR|现金毛额+红股零值CAGR|红股仍未交付|','|---|---|---:|---:|---|']
    for offset in (0,31):
        for cost in p['costs']:
            a=case('full',63,offset,'lowvol',cost,'gross');b=case('full',63,offset,'lowvol',cost,'gross',group='ablation')
            lines.append(f'|{offset}|{cost}|{value(a)}|{value(b)}|是，不能花用或卖出|')
    lines+=['','## 原生因子与筛选风险','',
        f"本轮280次原生factor_analysis，费用前分组及IC完整保留。当前家族5%补充BH通过{current.n_rejected}项，"
        f"主合并汇总按相同因子/标签输入及分组参数去重后，{len(unique_tests)}项唯一输入检验通过{deduplicated.n_rejected}项。"
        f"未去重的v2/v3/v4共{len(joint_p)}个请求产生{joint.n_rejected}个拒绝，仅保留作审计对照；重复请求不是新增独立证据。"
        't/BH有独立性及相关性条件，不保证真实FDR；469场景不是469份独立样本。63日仅约22个非重叠观测，'
        '高IC不能替代稳定IR、分组单调性、成本后表现和真正未见数据。新增bonus标签窗口被保守剔除；经济回报指数未改写。','',
        '|因子/组合|63日IC|IR|正IC比例|非重叠观测|','|---|---:|---:|---:|---:|']
    for name in p['policies']:
        r=next(x['result'] for x in diagnostic if (x['horizon'],x['offset'],x['slice'],x['factor'])==(63,0,'all',name))
        lines.append(f"|{name}|{r.get('ic_mean',0):.4f}|{r.get('ir',0):.4f}|{pct(r.get('ic_positive_ratio',0))}|{r.get('ic_count',0)}|")
    lines+=['','## 失败、代码与证据','',
        f"独立核对{e['equity_rows']:,}行原生净值、{e['fills_checked']:,}笔原生模拟成交和{e['target_cells_checked']:,}个目标权重单元；"
        '同时逐日核对不可交易红股的数量、开收盘估值、不可用购买力及后续分红，期末权益仍保留。315项相关测试通过，1项跳过；'
        '未来行情/阶段扰动和调仓日历核验记录在diagnostic_verification.json；8组无红股暴露账户与v3完整目标/净值一致，56组训练窗口终点前的路径与全区间前缀一致。','',
        '原生失败原因：','']
    for reason,count in failures.items():lines.append(f'- {count}项：`{reason}`')
    lines+=['','原生模型能运行不代表券商交付不确定性消失。所有有待交付权益的策略容器保持disabled，其他满足历史最低指标的仅benching，部署批准为0。'
        '期末无法完成受容量约束的原股清仓、缺报价或未支持公司行动仍失败。上轮40个严格失败对应表保留UNKNOWN，不以新的条件账户替换。','',
        '主要工作流为Registry/factor_analysis和hypothesis/config/SignalEngine/backtest/link/实际SQLite bench。'
        '新增红股权益契约属于本地原生模块扩展，不宣称上游已有；账本脚本只核验原生成交，不产生替代模拟账户。'
        '四个工作进程使用独立研究库；三个进程因ENOSPC终止，缺少完整账户证据的三次启动保留为中断记录，未计入469个正式终态。'
        '无损去重恢复空间后，仅将未完成键按相同协议放入三个恢复库；已完成的金融失败不重试、不放宽容量。当前共七个研究库。'
        '重复不可变工件采用硬链接节省空间，原路径、内容和旧seal保留；没有删除旧失败或行情。','',
        '## 来源与后续门槛','',
        '[煤气股东通函](https://www1.hkexnews.hk/listedco/listconews/sehk/2021/0421/2021042100572.pdf)；'
        '[港交所除权通告](https://www.hkex.com.hk/-/media/HKEX-Market/Services/Circulars-and-Notices/Participant-and-Members-Circulars/SEHK/2021/PMI2021070_e.pdf)；'
        '[实际发行披露](https://www.towngas.com/media/getattachment/ea800399-35cc-4d22-b1cf-f4b9e339e2ff/E_Next-Day-Disclosure-Return_20210621.pdf)。'
        '已剔除检索中同名日期但证券代码6838的其他发行人通函，保留拒绝记录。','',
        '仍需账户级交付及受益人碎股分配证据，才可实现实际交付后整手/碎股交易及完全清算收益；不能从邮寄或上市安排推断。'
        '还需历史整手、时点可得数据及真正未参与选型的数据验证。当前结论仅限冻结情景，不支持部署。','',
        '复核顺序：verify.py，再report.py；原四个库为runtime/shard_0至shard_3，恢复库为recovery_shard_0/1/3。原始证券资料、程序快照、协议、执行状态、实际bench和核验均封存。','',
        '[协议](protocol.json) · [完整模型及失败](results.json) · [成本与持仓指标](account_summary.csv) · [行情阶段](stage_attribution.csv) · '
        '[因子及分组](factor_summary.csv) · [原UNKNOWN映射](prior_unknown_map.csv) · [公开证据/缺口](source_review.json) · [完成审计](completion_audit.json) · '
        '[核验](diagnostic_verification.json) · [统计风险](selection_risk.json) · [生命周期](lifecycle.json)','']
    (HERE/'README.md').write_text('\n'.join(lines))
    files={}
    for r in rows:
        run=Path(r['run_dir'])
        for f in run.rglob('*'):
            if f.is_file() and (f.parent.name!='artifacts' or not f.name.startswith('ohlcv_')):files[str(f.relative_to(HERE))]=sha(f)
    for r in diagnostic:
        if r['result']['status']=='ok':
            for name in r['result']['files']:
                f=Path(r['result']['output_dir'])/name;files[str(f.relative_to(HERE))]=sha(f)
    for f,digest in source_bindings.items():assert sha(f)==digest and sha(HERE/'runtime/source_snapshot'/Path(f).relative_to(ROOT))==digest,f
    save(HERE/'native_artifact_seal.json',{'files':files,'source_snapshot':source_bindings,'stores':snapshots,
        'hypotheses':{str((HERE/'runtime'/name/'hypotheses.json').relative_to(HERE)):sha(HERE/'runtime'/name/'hypotheses.json') for name in e['stores']}})
    save(HERE/'completion.json',{'native_attempts':len(rows),'native_model_complete':e['native_execution_complete'],'native_failed':e['native_failed'],
        'actual_bench_rows':e['actual_bench_rows'],'conditional_pending_bonus_cases':len(conditional),
        'previous_strict_unknown_cases':40,'broker_delivery_confirmed':False,'factor_calls':280,'tests_passed':315,'tests_skipped':1,
        'independent_oos':False,'orders_submitted':0,'deployed':False})
    save(HERE/'evidence_seal.json',{'files':{str(f.relative_to(ROOT)):sha(f) for f in HERE.iterdir() if f.is_file() and f.name!='evidence_seal.json' and f.suffix!='.log'},
        'source_files':{str(f.relative_to(ROOT)):sha(f) for f in (HERE/'sources').iterdir() if f.is_file()}})


if __name__=='__main__':main()
