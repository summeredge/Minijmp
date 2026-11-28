"""Exploratory common factor analysis of complete cases."""

from dataclasses import dataclass
import warnings

import numpy as np
from scipy.linalg import cho_factor, cho_solve, eigh
from scipy.stats import chi2
from statsmodels.multivariate.factor import Factor
from statsmodels.multivariate.factor_rotation import rotate_factors
from statsmodels.tools.sm_exceptions import ConvergenceWarning, EstimationWarning

from multivariate_cluster import complete_numeric, standardize


@dataclass
class FactorResult:
    valid: np.ndarray
    correlation: np.ndarray
    eigenvalues: np.ndarray
    kmo: float
    variable_kmo: np.ndarray
    bartlett_statistic: float
    bartlett_df: int
    bartlett_p: float
    loadings: np.ndarray
    rotated: np.ndarray
    communalities: np.ndarray
    uniqueness: np.ndarray
    scores: np.ndarray
    score_coefficients: np.ndarray


def fit_factors(frame, columns, factors, *, method='pa', rotation='varimax'):
    """Fit an orthogonal factor model and compute regression scores."""
    raw, valid = complete_numeric(frame, columns)
    n, p = raw.shape
    if n <= p or p < 3:
        raise ValueError('因子分析至少需要三个变量，有效观测数须大于变量数。')
    if (not isinstance(factors, (int, np.integer)) or isinstance(factors, bool)
            or not 1 <= factors < p):
        raise ValueError('因子数须为正整数且小于变量数。')
    if method not in {'pa', 'ml'} or rotation not in {'none', 'varimax'}:
        raise ValueError('请选择支持的因子提取和旋转方法。')
    if method == 'ml' and (p - factors)**2 < p + factors:
        raise ValueError('该变量数与因子数组合的最大似然模型自由度为负，请减少因子数。')

    z = standardize(raw)
    corr = z.T @ z / (n - 1)
    spectrum, basis = eigh(corr)
    eigenvalues = spectrum[::-1]
    if eigenvalues[-1] <= p * np.finfo(float).eps * eigenvalues[0]:
        raise ValueError('相关矩阵奇异，无法提取因子。请移除线性相关的变量。')
    chol = cho_factor(corr)
    precision = cho_solve(chol, np.eye(p))
    inverse_scale = np.sqrt(np.diag(precision))
    partial = -precision / np.outer(inverse_scale, inverse_scale)
    np.fill_diagonal(partial, 0)
    pairwise = corr.copy()
    np.fill_diagonal(pairwise, 0)
    simple_ss = (pairwise**2).sum(axis=0)
    partial_ss = (partial**2).sum(axis=0)
    totals = simple_ss + partial_ss
    if not np.any(totals > np.finfo(float).eps):
        raise ValueError('变量间缺少相关结构，无法估计公共因子。')
    variable_kmo = np.divide(simple_ss, totals, out=np.full(p, np.nan), where=totals > np.finfo(float).eps)
    kmo = simple_ss.sum() / totals.sum()
    bartlett_df = p * (p - 1) // 2
    bartlett = max(0., -(n - 1 - (2*p + 5)/6) * np.log(eigenvalues).sum())

    model = Factor(corr=corr, nobs=n, n_factor=factors, method=method)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('ignore', ConvergenceWarning)
            warnings.simplefilter('ignore', EstimationWarning)
            if method == 'pa':
                fitted = model.fit(maxiter=1000, tol=1e-8)
            else:
                initial = basis[:, -factors:] * np.sqrt(spectrum[-factors:] / 2)
                fitted = model.fit(start=(initial, 1 - np.square(initial).sum(axis=1)))
    except (np.linalg.LinAlgError, FloatingPointError) as exc:
        raise ValueError('因子提取失败，请核对变量的相关结构和因子数。') from exc
    loadings = fitted.loadings.copy()
    uniqueness = np.asarray(fitted.uniqueness)
    communalities = np.sum(loadings**2, axis=1)
    if loadings.shape[1] != factors or not np.isfinite(loadings).all():
        raise ValueError('相关结构不足，未能提取指定数量的有效公共因子。')
    if not np.isfinite(uniqueness).all() or np.any(uniqueness <= 1e-8):
        raise ValueError('出现 Heywood 解或近零特殊方差，请检查变量或减少因子数。')
    if method == 'pa':
        # statsmodels does not expose its iteration status for principal axes.
        reduced = corr.copy()
        np.fill_diagonal(reduced, communalities)
        eig, vectors = eigh(reduced, subset_by_index=(p-factors, p-1))
        next_community = np.square(vectors * np.sqrt(np.maximum(eig, 0))).sum(axis=1)
        converged = np.linalg.norm(next_community - communalities) < 1e-8
    else:
        converged = fitted.mle_retvals.success
    if not converged:
        raise ValueError('因子模型未收敛，请检查变量相关结构或减少因子数。')
    rotated = (rotate_factors(loadings, 'varimax')[0]
               if rotation == 'varimax' and factors > 1 else loadings.copy())
    coeff = cho_solve(chol, rotated)
    return FactorResult(valid, corr, eigenvalues, float(kmo), variable_kmo, bartlett,
                        bartlett_df, float(chi2.sf(bartlett, bartlett_df)), loadings,
                        rotated, communalities, uniqueness, z @ coeff, coeff)
