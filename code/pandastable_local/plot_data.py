"""Headless plotting helpers extracted from pandastable plotting.

Copyright (C) Damien Farrell. GPL-2.0-or-later.
"""
import matplotlib as mpl
import numpy as np
from matplotlib.artist import setp


def dotplot(df, ax, kwds):
    """Dot plot"""

    marker = kwds['marker']
    if marker == '':
        marker = 'o'
    cmap = mpl.colormaps.get_cmap(kwds['colormap'])
    ms = kwds['ms']
    lw = kwds['linewidth']
    alpha = kwds['alpha']
    cols = len(df.columns)
    axs = df.boxplot(ax=ax, grid=False, return_type='dict')
    setp(axs['boxes'], color='white')
    setp(axs['whiskers'], color='white')
    setp(axs['caps'], color='black', lw=lw)
    setp(axs['medians'], color='black', lw=lw)
    random = np.random.RandomState(42)
    for i, d in enumerate(df):
        clr = cmap(float(i) / cols)
        y = df[d]
        x = random.normal(i + 1, 0.04, len(y))
        ax.plot(x, y, c=clr, mec='k', ms=ms, marker=marker, alpha=alpha, mew=lw, linestyle="None")
    if kwds['logy'] == 1:
        ax.set_yscale('log')
    return ax


def mesh_data(x, y, z):
    """Prepare 1D data for plotting in the form (x,y)->Z"""

    from scipy.interpolate import griddata
    from scipy.spatial import QhullError
    points = np.column_stack((x, y, z)).astype(float)
    points = points[np.isfinite(points).all(axis=1)]
    if len(points) < 3:
        raise ValueError('等值线/曲面图至少需要三个完整的有限数值点。')
    xy = points[:, :2]
    if len(np.unique(xy, axis=0)) != len(xy):
        raise ValueError('X、Y 坐标重复；请明确处理重复点后再绘图，不会自动聚合。')
    if np.linalg.matrix_rank(xy - xy[0]) < 2:
        raise ValueError('X、Y 点共线，无法生成等值线或曲面。')
    x, y, z = points.T
    xi = np.linspace(x.min(), x.max())
    yi = np.linspace(y.min(), y.max())
    try:
        zi = griddata((x, y), z, (xi[None, :], yi[:, None]), method='cubic')
    except (QhullError, ValueError) as error:
        raise ValueError('插值失败，请检查 X、Y 的分布和数值尺度。') from error
    if not np.isfinite(zi).any():
        raise ValueError('插值未产生有效曲面，请检查输入数据。')
    X, Y = np.meshgrid(xi, yi)
    return X, Y, zi
