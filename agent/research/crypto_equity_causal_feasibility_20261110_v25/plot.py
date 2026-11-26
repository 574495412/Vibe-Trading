"""Show native account return/win tradeoffs; no fitted frontier or simulated account."""
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from common import HERE,read,save,sha
p=read(HERE/'protocol.json');rows=read(HERE/'verified_accounts.json')+p['corrected_parent_accounts'];out=HERE/'figures';out.mkdir(exist_ok=False)
styles={'off':('Baseline','#47515b'),'adx25':('ADX25','#c68730'),'buffer':('Buffer','#318885'),'combined':('ADX + buffer','#775da5'),'feasible':('Feasible','#5183b3'),'feasible_buffer':('Feasible + buffer','#ac565c')}
fig,axes=plt.subplots(1,2,figsize=(12,5),layout='constrained');sources=[]
for ax,window in zip(axes,['full','replay']):
 base=next(r for r in rows if r['window']==window and r['policy']=='off' and r['cost']=='standard' and r['tax']==0 and r['claim']=='gross')
 bx,by=base['calendar_cagr']*100,base['campaign_audit']['stats']['net_campaign_win_rate']*100
 ax.axvline(bx,color='#777',lw=.8,ls='--');ax.axhline(by,color='#777',lw=.8,ls='--')
 for method,(label,color) in styles.items():
  r=next(r for r in rows if r['window']==window and r['policy']==method and r['cost']=='standard' and r['tax']==0 and r['claim']=='gross')
  x,y=r['calendar_cagr']*100,r['campaign_audit']['stats']['net_campaign_win_rate']*100;n=r['campaign_audit']['stats']['closed_campaign_count']
  ax.scatter(x,y,s=65,c=color,label=label,zorder=3)
  ax.annotate(f'{label}\nn={n}',(x,y),xytext=(5,7),textcoords='offset points',fontsize=8,color=color)
  file=Path(r['run_dir'])/'artifacts/metrics.csv';sources.append({'window':window,'policy':method,'native_run_dir':r['run_dir'],'metrics_sha256':sha(file),'CAGR':r['calendar_cagr'],'campaign_win':y/100,'closed_campaigns':n})
 ax.set_xlim((8,15) if window=='full' else (14,26));ax.set_ylim((30,100) if window=='full' else (40,103))
 xmax=ax.get_xlim()[1]; ymax=ax.get_ylim()[1];ax.fill_between([bx,xmax],by,ymax,color='#3d9b75',alpha=.07,zorder=0)
 ax.text(.98,.98,'Joint improvement region',ha='right',va='top',transform=ax.transAxes,color='#47816c',fontsize=8)
 ax.set_xlabel('Calendar CAGR (%)');ax.set_ylabel('Net trading campaign win (%)');ax.grid(alpha=.15);ax.spines[['top','right']].set_visible(False)
 ax.set_title('2021-2026 full history' if window=='full' else '2024-2026 observed replay')
fig.suptitle('Corrected native HK accounts | standard cost, zero-tax scenario',fontsize=13)
fig.supxlabel('n = completed trading campaigns; dividend cash is in NAV, outside trading win. Not independent OOS.',fontsize=9)
fig.savefig(out/'native_return_win_tradeoffs.png',dpi=180);fig.savefig(out/'native_return_win_tradeoffs.svg')
save(out/'sources.json',{'sources':sources,'benchmark_omitted_to_focus_on_core_policy_tradeoffs':True,'no_fitted_frontier_or_switching_strategy':True,'positive_month_win_not_substituted_for_campaign_win':True})
