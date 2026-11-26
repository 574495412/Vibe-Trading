"""Plot native account NAV from immutable actual output files."""
from pathlib import Path
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from common import HERE,read,save,sha
p=read(HERE/'protocol.json');allrows=read(HERE/'verified_accounts.json')+p['corrected_parent_accounts'];out=HERE/'figures';out.mkdir(exist_ok=False)
fig,axes=plt.subplots(1,2,figsize=(12,4.4),layout='constrained');sources=[]
for ax,window in zip(axes,['full','replay']):
 for method,color,label in [('off','#525761','Baseline'),('combined','#267b72','ADX25 + rank buffer'),('benchmark','#899ab6','2800 monthly')]:
  r=next(r for r in allrows if r['window']==window and r['policy']==method and r['cost']=='standard' and r['tax']==0 and r['claim']=='gross')
  f=Path(r['run_dir'])/'artifacts/equity.csv';nav=pd.read_csv(f,index_col=0,parse_dates=True).equity/100000
  nav=pd.concat([pd.Series([1.],index=[nav.index[0]-pd.Timedelta(days=1)]),nav]);ax.plot(nav.index,nav,color=color,label=label,lw=1.6)
  sources.append({'window':window,'policy':method,'path':str(f),'sha256':sha(f)})
 ax.set_title('2021-2026 full history' if window=='full' else '2024-2026 observed replay');ax.set_ylabel('Wealth / initial capital');ax.grid(alpha=.2);ax.spines[['top','right']].set_visible(False)
 loc=mdates.YearLocator() if window=='full' else mdates.MonthLocator(bymonth=[1,7]);ax.xaxis.set_major_locator(loc);ax.xaxis.set_major_formatter(mdates.ConciseDateFormatter(loc));ax.set_xlim(nav.index[0],nav.index[-1])
axes[0].legend(fontsize=9,loc='upper left');fig.suptitle('Net native HK accounts | standard cost, zero-tax scenario | joint win gates rejected',fontsize=12)
fig.savefig(out/'native_composition_nav.png',dpi=180);fig.savefig(out/'native_composition_nav.svg')
save(out/'sources.json',{'sources':sources,'no_independent_OOS':True,'US_new_runs':0,'feature_and_group_returns_not_plotted_as_account_NAV':True})
