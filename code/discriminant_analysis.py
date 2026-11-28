"""Gaussian linear and quadratic discriminant analysis."""

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.linalg import cholesky, solve_triangular
from scipy.special import softmax

from multivariate_cluster import complete_numeric


@dataclass
class DiscriminantPrediction:
    valid: np.ndarray
    predicted: np.ndarray
    posterior: np.ndarray


@dataclass
class DiscriminantModel:
    classes: np.ndarray
    counts: np.ndarray
    means: np.ndarray
    priors: np.ndarray
    method: str
    factors: tuple
    origin: np.ndarray
    directions: np.ndarray | None

    def _log_scores(self, values):
        scores = []
        for i, (mean, prior) in enumerate(zip(self.means, self.priors)):
            scale, lower = self.factors[0 if self.method == 'lda' else i]
            delta = solve_triangular(lower, ((values - mean) / scale).T, lower=True)
            logdet_half = np.log(lower.diagonal()).sum() + np.log(scale).sum()
            scores.append(np.log(prior) - logdet_half - .5 * np.square(delta).sum(axis=0))
        return np.column_stack(scores)

    def _predict(self, values, valid):
        scores = self._log_scores(values)
        if not np.isfinite(scores).all():
            raise ValueError('预测距离超出计算范围，请检查变量量纲及输入。')
        return DiscriminantPrediction(valid, self.classes[scores.argmax(axis=1)],
                                     softmax(scores, axis=1))

    def predict(self, frame, columns):
        values, valid = complete_numeric(frame, columns)
        if values.shape[1] != self.means.shape[1]:
            raise ValueError('待预测变量数量须与训练模型一致。')
        return self._predict(values, valid)

    def coordinates(self, values):
        return (values - self.origin) @ self.directions

    def coefficients(self):
        """Return coefficients in coordinates centered at the training grand mean."""
        result = []
        p = self.means.shape[1]
        for i, (mean, prior) in enumerate(zip(self.means, self.priors)):
            scale, lower = self.factors[0 if self.method == 'lda' else i]
            white = solve_triangular(lower, np.diag(1/scale), lower=True)
            offset = white @ (mean - self.origin)
            intercept = np.log(prior) - .5 * (offset @ offset)
            quadratic = None
            if self.method == 'qda':
                intercept -= np.log(lower.diagonal()).sum() + np.log(scale).sum()
                quadratic = -.5 * (white.T @ white)
            result.append((float(intercept), offset @ white, quadratic))
        return result


@dataclass
class DiscriminantResult:
    model: DiscriminantModel
    values: np.ndarray
    actual: np.ndarray
    training: DiscriminantPrediction
    cross_validation: DiscriminantPrediction | None


def _factor(residuals, df):
    scale = np.linalg.norm(residuals, axis=0) / np.sqrt(df)
    if np.any(scale == 0) or not np.isfinite(scale).all():
        raise ValueError('类内协方差奇异或变量尺度超出计算范围。')
    standardized = residuals / scale / np.sqrt(df)
    corr = standardized.T @ standardized
    p = corr.shape[0]
    eigenvalues = np.linalg.eigvalsh(corr)
    if eigenvalues[0] <= np.finfo(float).eps * p * eigenvalues[-1]:
        raise ValueError('类内协方差奇异，请移除共线变量。')
    return scale, cholesky(corr, lower=True)


def _fit(values, codes, classes, method, prior, *, coordinates=False):
    n, p = values.shape
    count = len(classes)
    counts = np.bincount(codes, minlength=count)
    if count < 2 or counts.min() < 2:
        raise ValueError('至少需要两个类别，且每类至少有两个有效样本。')
    means = np.vstack([values[codes == i].mean(axis=0) for i in range(count)])
    priors = counts / n if prior == 'empirical' else np.full(count, 1 / count)
    residuals = values - means[codes]
    origin = (counts / n) @ means
    directions = None
    if method == 'lda':
        if n - count < p:
            raise ValueError('合并类内协方差自由度不足，请增加样本或减少变量。')
        scale, lower = _factor(residuals, n - count)
        factors = ((scale, lower),)
        if coordinates:
            centers = solve_triangular(lower, ((means - origin) / scale).T, lower=True).T
            axes = np.linalg.svd(centers * np.sqrt(priors[:, None]), full_matrices=False)
            singular, vectors = axes[1:]
            rank = np.count_nonzero(singular > np.finfo(float).eps * max(count, p) * singular[0])
            vectors = vectors[:min(rank, count-1)]
            directions = solve_triangular(lower.T, vectors.T, lower=False) / scale[:, None]
    else:
        if counts.min() <= p:
            raise ValueError('二次判别要求各类别有效样本数均大于变量数。')
        factors = tuple(_factor(residuals[codes == i], counts[i]-1) for i in range(count))
    return DiscriminantModel(classes, counts, means, priors, method, factors, origin, directions)


def fit_discriminant(frame, response, columns, *, method='lda', prior='equal', loo=False):
    """Fit a Gaussian classifier and optionally refit for each held-out observation."""
    columns = list(columns)
    if response in columns or method not in {'lda', 'qda'} or prior not in {'equal', 'empirical'}:
        raise ValueError('请选择不同的分类响应和预测列，以及支持的模型和先验。')
    values, numeric = complete_numeric(frame, columns)
    target = frame[response]
    if not isinstance(target, pd.Series):
        raise ValueError('分类响应的列名须唯一。')
    present = target.notna().to_numpy()
    if pd.api.types.is_numeric_dtype(target.dtype):
        present = present & np.isfinite(target.to_numpy(dtype=complex, na_value=np.nan))
    valid = numeric & present
    values = values[present[numeric]]
    actual = target.iloc[np.flatnonzero(valid)].to_numpy()
    codes, classes = pd.factorize(actual, sort=False)
    if loo:
        rows, predictors = values.shape
        work = rows**2 * (predictors**2 + len(classes))
        if rows > 2000 or work > 200_000_000:
            raise ValueError('留一交叉验证工作量过大，请减少有效观测或预测变量，或改用回代评估。')
    model = _fit(values, codes, classes, method, prior, coordinates=True)
    training = model._predict(values, valid)
    cross_validation = None
    if loo:
        probabilities = np.empty_like(training.posterior)
        positions = np.arange(len(values))
        for i in positions:
            keep = positions != i
            try:
                fold = _fit(values[keep], codes[keep], classes, method, prior)
            except ValueError as exc:
                raise ValueError(f'来源第 {np.flatnonzero(valid)[i]+1} 行无法留一验证：{exc}') from exc
            probabilities[i] = fold._predict(values[i:i+1], None).posterior[0]
        cross_validation = DiscriminantPrediction(valid, classes[probabilities.argmax(axis=1)], probabilities)
    return DiscriminantResult(model, values, actual, training, cross_validation)
