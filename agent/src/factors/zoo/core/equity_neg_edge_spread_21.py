"""Local low-friction characteristic using the author EDGE estimator."""
import numpy as np

__alpha_meta__={
    'id':'core_equity_neg_edge_spread_21','nickname':'Negative EDGE21 effective spread',
    'theme':['liquidity','microstructure'],'formula_latex':r'-EDGE(O,H,L,C)_{21}',
    'columns_required':['close'],'extras_required':['estimated_edge_spread_21'],
    'universe':['equity_us'],'frequency':['1M'],'min_warmup_bars':0,'decay_horizon':21,'stage':'research',
    'notes':'Native edge_spread_inputs requires21 complete XNYS sessions with valid same-basis OHLC;known event-crossing windows unknown. '
            'Author eguidotti/bidask2.1.0 EDGE kernel,sign=False. Negative direction is a local low-friction hypothesis,not an author return strategy. '
            'Estimated RMS effective spread is not an observed quote or replacement for native fees/slippage;sampling uncertainty remains.'
}

def compute(panel):
    value=panel['estimated_edge_spread_21']
    valid=np.isfinite(value)&value.ge(0)&np.isfinite(panel['close'])&panel['close'].gt(0)
    return (-value).where(valid)
