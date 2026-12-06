"""量具研究的共享绘图函数。"""
from chart_style import style_axes


def plot_type1_gage(ax, values, result):
    ax.plot(range(1, len(values) + 1), values.astype(float), 'o-', label='测量值')
    reference = result['reference']
    ax.axhline(reference, color='gray', linestyle='--', label='参考值')
    for sign in (-1, 1):
        ax.axhline(reference + sign * result['allowance'] / 2, color='tomato', linestyle=':')
    ax.set(xlabel='测量顺序', ylabel=str(values.name), title='Type 1 量具运行图')
    ax.legend()
    style_axes(ax)


def plot_gage_linearity(ax, frame, band, alpha):
    grid, center, lower, upper = band
    ax.scatter(frame.reference, frame.bias, label='测量偏倚')
    ax.plot(grid, center, label='偏倚回归')
    if any(upper > lower):
        ax.fill_between(grid, lower, upper, alpha=.2, label=f'{1-alpha:.1%} 均值置信带')
    ax.axhline(0, color='gray', linestyle='--')
    ax.set(xlabel='参考值', ylabel='偏倚', title='量具线性与偏倚')
    ax.legend()
    style_axes(ax)
