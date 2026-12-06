"""两水平因子试验的共享残差图。"""
import numpy as np


def plot_residuals(axes, result):
    from scipy import stats

    residuals = np.asarray(result['residuals'], dtype=float)
    fitted = np.asarray(result['fitted'], dtype=float)
    axes[0].scatter(fitted, residuals)
    axes[0].axhline(0, color='black')
    axes[0].set_title('残差与拟合值')
    axes[0].set_xlabel('拟合值')
    axes[0].set_ylabel('残差')

    if len(residuals) > 1:
        (quantiles, ordered), _ = stats.probplot(residuals, dist='norm')
        axes[1].scatter(quantiles, ordered)
        axes[1].set_xlabel('正态理论分位数')
        axes[1].set_ylabel('残差')
    axes[1].set_title('残差正态概率图')

    runs = result.get('observed_runs', result['design'].runs)
    run_order = np.asarray([run.run_order for run in runs])
    order = np.argsort(run_order, kind='stable')
    axes[2].scatter(run_order[order], residuals[order])
    axes[2].axhline(0, color='black')
    axes[2].set_title('残差与实际运行顺序')
    axes[2].set_xlabel('运行序')
    axes[2].set_ylabel('残差')
