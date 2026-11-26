"""Generic completed feature-window relative return; admission is caller-owned."""
import numpy as np

__alpha_meta__={
    'id':'core_completed_window_excess_return','nickname':'Completed-window market-relative response',
    'theme':['momentum'],'formula_latex':r'P_{i,end}/P_{i,start}-P_{b,end}/P_{b,start}',
    'columns_required':['close'],'extras_required':['window_stock_start','window_benchmark_start','window_benchmark_end'],
    'universe':['equity_us'],'frequency':['1M'],'min_warmup_bars':0,'decay_horizon':21,'stage':'research',
    'notes':'Generic statistic reusing the filing-response ratio difference,not a new mathematical alpha. Native macro_response_windows supplies completed post-availability endpoints and strict price completeness;price-only controls may use the same statistic with separately declared windows. All prices within each stock window must share economic units. Common market subtraction is not beta neutrality. Publication clocks,window expiry,novelty and account evidence remain separate.'
}

def compute(panel):
    frames={name:panel[name].where(np.isfinite(panel[name])&panel[name].gt(0)) for name in ['close','window_stock_start','window_benchmark_start','window_benchmark_end']}
    return frames['close']/frames['window_stock_start']-frames['window_benchmark_end']/frames['window_benchmark_start']
