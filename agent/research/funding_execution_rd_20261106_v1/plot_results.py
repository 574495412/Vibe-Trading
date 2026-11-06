"""Standalone paired-return figure from sealed numerical summaries."""
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import TwoSlopeNorm
import numpy as np

HERE=Path(__file__).resolve().parent
data=json.loads((HERE/'results_summary.json').read_text())
modes=['tracking_rounding','instant_sales_cf','reissue_day_cf','zero_cost_cf','instant_distributions_cf']
names=['EQ','EQ_M12','M12_common','SPY','quality_momentum']
labels=['Integer tracking rule (candidate)','Instant sale cash (CF)','Reissue unfilled DAY (CF)','Zero fees + slippage (CF)','Instant distribution cash (CF)']
lookup={(r['mode'],r['strategy'],r['cost'],r['assumption_case']):r for r in data['paired_deltas']}
matrices=[np.array([[100*lookup[m,n,c,'standard']['metric_deltas']['cagr'] for n in names] for m in modes]) for c in ['standard','stress']]
limit=max(abs(x).max() for x in matrices)
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10})
fig,axes=plt.subplots(1,2,figsize=(12.4,5.2),layout='constrained')
for ax,values,title in zip(axes,matrices,['Standard costs','Double costs']):
    im=ax.imshow(values,cmap='RdBu',norm=TwoSlopeNorm(vmin=-limit,vcenter=0,vmax=limit),aspect='auto')
    ax.set_xticks(range(5),['EQ','EQ/M12','M12','SPY','QUAL/MTUM'],rotation=25,ha='right')
    ax.set_yticks(range(5),labels if ax is axes[0] else ['']*5)
    ax.set_title(title,fontweight='bold',pad=12)
    ax.tick_params(length=0)
    for (i,j),v in np.ndenumerate(values):
        ax.text(j,i,f'{v:+.2f}',ha='center',va='center',color='white' if abs(v)>limit*.65 else '#17212b',fontweight='bold')
    for spine in ax.spines.values():spine.set_visible(False)
fig.colorbar(im,ax=axes,shrink=.8,label='Net CAGR change vs own baseline (percentage points)')
fig.suptitle('Target rounding did not produce a consistent factor return gain\n2023-01-03 to 2026-09-30 | $10,000 | fixed-cash claims retained',fontsize=13,fontweight='bold')
fig.supxlabel('CF = counterfactual diagnostic, not a tradable candidate. Single-mode deltas must not be added.\nFull-common equal-weight control is incomplete and omitted; already-seen history.',fontsize=9)
fig.savefig(HERE/'paired_return_changes.png',dpi=170,bbox_inches='tight')
print(HERE/'paired_return_changes.png')
