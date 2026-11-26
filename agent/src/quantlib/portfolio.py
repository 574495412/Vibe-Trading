"""Portfolio allocation: HRP, inverse variance and long-only efficient frontier.

Implements Marcos López de Prado's (2016) Hierarchical Risk Parity algorithm:
  1. Tree clustering (hierarchical correlation distance clustering)
  2. Quasi-diagonalization (matrix sorting based on linkage dendrogram)
  3. Recursive bisection (allocating inverse variance weights across clustered tree partitions)
"""


import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import linkage

__all__ = [
    "correlation_distance",
    "inverse_variance_weights",
    "hierarchical_risk_parity",
    "quasi_diagonalize",
    "compounded_sample_moments",
    "long_only_frontier",
    "expanding_log_moments",
    "long_only_log_growth",
]


def correlation_distance(corr: pd.DataFrame | np.ndarray) -> np.ndarray:
    """Calculate distance matrix d_{i,j} = sqrt(0.5 * (1 - rho_{i,j})).

    Args:
        corr: Correlation matrix in [-1, 1] with ones on the diagonal.

    Returns:
        Square symmetric distance matrix with zero diagonal.
    """
    c = np.asarray(corr, dtype=float)
    if c.ndim != 2 or c.shape[0] != c.shape[1]:
        raise ValueError("Correlation matrix must be square 2-D")
    # Clip numerical epsilon
    c = np.clip(c, -1.0, 1.0)
    dist = np.sqrt(np.maximum(0.0, 0.5 * (1.0 - c)))
    np.fill_diagonal(dist, 0.0)
    return dist


def quasi_diagonalize(linkage_matrix: np.ndarray) -> list[int]:
    """Quasi-diagonalize the clusters: sort cluster indices by hierarchical tree structure.

    Args:
        linkage_matrix: Linkage matrix produced by scipy.cluster.hierarchy.linkage.

    Returns:
        Ordered list of leaf indices.
    """
    n = int(linkage_matrix[-1, 3])  # Total number of original observations
    sorted_indices = [int(linkage_matrix[-1, 0]), int(linkage_matrix[-1, 1])]

    while True:
        expanded = []
        has_cluster = False
        for idx in sorted_indices:
            if idx >= n:
                has_cluster = True
                cluster_idx = idx - n
                left = int(linkage_matrix[cluster_idx, 0])
                right = int(linkage_matrix[cluster_idx, 1])
                expanded.extend([left, right])
            else:
                expanded.append(idx)
        sorted_indices = expanded
        if not has_cluster:
            break

    return sorted_indices


def inverse_variance_weights(cov: pd.DataFrame | np.ndarray) -> np.ndarray:
    """Calculate inverse-variance weights w_i = (1/sigma_i^2) / sum(1/sigma_k^2).

    Args:
        cov: Covariance matrix.

    Returns:
        Normalized non-negative 1-D weight array summing to 1.0.
    """
    c = np.asarray(cov, dtype=float)
    if c.ndim != 2 or c.shape[0] != c.shape[1]:
        raise ValueError("Covariance matrix must be square 2-D")
    variances = np.diag(c)
    if not np.isfinite(variances).all() or np.any(variances <= 0.0):
        raise ValueError(
            "All asset variances on the diagonal must be finite and strictly positive"
        )
    # Scaling by the smallest variance cancels during normalization and avoids
    # overflow in 1 / variance for valid subnormal positive variances.
    inv_var = variances.min() / variances
    return inv_var / np.sum(inv_var)


def _cluster_variance(cov: np.ndarray, cluster_indices: list[int]) -> float:
    """Calculate the variance of an inverse-variance weighted sub-cluster."""
    sub_cov = cov[np.ix_(cluster_indices, cluster_indices)]
    w = inverse_variance_weights(sub_cov)
    return float(w @ sub_cov @ w)


def hierarchical_risk_parity(
    cov: pd.DataFrame | np.ndarray,
    corr: pd.DataFrame | np.ndarray | None = None,
    method: str = "single",
) -> pd.Series | np.ndarray:
    """Allocate portfolio weights using Hierarchical Risk Parity (López de Prado 2016).

    Args:
        cov: Asset covariance matrix (N x N).
        corr: Asset correlation matrix (N x N). If None, derived from ``cov``.
        method: Hierarchical clustering linkage method ('single', 'complete', 'average', 'ward').

    Returns:
        Series (if ``cov`` is a DataFrame) or 1-D ndarray of optimal weights summing to 1.0.

    Raises:
        ValueError: If matrix dimensions mismatch or covariance has non-positive variance.
    """
    is_df = isinstance(cov, pd.DataFrame)
    labels = cov.columns.tolist() if is_df else None
    if is_df:
        # The matrix is read positionally below, so a frame whose rows are in
        # another order than its columns is the same misalignment as a
        # reordered corr: align it by label, reject a different label set.
        if set(cov.index) != set(labels):
            raise ValueError("Covariance matrix row labels must match its column labels")
        cov = cov.loc[labels, labels]

    cov_mat = np.asarray(cov, dtype=float)
    if cov_mat.ndim != 2 or cov_mat.shape[0] != cov_mat.shape[1]:
        raise ValueError("Covariance matrix must be square 2-D")
    n = cov_mat.shape[0]
    if n == 0:
        raise ValueError("Covariance matrix cannot be empty")
    diag = np.diag(cov_mat)
    if not np.isfinite(diag).all() or np.any(diag <= 0.0):
        raise ValueError("Diagonal variances must be finite and strictly positive")
    if n == 1:
        return pd.Series([1.0], index=labels) if is_df else np.array([1.0])

    if corr is None:
        std = np.sqrt(diag)
        corr_mat = cov_mat / np.outer(std, std)
    else:
        if is_df and isinstance(corr, pd.DataFrame):
            if set(corr.index) != set(labels) or set(corr.columns) != set(labels):
                raise ValueError(
                    "Correlation matrix labels must match covariance labels"
                )
            corr = corr.loc[labels, labels]
        corr_mat = np.asarray(corr, dtype=float)
        if corr_mat.shape != cov_mat.shape:
            raise ValueError("Correlation matrix dimensions must match covariance matrix")

    dist = correlation_distance(corr_mat)
    # Scipy linkage expects condensed distance or observation matrix
    from scipy.spatial.distance import squareform

    condensed_dist = squareform(dist, checks=False)
    link = linkage(condensed_dist, method=method)

    ordered_indices = quasi_diagonalize(link)

    # Recursive bisection
    weights = np.ones(n, dtype=float)
    clusters = [ordered_indices]

    while clusters:
        next_clusters = []
        for cluster in clusters:
            if len(cluster) <= 1:
                continue
            split_point = len(cluster) // 2
            left_cluster = cluster[:split_point]
            right_cluster = cluster[split_point:]

            var_left = _cluster_variance(cov_mat, left_cluster)
            var_right = _cluster_variance(cov_mat, right_cluster)

            # Alpha allocation factor
            alpha = 1.0 - var_left / (var_left + var_right) if (var_left + var_right) > 0 else 0.5

            weights[left_cluster] *= alpha
            weights[right_cluster] *= (1.0 - alpha)

            if len(left_cluster) > 1:
                next_clusters.append(left_cluster)
            if len(right_cluster) > 1:
                next_clusters.append(right_cluster)

        clusters = next_clusters

    weights = weights / np.sum(weights)

    if is_df:
        return pd.Series(weights, index=labels, name="weight")
    return weights


def compounded_sample_moments(returns: pd.DataFrame, frequency: int = 252):
    """Pinned PyPortfolioOpt geometric mean/sample covariance, complete rows.

    This estimates future moments from observed returns; it is not an account
    return or certified forecast. The input owner must admit timing and units.
    """
    if (not isinstance(returns,pd.DataFrame)or len(returns)<2 or returns.shape[1]<1
            or not returns.columns.is_unique or not returns.index.is_unique
            or not returns.index.is_monotonic_increasing
            or type(frequency)is not int or frequency<1):
        raise ValueError('Ordered complete returns and positive frequency required')
    values=returns.to_numpy(dtype=float)
    if not np.isfinite(values).all()or np.any(values<=-1):
        raise ValueError('Finite joint simple returns greater than minus one required')
    mu=(1+returns.astype(float)).prod()**(frequency/len(returns))-1
    cov=returns.astype(float).cov(ddof=1)*frequency
    if not np.isfinite(mu).all()or not np.isfinite(cov.to_numpy()).all():
        raise ValueError('Nonfinite annualized moments')
    return mu,cov


def long_only_frontier(cov: pd.DataFrame, expected_returns: pd.Series | None = None,
                       *, objective: str = 'max_sharpe', risk_free_rate: float = 0.0):
    """Native long-only max-Sharpe or min-variance QP, plus KKT certificate.

    Same convex objectives/bounds as pinned PyPortfolioOpt1.6.0, without
    extra objectives,shorts or regularization. NNLS solves the equivalent
    .5*y'C*y-a'y over y>=0; normalizing y gives the original portfolio.
    Cholesky requires positive-definite covariance: singular/indefinite inputs
    stay unsupported rather than receiving a data-dependent ridge or fallback.
    Returns (label-aligned weights,diagnostics); no holdings/account simulation.
    """
    from scipy.optimize import nnls
    if (not isinstance(cov,pd.DataFrame)or cov.empty or cov.shape[0]!=cov.shape[1]
            or not cov.index.is_unique or not cov.columns.is_unique
            or set(cov.index)!=set(cov.columns)):
        raise ValueError('Square uniquely labeled covariance required')
    labels=cov.columns;matrix=cov.loc[labels,labels].to_numpy(dtype=float)
    if (not np.isfinite(matrix).all()or np.any(np.diag(matrix)<=0)
            or not np.allclose(matrix,matrix.T,rtol=1e-12,atol=0)):
        raise ValueError('Finite symmetric positive-variance covariance required')
    scale=float(np.diag(matrix).max());normalized=matrix/scale
    try:root=np.linalg.cholesky(normalized)
    except np.linalg.LinAlgError as error:raise ValueError('Positive-definite covariance required;no silent repair')from error
    if objective not in{'max_sharpe','min_volatility'}:
        raise ValueError('Supported objective is max_sharpe or min_volatility')
    if (isinstance(risk_free_rate, (bool, np.bool_))
            or not isinstance(risk_free_rate, (int, float, np.integer, np.floating))
            or not np.isfinite(risk_free_rate)):
        raise ValueError('Finite scalar risk-free rate required')
    if objective=='max_sharpe':
        if(not isinstance(expected_returns,pd.Series)or not expected_returns.index.is_unique
            or set(expected_returns.index)!=set(labels)):
            raise ValueError('Exact expected-return labels required')
        mu=expected_returns.reindex(labels).to_numpy(dtype=float)
        if not np.isfinite(mu).all():raise ValueError('Finite expected returns required')
        excess=mu-float(risk_free_rate)
        if excess.max()<=0:raise ValueError('At least one expected return must exceed risk-free rate')
        linear=excess/np.abs(excess).max()
    else:linear=np.ones(len(labels))
    # root.T.T @ root.T = normalized and root @ rhs = linear.
    # Lawson-Hanson NNLS solves the source-convex problem's KKT system.
    y,residual=nnls(root.T,np.linalg.solve(root,linear),maxiter=max(100,30*len(labels)))
    if not np.isfinite(y).all()or y.sum()<=0:
        raise ValueError('No admitted positive frontier solution')
    gradient=normalized@y-linear;active=y>0
    violation=max(float(np.max(np.abs(gradient[active]))),
                  float(max(0.,-gradient[~active].min()))if (~active).any()else 0.)
    kkt=violation/max(1.,float(np.abs(normalized@y).max()),float(np.abs(linear).max()))
    if not np.isfinite(kkt)or kkt>1e-9:raise ValueError('Frontier solver failed KKT optimality certificate')
    weights=y/y.sum()
    if np.any(weights<0)or np.any(weights>1)or abs(weights.sum()-1)>1e-12:
        raise ValueError('Invalid long-only normalized frontier weights')
    diagnostics=dict(objective=objective,solver='scipy.optimize.nnls/equivalent convexQP',
        kkt_relative_error=kkt,positive_definite=True,active_assets=int(active.sum()),assets=len(labels),
        annual_variance=float(weights@matrix@weights),risk_free_rate=float(risk_free_rate),
        bound_lower=0.,bound_upper=1.,source_round16_not_applied=True,nnls_residual_norm=float(residual))
    return pd.Series(weights,index=labels,name='weight'),diagnostics


def expanding_log_moments(log_returns: pd.DataFrame, min_observations: int = 50):
    """Mature Kelly finite branch: daily log means/sample pairwise covariance.

    No annualization,synthetic initial zero,missing covariance fill or asset
    deletion. All selected assets must meet source50/variance1e-8 admission.
    """
    if (not isinstance(log_returns, pd.DataFrame) or log_returns.empty
            or not log_returns.index.is_unique or not log_returns.index.is_monotonic_increasing
            or not log_returns.columns.is_unique or type(min_observations) is not int
            or min_observations < 2):
        raise ValueError('Ordered log-return panel and valid minimum required')
    values = log_returns.to_numpy(dtype=float)
    if np.isinf(values).any():
        raise ValueError('Finite observed log returns or explicit NaN required')
    if (log_returns.count() < min_observations).any():
        raise ValueError('Insufficient observed source log history')
    mu = log_returns.mean()
    covariance = log_returns.cov(min_periods=min_observations, ddof=1)
    if not np.isfinite(mu).all() or not np.isfinite(covariance.to_numpy()).all():
        raise ValueError('Complete finite selected moment matrix required;no missing-zero repair')
    if (np.diag(covariance) < 1e-8).any():
        raise ValueError('Source minimum variance not met;no selected-asset deletion')
    return mu, covariance


def long_only_log_growth(expected_log_returns: pd.Series, covariance: pd.DataFrame):
    """Pinned Kelly long_only/r0/q1/reg0/fraction1,unit-sum source QP.

    Minimize w'Cw-mu'w subject to w>=0,sum(w)=1. Source calls its equality
    parameter max_leverage;this is not the exact sample log-wealth objective.
    Positive-definite finite branch only,no covariance/ridge/fill fallback.
    """
    from scipy.optimize import nnls, brentq
    if (not isinstance(covariance, pd.DataFrame) or covariance.empty
            or covariance.shape[0] != covariance.shape[1]
            or not covariance.index.is_unique or not covariance.columns.is_unique
            or set(covariance.index) != set(covariance.columns)
            or not isinstance(expected_log_returns, pd.Series)
            or not expected_log_returns.index.is_unique
            or set(expected_log_returns.index) != set(covariance.columns)):
        raise ValueError('Exact unique selected mean/covariance labels required')
    labels = covariance.columns
    c = covariance.loc[labels, labels].to_numpy(dtype=float)
    mu = expected_log_returns.reindex(labels).to_numpy(dtype=float)
    if (not np.isfinite(c).all() or not np.isfinite(mu).all()
            or not np.allclose(c, c.T, rtol=1e-12, atol=0)
            or (np.diag(c) < 1e-8).any()):
        raise ValueError('Finite symmetric source-variance moments required')
    scale = max(float(np.abs(mu).max()), float(np.abs(c).max()))
    a, m = c / scale, mu / scale
    try:
        root = np.linalg.cholesky(a)
    except np.linalg.LinAlgError as exc:
        raise ValueError('Positive-definite selected covariance required;no silent repair') from exc
    def solution(multiplier):
        rhs = np.linalg.solve(root, (m - multiplier) / 2)
        return nnls(root.T, rhs, maxiter=max(100, 30 * len(labels)))[0]
    upper = float(m.max())
    lower = float(m.min() - 2 * np.abs(a).sum(axis=1).max() - 1.)
    if solution(lower).sum() < 1:
        raise ValueError('Source QP multiplier bracket failed')
    multiplier = brentq(lambda v: float(solution(v).sum() - 1.), lower, upper,
                         xtol=5e-15, rtol=1e-14)
    preliminary = solution(multiplier)
    active = preliminary > 0
    support = np.flatnonzero(active)
    kkt_matrix = np.block([[2 * a[np.ix_(support, support)], np.ones((len(support), 1))],
                           [np.ones((1, len(support))), np.zeros((1, 1))]])
    exact = np.linalg.solve(kkt_matrix, np.r_[m[support], 1.])
    weights = np.zeros(len(labels))
    weights[support] = exact[:-1]
    gradient = 2 * a @ weights - m + exact[-1]
    error = max(float(np.abs(gradient[active]).max()),
                float(max(0., -gradient[~active].min())) if (~active).any() else 0.)
    if (not np.isfinite(weights).all() or (weights < 0).any()
            or abs(weights.sum() - 1.) > 1e-12 or error > 1e-9):
        raise ValueError('Source log-growth QP failed mass/bound/KKT certificate')
    diagnostic = dict(method='Kelly source log-moment quadratic approximation',
        objective=float(weights @ c @ weights - mu @ weights),
        kkt_relative_error=error, active_assets=int((weights > 0).sum()),
        source_sum_equality=1., source_r=0., source_q=1., source_reg=0., source_fraction=1.,
        solver='NNLS multiplier root plus active equality KKT refinement',
        positive_definite=True, estimated_moments_are_not_account_profit=True)
    return pd.Series(weights, index=labels, name='weight'), diagnostic
