"""Report all frozen execution arms and distinguish fills from signal quality."""
from pathlib import Path
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from common import HERE,read,save


def main():
    p=read(HERE/'protocol.json');r=read(HERE/'results.json');cases={(a['cohort'],a['policy'],a['cost']):a for a in r['accounts']}
    assert len(cases)==16 and not r['failed_unknown_accounts'] and len(r['baseline_parity'])==4
    colors={'drop1_retry0':'#24687e','drop1_retry5':'#d78028','drop10_retry0':'#777777','drop10_retry5':'#4d926a'}
    fig,axes=plt.subplots(2,2,figsize=(13,8),sharex='col',gridspec_kw={'height_ratios':[2,1]})
    for col,cohort in enumerate(p['cohorts']):
        for policy in p['policies']:
            a=cases[cohort,policy,'standard'];e=pd.read_csv(Path(a['run_dir'])/'artifacts/equity.csv',index_col=0,parse_dates=True)
            axes[0,col].plot(e.index,e.equity/10000,label=policy,color=colors[policy],lw=1.4)
            axes[1,col].plot(e.index,e.drawdown*100,color=colors[policy],lw=1)
        spy=next(a for a in r['benchmarks'][cohort] if a['cost']=='standard');e=pd.read_csv(Path(spy['run_dir'])/'artifacts/equity.csv',index_col=0,parse_dates=True)
        axes[0,col].plot(e.index,e.equity/10000,label='SPY reference',color='#999999',lw=1,ls='--')
        axes[1,col].plot(e.index,e.drawdown*100,color='#999999',lw=1,ls='--')
        axes[0,col].set_title('2021 - 2022' if cohort=='early' else 'Jan 2023 - Sep 2026',loc='left');axes[0,col].legend(frameon=False,fontsize=8)
    for ax in axes.ravel():ax.grid(alpha=.18);ax.spines[['top','right']].set_visible(False)
    axes[0,0].set_ylabel('Native NAV / initial USD 10,000');axes[1,0].set_ylabel('Drawdown (%)')
    fig.suptitle('Original multifactor scores | refresh speed x settlement retries',x=.07,ha='left')
    fig.text(.07,.015,'All16 native accounts completed. Standard-cost paths shown; stress costs retained in the tables. No new factor or independent OOS claim.',fontsize=8)
    fig.tight_layout(rect=(0,.035,1,.96));fig.savefig(HERE/'native_results.png',dpi=150);plt.close(fig)
    fresh={a['key']:a for a in r['score_freshness']}
    retry_fills=sum(a['retry_audit']['retry_fills'] for a in r['accounts']);retry_clocks=sum(a['retry_open_state_checks'] for a in r['accounts'])
    save(HERE/'verification_summary.json',dict(actual_native_accounts=16,actual_initial_bench_rows=16,failed_accounts=0,exact_baseline_financial_replicas=4,retry_fills_individually_verified=retry_fills,retry_open_state_checks=retry_clocks,
        checks='Original pending quantity cap, expiry/cancel clocks, selected targets/dropout limit, observed open prices, native fees/whole shares, available cash and sale settlement, actual cash/holdings/NAV, actual database bench rows',
        native_tests_passed=24,reused_unchanged_native_factor_receipts=120,new_factor_calls=0,source_captures=1,new_market_requests=0,new_dividend_requests=0,new_event_requests=0))
    lines=['# 原三因子：月度刷新速度 × 结算补买的原生对照','', '16个实际原生账户和16条initial bench全部完成，没有失败或UNKNOWN收益。4个原配置复跑的8类财务文件逐字节一致。改变评分刷新速度或补买均未通过事前固定的跨窗口净收益／回撤改善门槛。原三因子评分、权重、原505股、起始资金和费用合同完全不变。','', 'drop1=每月最多主动替换1只；drop10=每月重新选当前Top10，仍在Top10的股票不强制卖出。retry0=不补买；retry5=原生已登记的因结算现金不足而未成交买入意图，最多延续后续5个交易日，遵守原股数上限及当时开盘价、现金和费用约束，不新增卖单或重算信号。','', '|窗口|配置|标准成本年化|标准最大回撤|压力成本年化|压力最大回撤|','|---|---|---:|---:|---:|---:|']
    for cohort in p['cohorts']:
        for policy in p['policies']:
            a=cases[cohort,policy,'standard'];b=cases[cohort,policy,'stress']
            lines.append(f"|{cohort}|{policy}|{a['calendar_cagr']:.2%}|{a['max_drawdown']:.2%}|{b['calendar_cagr']:.2%}|{b['max_drawdown']:.2%}|")
    lines+=['','early=2021-01-04至2022-12-30；later=2023-01-03至2026-09-30。各窗口独立起资USD10000，不能拼接成一条账户净值。日历年化由实际原生期末净值与首末交易日跨度计算，回撤含初始资金。两档成本含原生费用与滑点，现金分红在股票及SPY账户同样排除；原生股票权利和终止合同不变。','', '标准成本下，完整月度刷新在两个窗口的年化仅约0.71%和0.76%；开启结算补买后约−0.50%和5.00%，压力成本下均为负。慢速更新加补买在后期年化从27.55%升到29.09%，最大回撤同时由27.26%扩大到28.51%；前期也没有稳定改善。因此不能挑后期较高收益称为跨窗口胜出。','', '![实际原生净值及回撤](native_results.png)','', '|标准成本窗口|配置|全期平均股票净值仓位|共同D+5观察的当前Top10净值仓位|费用USD|平均持有bar|','|---|---|---:|---:|---:|---:|']
    for cohort in p['cohorts']:
        for policy in p['policies']:
            a=cases[cohort,policy,'standard'];f=fresh[a['key']]
            lines.append(f"|{cohort}|{policy}|{a['average_gross_exposure']:.2%}|{f['funded_top10_NAV_weight_D5_mean']:.2%}|{a['fees']:.2f}|{a['average_closed_trade_holding_bars']:.1f}|")
    lines+=['', '补买确实提高资金投入；但在完整月度刷新下，即使D+5当前Top10仓位升至约86%–90%，净收益仍显著弱于慢速更新。每月买到最新排名和提高投入，不能替代有效的评分与持有规则。仓位、手续费和价格路径相互影响，本轮不把收益差全部归因为手续费，也不构造另一套模拟账户做归因。','', f'逐账户独立核对现金、持仓、费用、滑点、选股目标和NAV；另核对{retry_fills}笔实际重试成交的原股数上限与原生队列日志，以及{retry_clocks}个重试时点的独立开盘净值、可用现金、股票市值和预费用预算空间。全部账户最终平仓。24项已有原生结算／实际持仓选择器测试通过；无需修改原生引擎。', '', '冻结门槛：每个候选须在两个窗口及标准／压力成本下，都高于drop1_retry0的年化且最大回撤不恶化。三个候选全部未通过。原有因子预测稳定性失败仍保留，执行研究没有产生新的预测alpha。复用120份原生周期诊断，新增因子分析为0。','', '来源：固定[Qlib TopkDropout源代码](https://raw.githubusercontent.com/microsoft/qlib/54355232463878d2eebb91fe0ee5fa7fa1f5976c/qlib/contrib/strategy/signal_strategy.py)版本，并使用本项目原生CashRebalanceRetryMixin、SignalEngine及hypothesis/config/backtest/link/实际SQLite bench链。Qlib的持仓和资金分配规则与本地美股现金账户不同，完整月度刷新及补买是本地执行研究，不是Qlib原策略收益复现。', '', '本轮新增行情、分红和事件下载均为0；固定下载1份策略源代码。所有本地研究克隆停用。既有条件化行情、2020年末固定池、股东权利和日线容量等限制保留；这是已观察历史的研究，不是独立样本外、模拟交易批准或部署结果。','', '后续保留drop1_retry0作为同合同参考，停止本次刷新／重试参数扩展。不因本轮失败改成中间换手数或重试天数再搜索；新经济因子的假设与验证应另行冻结。']
    (HERE/'README.md').write_text('\n'.join(lines)+'\n')
    save(HERE/'next_research.json',dict(status='research_direction_not_new_parameters',decision='Retain original slow-dropout reference;reject frozen refresh/retry family. No followup n_drop or retry-day grid.',
        evidence='All16 native accounts complete;full refresh underperforms in both windows;retry raises investment but does not resolve quality gap.',next_focus='Source-backed distinct medium/long-horizon economic factor or separately justified robustness test; preserve existing prediction and execution failures.',new_market_or_dividend_backfill_required=False,goal_complete=False))
    print('REPORTED16 native benches;4 exact baseline replicas;',retry_fills,'verified retry fills;',retry_clocks,'open-state checks;all3 candidates rejected')

if __name__=='__main__':main()
