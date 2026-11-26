"""Native allocation arithmetic from OLMAR's published moving-average update.

Independent implementation of the formula,not an upstream account engine.
The caller owns source times,legal price units,holdings and execution costs.
"""
import numpy as np
import pandas as pd


def simplex_weights(values):
    """Euclidean projection onto long-only unit simplex;translation stable."""
    y=np.asarray(values,dtype=float)
    if y.ndim!=1 or not len(y)or not np.isfinite(y).all():
        raise ValueError('Finite nonempty allocation vector required')
    # A common translation leaves this projection unchanged. Centering avoids
    # losing the unit mass while subtracting a very large raw OLMAR update.
    shifted=y-y.max()
    if not np.isfinite(shifted).all():raise ValueError('Unrepresentable allocation spread')
    ordered=np.sort(shifted)[::-1];partial=np.cumsum(ordered)-1.
    support=ordered-partial/np.arange(1,len(y)+1)>0
    rho=np.flatnonzero(support)[-1];threshold=partial[rho]/(rho+1)
    weights=np.maximum(shifted-threshold,0.)
    if not np.isfinite(weights).all()or abs(weights.sum()-1.)>1e-10:
        raise ValueError('Simplex projection mass certificate failed')
    active=weights>0;gradient=weights-shifted+threshold
    error=max(float(np.abs(gradient[active]).max()),
        float(max(0.,-gradient[~active].min()))if (~active).any()else 0.)
    if error>1e-10:raise ValueError('Simplex projection optimality certificate failed')
    return weights


def moving_average_reversion(prices,reference_weights,*,epsilon=10.):
    """Mature SMA OLMAR update and simplex projection,with diagnostics.

Use only a fully admitted completed-price window. This implements the mature
SMA branch,not EMA or upstream missing-fill/initial raw-price branches. The
upstream held_b API permits actual funded reference weights at a live step;
the current native integration discloses its selected-stock/open-state mapping.
"""
    if(not isinstance(prices,pd.DataFrame)or len(prices)<2 or prices.shape[1]<1
       or not prices.index.is_unique or not prices.index.is_monotonic_increasing
       or not prices.columns.is_unique):raise ValueError('Ordered complete price window required')
    if(not isinstance(reference_weights,pd.Series)or not reference_weights.index.is_unique
       or set(reference_weights.index)!=set(prices.columns)):
        raise ValueError('Exact reference-weight labels required')
    if(isinstance(epsilon,(bool,np.bool_))or not isinstance(epsilon,(int,float,np.integer,np.floating))
       or not np.isfinite(epsilon)or epsilon<1):raise ValueError('Finite epsilon at least one required')
    a=prices.to_numpy(dtype=float);b=reference_weights.reindex(prices.columns).to_numpy(dtype=float)
    if not np.isfinite(a).all()or (a<=0).any():raise ValueError('Finite positive price observations required')
    if not np.isfinite(b).all()or (b<0).any()or abs(b.sum()-1)>1e-10:
        raise ValueError('Long-only unit-mass reference weights required')
    predicted=prices.astype(float).mean().to_numpy()/a[-1]
    centered=predicted-predicted.mean();denominator=float(centered@centered)
    step=max(0.,float(epsilon-b@predicted)/denominator)if denominator!=0 else 0.
    raw=b+step*centered
    if not np.isfinite(raw).all():raise ValueError('Unrepresentable OLMAR update')
    weights=simplex_weights(raw)
    diagnostic=dict(method='OLMAR mature SMA',epsilon=float(epsilon),window_prices=len(prices),
        step_size=step,prediction_dispersion=denominator,active_assets=int((weights>0).sum()),
        projected_predicted_relative=float(weights@predicted),
        epsilon_constraint_after_projection_met=bool(weights@predicted>=epsilon),
        expected_relative_is_not_account_profit=True)
    return pd.Series(weights,index=prices.columns,name='weight'),diagnostic


def passive_aggressive_reversion(relatives, reference_weights, *, epsilon=.5):
    """Pinned mature PAMR variant0, including its source100000 step cap.

    Price ratios and actual funded reference weights have explicit source clocks.
    Projection need not satisfy the epsilon constraint. This is an allocation
    update, not a return predictor or an account engine.
    """
    if (not isinstance(relatives, pd.Series) or relatives.empty or not relatives.index.is_unique
            or not isinstance(reference_weights, pd.Series) or not reference_weights.index.is_unique
            or set(reference_weights.index) != set(relatives.index)):
        raise ValueError('Exact nonempty relative/reference asset labels required')
    if (isinstance(epsilon, (bool, np.bool_))
            or not isinstance(epsilon, (int, float, np.integer, np.floating))
            or not np.isfinite(epsilon) or epsilon < 0):
        raise ValueError('Finite nonnegative source epsilon required')
    x = relatives.to_numpy(dtype=float)
    b = reference_weights.reindex(relatives.index).to_numpy(dtype=float)
    if not np.isfinite(x).all() or (x <= 0).any():
        raise ValueError('Finite positive observed price relatives required')
    if not np.isfinite(b).all() or (b < 0).any() or abs(b.sum() - 1.) > 1e-10:
        raise ValueError('Long-only unit-mass reference weights required')
    centered = x - x.mean()
    denominator = float(np.linalg.norm(centered) ** 2)
    loss = max(0., float(b @ x) - float(epsilon))
    if not np.isfinite(centered).all() or not np.isfinite(denominator) or not np.isfinite(loss):
        raise ValueError('Unrepresentable PAMR update statistics')
    # In mature NumPy source zero dispersion gives inf/nan before min(100000,
    # lam); either case selects the cap and a zero update direction. Avoid the
    # warning explicitly without changing the resulting mathematical weights.
    step = min(100000., loss / denominator) if denominator else 100000.
    raw = b - step * centered
    if not np.isfinite(raw).all():
        raise ValueError('Unrepresentable PAMR weight update')
    weights = simplex_weights(raw)
    diagnostic = dict(method='PAMR mature variant0', epsilon=float(epsilon),
        source_step_cap=100000., step_size=step, loss=loss,
        relative_dispersion=denominator, active_assets=int((weights > 0).sum()),
        projected_observed_relative=float(weights @ x),
        epsilon_constraint_after_projection_met=bool(weights @ x <= epsilon),
        observed_relative_is_not_future_account_profit=True)
    return pd.Series(weights, index=relatives.index, name='weight'), diagnostic


def exponentiated_gradient(relatives, reference_weights, *, eta=.05):
    """Mature EG update with log normalization and zero-mass absorption."""
    if (not isinstance(relatives, pd.Series) or relatives.empty or not relatives.index.is_unique
            or not isinstance(reference_weights, pd.Series) or not reference_weights.index.is_unique
            or set(reference_weights.index) != set(relatives.index)):
        raise ValueError('Exact nonempty relative/reference asset labels required')
    if (isinstance(eta, (bool, np.bool_)) or not isinstance(eta, (int, float, np.integer, np.floating))
            or not np.isfinite(eta) or eta < 0):
        raise ValueError('Finite nonnegative source learning rate required')
    x = relatives.to_numpy(dtype=float)
    b = reference_weights.reindex(relatives.index).to_numpy(dtype=float)
    if not np.isfinite(x).all() or (x <= 0).any():
        raise ValueError('Finite positive observed price relatives required')
    if not np.isfinite(b).all() or (b < 0).any() or abs(b.sum() - 1.) > 1e-10:
        raise ValueError('Long-only unit-mass reference weights required')
    gross = float(b @ x)
    if not np.isfinite(gross) or gross <= 0:
        raise ValueError('Positive representable weighted relative required')
    with np.errstate(over='ignore', invalid='ignore'):
        exponent = float(eta) * x / gross
    if not np.isfinite(exponent).all():
        raise ValueError('Unrepresentable EG exponent')
    active = b > 0
    log_weight = np.log(b[active]) + exponent[active]
    if not np.isfinite(log_weight).all():
        raise ValueError('Unrepresentable EG log-weight')
    scaled = np.exp(log_weight - log_weight.max())
    weights = np.zeros(len(b), dtype=float)
    weights[active] = scaled / scaled.sum()
    if not np.isfinite(weights).all() or abs(weights.sum() - 1.) > 1e-10:
        raise ValueError('EG unit-mass normalization failed')
    diagnostic = dict(method='EG mature multiplicative update', eta=float(eta),
        reference_observed_relative=gross, updated_observed_relative=float(weights @ x),
        active_assets=int((weights > 0).sum()), zero_reference_assets=int((b == 0).sum()),
        zero_reference_absorbed=bool((weights[b == 0] == 0).all()),
        observed_relative_is_not_future_account_profit=True)
    return pd.Series(weights, index=relatives.index, name='weight'), diagnostic
