"""通用绘图器的无界面图形生成。"""
import numpy as np
import pandas as pd
from matplotlib.figure import Figure


def plot_builder(frame, kind, x, ys, group, *, title='', xlabel='', ylabel='', bins=20,
                 legend=True, grid=False, logy=False, alpha=0.8, logx=False,
                 xmin=None, xmax=None, ymin=None, ymax=None, xstep=None, ystep=None,
                 linewidth=1.5, marker='', linestyle='-', colormap='', markersize=5,
                 fontsize=10, rotate=0, showxlabels=True, showylabels=True, stacked=False, panels='none',
                 panel_columns=2, sharex=False, sharey=False, group2=None, group_mean=False,
                 scatter_labels=None, defer_limits=False, distribution=None):
    from chart_style import font_families
    from matplotlib.text import Text
    from worksheet_core.plot_data import dotplot, mesh_data

    roles = [*ys, *(index for index in (x, group, group2) if index is not None)]
    if not ys or len(set(roles)) != len(roles):
        raise ValueError('请选择不同的数据角色，至少指定一个 Y 列。')
    if group2 is not None and group is None:
        raise ValueError('请先选择第一分组列。')
    if panels not in ('none', 'group', 'series') or not isinstance(panel_columns, int) or not 1 <= panel_columns <= 6:
        raise ValueError('请选择有效的子图布局，子图每行须为 1–6 列。')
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
    if linestyle not in ('-', '--', '-.', ':'):
        raise ValueError('请选择有效的线型。')
    if not 0 < markersize <= 50 or not 6 <= fontsize <= 30 or not -90 <= rotate <= 90:
        raise ValueError('标记大小须介于 0 和 50，字号须介于 6 和 30，刻度旋转须介于 -90 和 90 度。')
    if colormap:
        from matplotlib import colormaps

        if colormap not in colormaps:
            raise ValueError('请选择有效的配色。')
    xyz_kinds = {'contour', 'imshow', 'surface', 'wireframe', '3d_scatter', '3d_bar'}
    three_dimensional = {'surface', 'wireframe', '3d_scatter', '3d_bar'}
    numeric_x_kinds = xyz_kinds | {'scatter', 'hexbin'}
    if kind in numeric_x_kinds and x is None:
        raise ValueError('此图形需要 X 列。')
    figure = Figure(figsize=(9, 5.5), layout='constrained')
    data = frame.copy(deep=False)
    data.columns = [str(label) for label in data.columns]
    if not data.columns.is_unique:
        data.columns = [f'C{i + 1} · {label}' for i, label in enumerate(data.columns)]
    if kind in ('bar', 'barh', 'scatter_matrix'):
        from comparison_plots import check_measurements

        check_measurements(data.iloc[:, i] for i in ys)
    if kind != 'venn':
        for index in ys:
            data.isetitem(index, pd.to_numeric(data.iloc[:, index], errors='coerce').replace([np.inf, -np.inf], np.nan))
    ylabels = [data.columns[index] for index in ys]
    xname = data.columns[x] if x is not None else None
    if kind in numeric_x_kinds:
        data[xname] = pd.to_numeric(data[xname], errors='coerce').replace([np.inf, -np.inf], np.nan)
    if kind in xyz_kinds and len(ys) != 2:
        raise ValueError('此图形需要两个 Y 列，分别作为 Y 和 Z。')
    if not all(data[column].notna().any() for column in ylabels):
        raise ValueError('每个 Y 列至少需要一个有效值。')
    if kind in xyz_kinds | {'heatmap', 'hexbin', 'box', 'violin', 'dot', 'pie', 'venn'} and group is not None and panels != 'group':
        raise ValueError('此图形的分组显示需要按组分面。')
    if (panels == 'group' and group is None) or (panels == 'series' and kind in xyz_kinds | {'venn', 'radviz', 'scatter_matrix'}):
        raise ValueError('当前图形和数据角色不支持所选子图方式。')
    if kind == 'radviz' and (panels != 'none' or group2 is not None):
        raise ValueError('径向可视化只需要一个分类列。')
    if kind == 'scatter_matrix' and group is not None:
        raise ValueError('散点矩阵不支持分组。')
    group_keys = [data.columns[i] for i in (group, group2) if i is not None]
    if distribution is not None:
        if kind not in ('hist', 'box') or panels != 'none':
            raise ValueError('分布参数仅用于单图直方图和箱线图。')
        groups = []
    elif kind == 'line' and group_keys:
        from line_axes import line_groups

        groups = data.groupby(line_groups([data[key] for key in group_keys]), sort=False, dropna=False, observed=True)
    else:
        groups = ([(None, data)] if not group_keys or kind == 'radviz'
                  else data.groupby(group_keys, sort=False, dropna=False, observed=True))
    if kind == 'scatter' and scatter_labels:
        # 冻结快照以组编号保存行归属，不将显示名相同的两个原始组混为一组。
        groups = [(scatter_labels[int(key[0])], part) for key, part in groups]
    if group_mean:
        if not group_keys or kind not in ('line', 'bar', 'barh') or panels == 'group':
            raise ValueError('按组均值只用于折线图、柱形图及条形图。')
        data = groups[ylabels].mean()
        groups = [(None, data)]
        xname = None
    if panels == 'group':
        if len(groups) > 30:
            raise ValueError('分组子图最多支持 30 个组。')
        jobs = [(label, [(None, part)], ylabels) for label, part in groups]
    elif panels == 'series':
        jobs = [(label, groups, [label]) for label in ylabels]
    else:
        jobs = [(None, groups, ylabels)]
    if not 1 <= len(jobs) <= 30:
        raise ValueError('子图数量须为 1–30。')
    ncols = min(panel_columns, len(jobs))
    nrows = (len(jobs) + ncols - 1) // ncols
    if len(jobs) > 1:
        figure.set_size_inches(max(9, ncols * 3.6), max(5.5, nrows * 2.7))
    axes = []
    projections = {'projection': '3d'} if kind in three_dimensional else {}
    for index, (caption, _, _) in enumerate(jobs, 1):
        ax = figure.add_subplot(nrows, ncols, index, **projections,
                                sharex=axes[0] if sharex and axes else None,
                                sharey=axes[0] if sharey and axes else None)
        axes.append(ax)
        if caption is not None:
            ax.set_title(' · '.join(map(str, caption)) if isinstance(caption, tuple) else str(caption))
    if distribution is not None:
        from distribution_plots import draw_builder

        draw_builder(axes[0], data, ylabels, group_keys[0] if group_keys else None, *distribution,
                     hist=kind == 'hist', stacked=stacked, alpha=alpha,
                     colormap=colormap, logx=logx, logy=logy, legend=legend)
    plot_jobs = ((ax, label, part, series) for ax, (_, parts, series) in zip(axes, jobs)
                 for label, part in parts)
    for ax, label, part, ylabels in plot_jobs:
        values = part[ylabels]
        if kind == 'scatter':
            for column in ylabels:
                ax.scatter(part[xname], part[column], alpha=alpha, marker=marker or 'o', s=markersize ** 2,
                           label=str(label) if len(ys) == 1 and label is not None else
                           f'{label} · {column}' if label is not None else column)
        elif kind == 'hexbin':
            if len(ylabels) != 1:
                raise ValueError('六边形分箱图需要一个 Y 列。')
            figure.colorbar(ax.hexbin(part[xname], values.iloc[:, 0], gridsize=bins, alpha=alpha), ax=ax)
        elif kind == 'scatter_matrix':
            if group is not None or not 2 <= len(ys) <= 12:
                raise ValueError('散点矩阵需要 2–12 个 Y 列。')
            ax.remove()
            matrix_axes = figure.subplots(len(ys), len(ys), squeeze=False)
            pd.plotting.scatter_matrix(values, ax=matrix_axes, alpha=alpha)
            axes = list(matrix_axes.flat)
        elif kind == 'venn':
            from matplotlib_venn import venn2, venn3

            if len(ylabels) not in (2, 3):
                raise ValueError('维恩图需要两列或三列集合数据。')
            sets = [set(values[column].dropna()) for column in ylabels]
            (venn2 if len(sets) == 2 else venn3)(sets, set_labels=ylabels, ax=ax, alpha=alpha)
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
                extra['linestyle'] = linestyle
            if kind == 'line' and marker:
                extra['marker'] = marker
            if colormap and kind in {'line', 'bar', 'barh', 'area', 'hist'}:
                extra['colormap'] = colormap
            if kind == 'pie':
                if len(ylabels) != 1:
                    raise ValueError('饼图需要一个 Y 列。')
                values.iloc[:, 0].plot.pie(ax=ax, legend=legend, wedgeprops={'alpha': alpha}, autopct='%1.1f%%')
            else:
                values.plot(kind=kind, ax=ax, alpha=alpha, legend=legend, **extra)
    if title:
        figure.suptitle(title)
    for ax in axes:
        if kind in ('pie', 'venn'):
            continue
        if xlabel or (xname and kind in numeric_x_kinds):
            ax.set_xlabel(xlabel or xname)
        if ylabel or kind in xyz_kinds:
            ax.set_ylabel(ylabel or ylabels[0])
        ax.grid(grid)
        ax.tick_params(axis='x', labelrotation=rotate, labelsize=fontsize,
                       labelbottom=showxlabels)
        ax.tick_params(axis='y', labelsize=fontsize, labelleft=showylabels)
        ax.xaxis.label.set_fontsize(fontsize)
        ax.yaxis.label.set_fontsize(fontsize)
        if logx:
            ax.set_xscale('log')
        if logy:
            ax.set_yscale('log')
        if not defer_limits:
            apply_plot_limits(ax, xmin, xmax, xstep, ymin, ymax, ystep)
        if kind == 'scatter' and legend:
            ax.legend()
    for text in figure.findobj(match=Text):
        text.set_fontfamily(font_families(text.get_fontfamily()))
    return figure


def apply_plot_limits(ax, xmin, xmax, xstep, ymin, ymax, ystep):
    from matplotlib.ticker import MultipleLocator

    for axis, set_limits, get_limits, lower, upper, step in (
        (ax.xaxis, ax.set_xlim, ax.get_xlim, xmin, xmax, xstep),
        (ax.yaxis, ax.set_ylim, ax.get_ylim, ymin, ymax, ystep),
    ):
        if lower is not None or upper is not None:
            set_limits(lower, upper)
        if step is not None:
            lo, hi = get_limits()
            if abs(hi - lo) / step > 200:
                raise ValueError('刻度过密（超过 200 个间隔），请增大间隔或缩小坐标轴范围。')
            axis.set_major_locator(MultipleLocator(step))
