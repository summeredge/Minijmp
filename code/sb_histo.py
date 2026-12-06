import numpy as np
from chart_style import style_axes, font_families


def add_fig_legend_best_loc(ax, fig):
    fig.legend(loc='outside upper right',
               prop={'family': font_families(['DejaVu Sans'])})
    return


def histo_xy(xlabel=None, x_max=None, x_min=None, grid=False,
             ylabel=None, y_max=None, y_min=None,
             ax_margin=0.1, ax=None, **kwargs):

    if ax is None:
        from matplotlib import pyplot as plt

        fig, ax = plt.subplots(layout="constrained")
    from seaborn import histplot

    histplot(ax=ax, zorder=2, **kwargs)
    if y_max is not None:
        ax.set_ylim(top=y_max)
    if y_min is not None:
        ax.set_ylim(bottom=y_min)
    if x_max is not None:
        ax.set_xlim(right=x_max)
    if x_min is not None:
        ax.set_xlim(left=x_min)
    if ylabel is not None:
        ax.set_ylabel(ylabel)
    if xlabel is not None:
        ax.set_xlabel(xlabel)
    if grid:
        ax.grid(grid, zorder=1)
    style_axes(ax)
    return


def histo_full(xlabel=None, x_max=None, x_min=None, grid=False,
               ax_margin=0.1, ax=None, **kwargs):

    if ax is None:
        from matplotlib import pyplot as plt

        fig, ax = plt.subplots(layout="constrained")
    from seaborn import histplot

    histplot(ax=ax, zorder=2, **kwargs)
    if x_max is not None:
        ax.set_xlim(right=x_max)
    if x_min is not None:
        ax.set_xlim(left=x_min)
    if xlabel is not None:
        ax.set_xlabel(xlabel)
    if grid:
        ax.grid(grid, zorder=1)
    style_axes(ax)
    return


def histo_n_fit(df=None, xkey=None,
                xlabel=None, x_max=None, x_min=None,
                bins='auto', binwidth=None,
                stat='count', rv=None, ax=None, fig=None,
                ax_margin=0.1, legend=False, grid=False,
                fill_color='lightblue', edge_color='k',
                fit_color='k'
                ):
    if df is None or xkey is None:
        return

    if ax is None:
        from matplotlib import pyplot as plt

        fig, ax = plt.subplots(layout="constrained")

    fig = ax.figure
    x = list(df[xkey].dropna())
    if x_min is None:
        x_min = min(x) - (max(x) - min(x)) * ax_margin
    if x_max is None:
        x_max = max(x) + (max(x) - min(x)) * ax_margin
    ax.set_xlim(left=x_min, right=x_max)
    if grid:
        ax.grid(grid, zorder=1)

    label = xkey if xlabel is None else xlabel
    use_count_hist = (rv is None and stat == 'count' and binwidth is None
                      and df[xkey].dtype.kind == 'f' and isinstance(bins, (str, int, np.integer))
                      and ax.get_xscale() == 'linear')
    if use_count_hist:
        # Seaborn uses NumPy's edges and then counts over the same uniform range.
        edges = np.histogram_bin_edges(x, bins=bins)
        ax.hist(x, bins=len(edges) - 1, range=(edges[0], edges[-1]),
                zorder=2, color=fill_color, edgecolor=edge_color, linewidth=1,
                label=label, alpha=.75)
        ax.set_ylabel('Count')
    else:
        from seaborn import histplot

        histplot(data=df, x=xkey, ax=ax, zorder=2,
                 color=fill_color, edgecolor=edge_color, linewidth=1,
                 stat=stat, bins=bins, binwidth=binwidth, legend=False, label=label)
        if rv is not None:
            ax2 = ax.twinx()
            histplot(data=df, x=xkey, ax=ax2, alpha=0, edgecolor=None,
                     stat='density', bins=bins, binwidth=binwidth, legend=False)
            rvx = np.linspace(x_min, x_max, 100)
            rvy = rv.pdf(rvx)
            ax2.plot(rvx, rvy, color=fit_color, linewidth=2, label=f"拟合分布 ({rv.dist.name})",
                     zorder=3)
            ax2.set_ylabel("Density")
            style_axes(ax2)
    ax.set_xlabel(label)

    if legend:
        add_fig_legend_best_loc(ax=ax, fig=fig)

    style_axes(ax)
    return
