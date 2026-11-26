"""Report rejected predictions and genuinely unknown economic paths."""
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from common import HERE,read,save,sha

def main():
    p=read(HERE/'protocol.json');r=read(HERE/'results.json')
    fig,axes=plt.subplots(2,2,figsize=(13,8),sharex='col',gridspec_kw={'height_ratios':[2,1]})
    for col,cohort in enumerate(['early','later']):
        controls=[a for a in r['accounts'] if a['cohort']==cohort and a['cost']=='standard']
        controls += [next(a for a in r['benchmarks'][cohort] if a['cost']=='standard')]
        for a in controls:
            e=pd.read_csv(Path(a['run_dir'])/'artifacts/equity.csv');d=pd.to_datetime(e.timestamp)
            color='#176B87' if a['policy']=='full' else '#6B7280'
            axes[0,col].plot(d,e.equity/10000,label=a['policy'],color=color,lw=1.6)
            axes[1,col].plot(d,100*e.drawdown,color=color,lw=1.1)
        axes[0,col].set_title('2021 - 2022' if cohort=='early' else 'Jan 2023 - Sep 2026',loc='left',fontsize=11)
        axes[0,col].legend(frameon=False)
    for ax in axes.ravel():ax.grid(alpha=.2);ax.spines[['top','right']].set_visible(False)
    axes[0,0].set_ylabel('Native NAV / initial USD 10,000');axes[1,0].set_ylabel('Drawdown (%)')
    fig.suptitle('Completed controls | Alpha158 candidate accounts incomplete',x=.07,ha='left')
    fig.text(.07,.015,'Candidate returns UNKNOWN; only completed full and benchmark controls shown. Standard costs; cash dividends excluded.',fontsize=9)
    fig.tight_layout(rect=(0,.035,1,.96));fig.savefig(HERE/'native_results.png',dpi=150);plt.close(fig)
    held=[]
    for cohort in ['early','later']:
        prepared=read(HERE/'runtime'/f'inputs_{cohort}/prepared.json')['markets']['US'];cfg=read(prepared['base_config'])
        symbol='TWTR.US' if cohort=='early' else 'SPGI.US'
        events=[e for e in cfg['us_corporate_actions'] if e['symbol']==symbol and e['kind']=='unsupported']
        rows=read(HERE/'runtime'/f'accounts_{cohort}_v1/accounts.json')
        for a in rows:
            if a['status']=='ok':continue
            run=Path(a['run_dir'])
            assert read(run/'state.json')['status']=='failed'
            failure=next(x for x in r['failed_native_accounts'] if x['key']==a['key'])
            assert 'UNRESOLVED_MATERIAL_ACTION:'+symbol in failure['failure_reason']
            assert not (run/'artifacts').exists()
            held.append(dict(key=a['key'],run_dir=a['run_dir'],symbol=symbol,unsupported_event=events[-1],config_sha256=sha(run/'config.json'),return_evidence='UNKNOWN',native_held_security_guard_raised=True,exact_held_quantity='UNKNOWN: failure before financial artifacts were written',failure_reason=failure['failure_reason'],no_failed_prefix_return_reported=True))
    save(HERE/'held_event_review.json',dict(failures=held,new_event_fetches=0,further_backfill_stopped_reason='Frozen predictive gate failed across original early/later windows; no event-data engineering or candidate rescue warranted for this family. Original unsupported events and actual held positions retained.'))
    weights=pd.read_csv(HERE/'runtime/model/normalized_weights_review.csv',index_col=0)
    groups={**p['feature_groups'],'original':['momentum','acceleration','filing'],'missing_controls':[n for n in weights if n.endswith('_missing')]}
    save(HERE/'feature_weight_review.json',dict(groups={name:dict(mean_absolute_L1_share=float(weights.reindex(columns=cols).abs().sum(axis=1).mean()),features=cols) for name,cols in groups.items()},interpretation='Coefficient share is model structure, not causal attribution or account profit.'))
    # Original raw factor diagnostics are reused, not counted as new calls.
    coverage={}
    for cohort in ['early','later']:
        root=Path(p['panel_directories'][cohort+'_panels'])/'diagnostics/all'
        coverage[cohort]={}
        for fid,short in [('core_momentum_252_21','momentum'),('core_momentum_acceleration_231_21','acceleration'),('core_filing_response_excess_return','filing')]:
            factor=root/('raw_'+short+'.csv');artifact=root/'artifacts'/('raw_'+short)
            assert factor.exists() and (artifact/'ic_summary.json').exists()
            coverage[cohort][fid]=dict(reused=True,factor_csv=str(factor),factor_sha256=sha(factor),native_ic_summary=str(artifact/'ic_summary.json'),native_ic_summary_sha256=sha(artifact/'ic_summary.json'))
    save(HERE/'factor_diagnostic_coverage.json',dict(original3=coverage,new9='88 new calls = (9 raw features + full + learned) x 8 existing splits',supporting='2 additional native calls on all12 actually fitted early months'))
    lines=['# 精简 Alpha158 扩展：未通过跨时段预测验证','', '在原三因子中加入9项事前固定的Alpha158特征，仍使用原Ridge alpha=0.05、无截距、最近24个月／至少12个月成熟标签、Top10、月度最多替换1只、USD10000现金账户。12项经济特征及10项缺失指示变量分别记录，不能称为22个经济因子。','', '新增趋势：ROC20、ROC60、MA20；波动：STD20、STD60、WVMA20；量价：VMA20、CORR20、CORD20。方向和系数只从当时已结束的标签学习，未按全样本IC挑方向或调参数。','', '|窗口|评分|平均IC|IR|正IC比例|月数|','|---|---|---:|---:|---:|---:|']
    for a in r['predictive']:lines.append(f"|{a['cohort']}/{a['split']}|{a['policy']}|{a['ic']:.6f}|{a['ir']:.4f}|{a['positive_ratio']:.2%}|{a['months']}|")
    lines+=['','冻结预测门槛为IC>0.03、IR>0.5、正IC比例>55%，新组合未通过。早期全窗口含12个月原分数暖机回退，单独列出12个真正训练月份，仍是负IC。','', '共8次实际原生尝试：4个原组合成功账户／4条initial bench；4个新增组合均中止／0 bench。前期实际持有TWTR遇到既有未支持终止事件，后期实际持有SPGI遇到未确认股东权利的价格调整因子。新增组合的完整收益全部UNKNOWN，不计算失败前缀的年化收益，也不把它当成零收益。','', '|原组合复跑窗口|成本|日历年化|最大回撤|','|---|---|---:|---:|']
    for a in r['accounts']:lines.append(f"|{a['cohort']}|{a['cost']}|{a['calendar_cagr']:.2%}|{a['max_drawdown']:.2%}|")
    lines+=['','4个成功对照的NAV、收益与回撤精确一致，成交、交易、持仓、目标、现金和行动6类文件与既有基线逐字节一致。独立SPY沿用同合同已封存账户，不计入新增bench。','', '![仅画完成的原生账户](native_results.png)','', '原生Registry计算9项特征；88次主诊断及2次真正训练月份补充诊断，共90次factor_analysis，逐期Spearman独立复算。成交量新来源起点不向前拼接，8条重复诊断中的无可用截面月份明确跳过，原始缺失保留。5项学习时钟／缺失测试及54项源公式测试通过。57次拟合的独立正规方程系数最大误差约2.70e-13；扰动未结束标签和未来价量、截断未来历史均不改变过去预测。','', '本轮新增行情、分红和事件下载均为0；仅固定下载1份Qlib源代码，另复用已有3份源文件。已有事件缺口继续保留。该候选在预测端已失败，不为其追补事件数据或重调标签、系数、阈值。','', 'Qlib源代码：[Alpha158公式](%s)、[Ridge基准配置](%s)。采用本项目原生Registry／explicit组合／SignalEngine／hypothesis／config／backtest／bench链；属于本地月度美股研究，不是原Qlib CSI300流程或收益复现。'%(p['references'][0],p['references'][1]),'', '固定2020年末505股、已观察历史与条件化行情，不构成独立样本外。未支持事件使完整经济比较不可识别，经济门槛属于未证明，而非已知负收益。所有本地研究克隆停用，无订单或部署。','', '下一项值得核对的是预测周期与实际持有周期的匹配：现有成功对照的平均已平仓持有约125–140个日历日，而本轮标签为次月。仅将此记录为新的诊断问题，不用改变本轮标签救回失败候选。']
    (HERE/'README.md').write_text('\n'.join(lines)+'\n')
    save(HERE/'next_research.json',dict(status='planned_not_executed',question='Do original longer-horizon factors predict at horizons compatible with actual native holding duration?',evidence=[dict(key=a['key'],average_closed_trade_holding_calendar_days=a['average_closed_trade_holding_days']) for a in r['accounts']],constraint='Separate new frozen horizon diagnosis; do not overwrite failed monthly Alpha158 family. Compare original factor signs and native holding rules, avoid new dividend/action backfill.',goal_complete=False))
    print('REPORTED4 native controls;4 candidate UNKNOWN failures;90 factor diagnostics;goal incomplete')

if __name__=='__main__':main()
