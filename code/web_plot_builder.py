"""通用绘图器的无界面图形生成。"""
import numpy as np
import pandas as pd
from matplotlib.figure import Figure


def plot_builder(frame, kind, x, ys, group, *, title='', xlabel='', ylabel='', bins=20,
                 legend=True, grid=False, logy=False, alpha=0.8, logx=False,
                 xmin=None, xmax=None, ymin=None, ymax=None, xstep=None, ystep=None,
                 linewidth=1.5, marker='', stacked=False):
    from chart_style import font_families
    from matplotlib.text import Text
    from matplotlib.ticker import MultipleLocator
    from worksheet_core.plot_data import dotplot, mesh_data

    if not ys or len(set(ys)) != len(ys) or any(i in ys for i in (x, group)) or (x is not None and x == group):
        raise ValueError('请选择不同的数据角色，至少指定一个 Y 列。')
    if not isinstance(bins, int) or not 1 <= bins <= 200 or not 0 < alpha <= 1:
        raise ValueError('分箱数须为 1–200，透明度须大于 0 且不超过 1。')
    for lower, upper, step, logarithmic in ((xmin, xmax, xstep, logx), (ymin, ymax, ystep, logy)):
        if lower is not None and upper is not None and lower >= upper:
            raise ValueError('坐标轴下限须小于上限。')
        if logarithmic and any(value is not None and value <= 0 for value in (lower, upper)):
            raise ValueError('对数坐标轴的范围须为正。')
        if step is not None and (step <= 0 or logarithmic):
            raise ValueError('固定刻度间隔须为正，仅用于线性坐标轴。')
    if not 0 < linewidth <= 20 or marker not in ('', 'o', 's', '^', '+', 'x', '.'):
        raise ValueError('线宽须大于 0 且不超过 20，并请选择有效的标记。')
    xyz_kinds = {'contour', 'imshow', 'surface', 'wireframe', '3d_scatter', '3d_bar'}
    three_dimensional = {'surface', 'wireframe', '3d_scatter', '3d_bar'}
    numeric_x_kinds = xyz_kinds | {'scatter', 'hexbin'}
    if kind in numeric_x_kinds and x is None:
        raise ValueError('此图形需要 X 列。')
    figure = Figure(figsize=(9, 5.5), layout='constrained')
    ax = figure.add_subplot(projection='3d' if kind in three_dimensional else None)
    data = frame.copy(deep=False)
    data.columns = [str(label) for label in data.columns]
    if not data.columns.is_unique:
        data.columns = [f'C{i + 1} · {label}' for i, label in enumerate(data.columns)]
    for index in ys:
        data.isetitem(index, pd.to_numeric(data.iloc[:, index], errors='coerce').replace([np.inf, -np.inf], np.nan))
    ylabels = [data.columns[index] for index in ys]
    xname = data.columns[x] if x is not None else None
    if kind in numeric_x_kinds:
        data[xname] = pd.to_numeric(data[xname], errors='coerce').replace([np.inf, -np.inf], np.nan)
    if kind in xyz_kinds and len(ys) != 2:
        raise ValueError('此图形需要两个 Y 列，分别作为 Y 和 Z。')
    if kind in xyz_kinds | {'heatmap'} and group is not None:
        raise ValueError('此图形不支持分组。')
    if not all(data[column].notna().any() for column in ylabels):
        raise ValueError('每个 Y 列至少需要一个有限数值。')
    groups = ([(None, data)] if group is None or kind == 'radviz'
              else data.groupby(data.columns[group], sort=False, dropna=False))
    for label, part in groups:
        values = part[ylabels]
        if kind == 'scatter':
            for column in ylabels:
                ax.scatter(part[xname], part[column], alpha=alpha, marker=marker or 'o',
                           label=str(label) if len(ys) == 1 and label is not None else
                           f'{label} · {column}' if label is not None else column)
        elif kind == 'hexbin':
            if len(ys) != 1 or group is not None:
                raise ValueError('六边形分箱图需要一个 Y 列。')
            figure.colorbar(ax.hexbin(part[xname], values.iloc[:, 0], gridsize=bins, alpha=alpha), ax=ax)
        elif kind == 'scatter_matrix':
            if group is not None or not 2 <= len(ys) <= 12:
                raise ValueError('散点矩阵需要 2–12 个 Y 列。')
            ax.remove()
            axes = figure.subplots(len(ys), len(ys), squeeze=False)
            pd.plotting.scatter_matrix(values, ax=axes, alpha=alpha)
            ax = axes[0, 0]
        elif kind == 'radviz':
            if group is None or len(ys) < 2:
                raise ValueError('径向可视化需要分组列及至少两个 Y 列。')
            classes = part[[*ylabels, data.columns[group]]].dropna()
            pd.plotting.radviz(classes, data.columns[group], ax=ax, alpha=alpha)
        elif kind == 'heatmap':
            figure.colorbar(ax.imshow(values, aspect='auto', alpha=alpha), ax=ax)
            ax.set_xticks(range(len(ylabels)), ylabels)
        elif kind in xyz_kinds:
            points = part[[xname, *ylabels]].dropna()
            if kind == '3d_scatter':
                ax.scatter(*points.to_numpy().T, alpha=alpha)
            elif kind == '3d_bar':
                xs, yy, zz = points.to_numpy().T
                ax.bar3d(xs, yy, np.zeros(len(points)), .5, .5, zz, alpha=alpha)
            else:
                xi, yi, zi = mesh_data(*points.to_numpy().T)
                if kind == 'contour':
                    figure.colorbar(ax.contourf(xi, yi, zi, cmap='viridis', alpha=alpha), ax=ax)
                elif kind == 'imshow':
                    figure.colorbar(ax.imshow(zi, origin='lower', aspect='auto', alpha=alpha,
                                              extent=(xi.min(), xi.max(), yi.min(), yi.max())), ax=ax)
                elif kind == 'wireframe':
                    ax.plot_wireframe(xi, yi, zi, alpha=alpha)
                else:
                    figure.colorbar(ax.plot_surface(xi, yi, zi, cmap='viridis', alpha=alpha), ax=ax)
            if kind in three_dimensional:
                ax.set_zlabel(ylabels[1])
        elif kind in {'box', 'violin', 'dot'}:
            if group is not None:
                raise ValueError('此图形暂不支持分组列。')
            samples = [values[column].dropna().to_numpy() for column in ylabels]
            if not all(len(sample) for sample in samples):
                raise ValueError('每个 Y 列至少需要一个数值。')
            if kind == 'box':
                ax.boxplot(samples, tick_labels=ylabels)
            elif kind == 'violin':
                ax.violinplot(samples)
                ax.set_xticks(range(1, len(samples) + 1), ylabels)
            else:
                dotplot(values, ax, {'marker': 'o', 'colormap': 'Spectral', 'ms': 5,
                                     'linewidth': 1, 'alpha': alpha, 'logy': logy})
        else:
            if kind not in {'line', 'bar', 'barh', 'area', 'hist', 'kde', 'pie'}:
                raise ValueError('请选择有效的图形类型。')
            if xname is not None:
                values = values.set_axis(part[xname], axis='index')
            if label is not None:
                values = values.add_prefix(f'{label} · ')
            extra = {}
            if kind == 'hist':
                extra['bins'] = bins
            if kind in {'area', 'bar', 'barh', 'hist'}:
                extra['stacked'] = stacked
            if kind in {'line', 'kde'}:
                extra['linewidth'] = linewidth
            if kind == 'line' and marker:
                extra['marker'] = marker
            if kind == 'pie':
                if len(ys) != 1 or group is not None:
                    raise ValueError('饼图需要一个 Y 列。')
                values.iloc[:, 0].plot.pie(ax=ax, legend=legend, wedgeprops={'alpha': alpha}, autopct='%1.1f%%')
            else:
                values.plot(kind=kind, ax=ax, alpha=alpha, legend=legend, **extra)
    if title:
        figure.suptitle(title)
    if xlabel or (xname and kind in numeric_x_kinds):
        ax.set_xlabel(xlabel or xname)
    if ylabel or kind in xyz_kinds:
        ax.set_ylabel(ylabel or ylabels[0])
    if kind != 'pie':
        ax.grid(grid)
        if logx:
            ax.set_xscale('log')
        if logy:
            ax.set_yscale('log')
        for axis, set_limits, get_limits, lower, upper, step in (
            (ax.xaxis, ax.set_xlim, ax.get_xlim, xmin, xmax, xstep),
            (ax.yaxis, ax.set_ylim, ax.get_ylim, ymin, ymax, ystep),
        ):
            if lower is not None or upper is not None:
                set_limits(lower, upper)
            if step is not None:
                lo, hi = get_limits()
                if abs(hi - lo) / step > 200:
                    raise ValueError('刻度过密，请增大间隔或缩小坐标轴范围。')
                axis.set_major_locator(MultipleLocator(step))
    if kind == 'scatter' and legend:
        ax.legend()
    for text in figure.findobj(match=Text):
        text.set_fontfamily(font_families(text.get_fontfamily()))
    return figure
