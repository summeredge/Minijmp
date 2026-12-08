"""混料图形的 GUI 无关 Matplotlib 渲染。"""

import numpy as np
from matplotlib import font_manager

from doe_mixture_analysis import analyze_mixture
from doe_mixture_constraints import MixtureConstraintError
from doe_mixture_plots import grid_triangulation, overlay_grid, simplex_grid, ternary_xy, trace_series


def plot_mixture(figure, frame, metadata, doe_metadata, response, kind, reference, conditions,
                 degree, terms, component, axes, limits):
    spec = metadata['spec']
    components = [item['component_id'] for item in spec['components']]
    if len(components) < 3 and kind != 'Trace':
        raise MixtureConstraintError(
            '双组分混料只有一维可行曲线；请使用 Trace 图，'
            '等高线、曲面和叠加等高线需要至少三个组分。')
    if len(components) == 3 or not all(axes):
        axes = tuple(components[:2])
    component = component or components[0]
    from chart_style import font_families
    font = font_manager.FontProperties(family=font_families('Microsoft YaHei'))
    if kind == 'Trace':
        status = ''
        result = analyze_mixture(frame, metadata, response,
                                 terms=terms, degree=degree,
                                 doe_metadata=doe_metadata)
        trace = trace_series(result['spec'], result['model'], result['coefficients'],
                             reference, component, steps=41,
                             conditions=conditions)
        axis = figure.add_subplot(111)
        values = [point[component] for point in trace['points']]
        axis.plot(values, trace['values'], marker='o')
        axis.axvline(reference[component], color='gray', ls='--')
        axis.set_xlabel(f'{component} 实际比例')
        axis.set_ylabel(f"响应 {response}")
        axis.set_title(f"Trace Plot：{trace['rule']}；跳过 {trace['skipped']} 个不可行点")
        _apply_font(axis, font)
    elif kind == '叠加等高线':
        analyses = [analyze_mixture(frame, metadata, name,
                                    terms=terms, degree=degree,
                                    doe_metadata=doe_metadata)
                    for name in spec['response_names']]
        overlay = overlay_grid(analyses[0]['spec'],
                               [item['model'] for item in analyses],
                               [item['coefficients'] for item in analyses],
                               limits, axes=axes,
                               reference=reference, steps=31,
                               conditions=conditions)
        axis = figure.add_subplot(111)
        grid = overlay['grid']
        values = overlay['intersection'].astype(float)
        if overlay['empty']:
            axis.text(0.5, 0.5, '可行交集为空', ha='center', va='center',
                      fontproperties=font, transform=axis.transAxes)
            status = '多个响应区间没有共同可行区域'
        else:
            triangulation = grid_triangulation(grid)
            mask = triangulation.mask | ~overlay['intersection'][triangulation.triangles].all(axis=1)
            if not mask.all():
                triangulation.set_mask(mask)
                axis.tricontourf(triangulation, values, levels=[0.5, 1.5], colors=['#8fb8a8'])
            isolated = overlay['intersection'].copy()
            isolated[triangulation.triangles[~mask].ravel()] = False
            if isolated.any():
                x, y = grid['xy'][isolated].T
                axis.scatter(x, y, color='#8fb8a8', zorder=3)
            status = (f"可行交集包含 {overlay['count']} 个网格点；"
                            + '；'.join(f'{key}={value:g}'
                                       for key, value in conditions.items()))
        axis.set_title('叠加等高线可行交集', fontproperties=font)
        if len(spec['components']) == 3:
            axis.set_aspect('equal')
            axis.axis('off')
            _ternary_frame(axis, grid, font)
        else:
            axis.set_xlabel(f"{axes[0]} 比例", fontproperties=font)
            axis.set_ylabel(f"{axes[1]} 比例", fontproperties=font)
    else:
        result = analyze_mixture(frame, metadata, response,
                                 terms=terms, degree=degree,
                                 doe_metadata=doe_metadata)
        grid = simplex_grid(result['spec'], result['model'], result['coefficients'],
                            axes=axes,
                            reference=reference, steps=31, conditions=conditions)
        values = np.where(grid['feasible'], grid['values'], np.nan)
        if kind == '等高线':
            axis = figure.add_subplot(111)
            axis.tricontourf(grid_triangulation(grid), values, levels=20)
            axis.set_title(f"混料等高线：响应 {response}", fontproperties=font)
            if len(spec['components']) == 3:
                axis.set_aspect('equal')
                axis.axis('off')
                _ternary_frame(axis, grid, font)
            else:
                axis.set_xlabel(f"{axes[0]} 比例", fontproperties=font)
                axis.set_ylabel(f"{axes[1]} 比例", fontproperties=font)
        else:
            axis = figure.add_subplot(111, projection='3d')
            axis.plot_trisurf(grid_triangulation(grid),
                              np.nan_to_num(values), cmap='viridis')
            axis.set_title(f"混料曲面：响应 {response}", fontproperties=font)
            axis.set_xlabel('B + 0.5C' if len(spec['components']) == 3
                            else f"{axes[0]} 比例")
            axis.set_ylabel('0.866C' if len(spec['components']) == 3
                            else f"{axes[1]} 比例")
            _apply_font(axis, font)
            axis.set_zlabel('预测响应')
        status = f"合法切片步数 {grid['steps']}；剩余比例 {grid['remaining']:.6g}"
    figure.tight_layout()
    return status


def _apply_font(axis, font):
    for label in (*axis.get_xticklabels(), *axis.get_yticklabels()):
        label.set_fontproperties(font)
    if hasattr(axis, 'get_zticks'):
        for label in axis.get_zticklabels():
            label.set_fontproperties(font)
        axis.zaxis.label.set_fontproperties(font)
    axis.xaxis.label.set_fontproperties(font)
    axis.yaxis.label.set_fontproperties(font)
    axis.title.set_fontproperties(font)

def _ternary_frame(axis, grid, font):
    for point, label in zip(([1, 0, 0], [0, 1, 0], [0, 0, 1]), ('A', 'B', 'C')):
        x, y = ternary_xy(point)
        axis.text(x, y, label, fontproperties=font, ha='center', va='center')
    corners = [ternary_xy(point) for point in ([1, 0, 0], [0, 1, 0], [0, 0, 1], [1, 0, 0])]
    axis.plot([item[0] for item in corners], [item[1] for item in corners], color='black')
