"""Static source-backed native NAV/drawdown figure; not a model simulation."""
from pathlib import Path
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from common import HERE,read,save,sha

rows=read(HERE/'verified_accounts.json'); figure=HERE/'figures'; figure.mkdir(exist_ok=True)
colors={'off':'#454b59','adx25':'#c07734','buffer':'#227a6e','benchmark':'#7588ad'}
names={'off':'Baseline','adx25':'ADX25 entry','buffer':'Rank buffer','benchmark':'2800 monthly'}
fig,axes=plt.subplots(2,2,figsize=(12,8),layout='constrained')
sources=[]
for i,window in enumerate(['full','replay']):
    for method in ['off','adx25','buffer','benchmark']:
        r=next(r for r in rows if r['window']==window and r['policy']==method and r['cost']=='standard' and r['tax']==0 and r['claim']=='gross')
        file=Path(r['run_dir'])/'artifacts/equity.csv';nav=pd.read_csv(file,index_col=0,parse_dates=True).equity/100000
        series=pd.concat([pd.Series([1.],index=[nav.index[0]-pd.Timedelta(days=1)]),nav])
        axes[i,0].plot(series.index,series,color=colors[method],label=names[method],lw=1.5)
        dd=series/series.cummax()-1;axes[i,1].plot(dd.index,dd*100,color=colors[method],lw=1.2)
        sources.append({'window':window,'policy':method,'source':str(file),'source_sha256':sha(file),'initial_capital':100000,'tax':0,'cost':'standard'})
    axes[i,0].set_title(('2021-2026 full history' if window=='full' else '2024-2026 observed replay')+' | native NAV')
    axes[i,1].set_title('Drawdown from initial capital and running peak')
    axes[i,0].set_ylabel('Wealth / initial capital');axes[i,1].set_ylabel('Drawdown (%)')
    for ax in axes[i]:
        ax.grid(alpha=.2);ax.spines[['top','right']].set_visible(False)
        locator=mdates.YearLocator() if window=='full' else mdates.MonthLocator(bymonth=[1,7])
        ax.xaxis.set_major_locator(locator); ax.xaxis.set_major_formatter(mdates.ConciseDateFormatter(locator))
        ax.set_xlim(series.index[0],series.index[-1])
axes[0,0].legend(ncol=2,fontsize=9,loc='upper left')
fig.suptitle('Causal HK dividend contract: historical results, independent validation absent',fontsize=13)
fig.savefig(figure/'native_hk_nav.png',dpi=180);fig.savefig(figure/'native_hk_nav.svg')
save(figure/'sources.json',{'sources':sources,'net_account_evidence':True,'replay_is_not_independent_OOS':True,'holding_labels_and_fractional_features_not_plotted_as_accounts':True})
