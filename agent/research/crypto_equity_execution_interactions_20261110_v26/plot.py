"""Display the complete fixed mechanism family from actual native accounts."""
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from common import HERE,read,save,sha
rows=read(HERE/'family_accounts.json');out=HERE/'figures';out.mkdir(exist_ok=False)
styles={'off':('Baseline','#47515b'),'adx25':('ADX25','#c68730'),'buffer':('Buffer','#318885'),'combined':('ADX + buffer','#775da5'),'feasible':('Feasible','#5183b3'),'feasible_buffer':('Feasible + buffer','#ac565c'),'adx_feasible':('ADX + feasible','#9a7b2f'),'adx_feasible_buffer':('All three','#2b583c')}
fig,axes=plt.subplots(1,2,figsize=(12.6,5.2),layout='constrained');sources=[]
for ax,window in zip(axes,['full','replay']):
 base=next(r for r in rows if r['window']==window and r['policy']=='off' and r['cost']=='standard' and r['tax']==0)
 bx,by=base['calendar_cagr']*100,base['campaign_audit']['stats']['net_campaign_win_rate']*100
 ax.axvline(bx,color='#777',ls='--',lw=.8);ax.axhline(by,color='#777',ls='--',lw=.8)
 for method,(label,color) in styles.items():
  r=next(r for r in rows if r['window']==window and r['policy']==method and r['cost']=='standard' and r['tax']==0)
  x,y=r['calendar_cagr']*100,r['campaign_audit']['stats']['net_campaign_win_rate']*100;n=r['campaign_audit']['stats']['closed_campaign_count']
  ax.scatter(x,y,s=60,c=color,zorder=3)
  offset=(6,8);ha='left'
  if window=='full' and method=='feasible_buffer':offset=(5,-27)
  if window=='replay' and method=='adx_feasible_buffer':offset=(-4,-28);ha='right'
  ax.annotate(f'{label}\nn={n}',(x,y),xytext=offset,ha=ha,textcoords='offset points',fontsize=7.7,color=color)
  source=Path(r['run_dir'])/'artifacts/metrics.csv';sources.append({'window':window,'policy':method,'native_run_dir':r['run_dir'],'native_metrics_sha256':sha(source),'calendar_cagr':r['calendar_cagr'],'campaign_win':y/100,'closed_campaigns':n})
 ax.set_xlim((8,16) if window=='full' else (14,28));ax.set_ylim((30,100) if window=='full' else (40,106))
 ax.fill_between([bx,ax.get_xlim()[1]],by,ax.get_ylim()[1],color='#3d9b75',alpha=.07,zorder=0)
 ax.text(.98,.98,'Joint improvement region',ha='right',va='top',transform=ax.transAxes,color='#47816c',fontsize=8)
 ax.set_xlabel('Calendar CAGR (%)');ax.set_ylabel('Net trading campaign win (%)');ax.grid(alpha=.15);ax.spines[['top','right']].set_visible(False);ax.set_title('2021-2026 full history' if window=='full' else '2024-2026 observed replay')
fig.suptitle('All fixed ADX / lot-feasibility / rank-buffer cells | standard cost, zero-tax scenario',fontsize=12)
fig.supxlabel('n = completed price-P&L campaigns. Dividend cash is in NAV, outside trading win. No fitted switch; not independent OOS.',fontsize=8)
fig.savefig(out/'native_full_family_tradeoffs.png',dpi=180);fig.savefig(out/'native_full_family_tradeoffs.svg')
save(out/'sources.json',{'sources':sources,'core_policies':8,'benchmark_omitted_for_core_tradeoff_plot':True,'no_fitted_state_switch_or_new_strategy_from_plot':True,'not_independent_validation':True})
