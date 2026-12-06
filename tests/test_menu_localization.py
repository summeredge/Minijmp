import re
from types import SimpleNamespace

import pytest
from unittest.mock import Mock

import pandas as pd

from MiniJMP import Minijmp
from modified_table import MTable
from pandastable_local.data import TableModel


CASCADES = ['文件', '编辑', '视图', '工作表', '数据', '计算', '统计', '质量', '图形', '帮助']


@pytest.fixture
def app(tk_root, monkeypatch):
    monkeypatch.setattr(Minijmp, 'start_logging', lambda self: None)
    previous = set(tk_root.winfo_children())
    created = Minijmp(parent=tk_root)
    try:
        yield created
    finally:
        tk_root.configure(menu='')
        for widget in set(tk_root.winfo_children()) - previous:
            widget.destroy()


def read_menu(menu):
    """Every non-tearoff entry as (index, type, label)."""

    last = menu.index('end')
    if last is None:
        return []
    out = []
    for i in range(last + 1):
        kind = menu.type(i)
        if kind in ('separator', 'tearoff'):
            label = ''
        else:
            label = menu.entrycget(i, 'label')
        out.append((i, kind, label))
    return out


def labels(menu):
    return [label for kind, label in
            ((t, l) for _, t, l in read_menu(menu)) if kind == 'command']


def is_chinese_label(text):
    """Fixed menu text must be Chinese, apart from kept abbreviations.

    Latin runs that are part of a shortcut hint (Ctrl+Z, Del) or a kept
    statistical abbreviation (Cpk, I-MR, Xbar-R, R&R, ...) are allowed.
    """

    kept = ('PI', 'CSV', 'Excel', 'PDF', 'SPC', 'DOE', 'Cpk', 'R&R', 'I-MR', 'Del',
            'MR', 'NP', 'Xbar-R', 'Xbar-S', 'hdf5', 'Logistic', 'PLS', 'Box-Cox',
            'Box-Behnken', 'Plackett–Burman', 'DSD', 'Johnson', 'Sixpack',
            'Taguchi', 'Xbar', 'K-means', 'Wilcoxon', 'Mann–Whitney',
            'Kruskal–Wallis', 'Mood', 'Friedman')
    single = set('PCUtZVCFDIRS')
    if not any('一' <= ch <= '鿿' for ch in text):
        return False
    stripped = text
    for token in kept:
        stripped = stripped.replace(token, '')
    stripped = stripped.replace('Ctrl', '')
    for word in re.findall(r'[A-Za-z]+', stripped):
        if word not in single:
            return False
    return True


def pulldown(app, path):
    menu = app.menu
    for part in path.split(' → '):
        menu = menu.nametowidget(menu.entrycget(part, 'menu'))
    return menu


def menu_commands(menu):
    for index, kind, label in read_menu(menu):
        if kind == 'cascade':
            yield from menu_commands(menu.nametowidget(menu.entrycget(index, 'menu')))
        elif kind == 'command':
            yield menu, index, label.strip()


def test_menu_bar_shows_only_chinese_top_level_menus(app):
    menubar = app.menu
    shown = [label for _, kind, label in read_menu(menubar)
             if kind == 'cascade']
    assert shown == CASCADES
    for label in shown:
        assert any('一' <= ch <= '鿿' for ch in label), label


def test_every_pulldown_entry_is_chinese(app):
    for cascade in CASCADES:
        for _, index, text in menu_commands(pulldown(app, cascade)):
            assert is_chinese_label(text), (cascade, index, text)


EXPECTED_LAYOUT = {
    '文件': ['新建项目', '打开项目', '保存', '另存为', '导入', '导出工作表', '退出'],
    '视图': ['放大', '缩小', '列宽自动换行', 'sep', '深色主题', '浅色主题', '查看统计结果', '分析导航'],
    '数据': ['数据清洗', '类型转换', '筛选与拆分', '列操作与排序', '汇总与重整',
             '时间戳与采样周期检查', '时序预处理', '表格信息', '表格转换为文本'],
    '计算': ['列公式', '应用函数', '数值变换', '滚动窗口、扩展窗口与移位',
             '从列随机抽样', '生成随机数据', '概率分布'],
    '统计': ['统计分析指南', '基本统计', '相关分析', '回归分析', '假设检验', '方差分析', '非参数检验',
             '等效性检验', '多变量分析', '时间序列分析', '功效与样本量', '试验设计（DOE）'],
    '统计 → 试验设计（DOE）': ['因子设计', '响应面设计', '筛选设计', '混料设计',
                            'Taguchi 设计', '自定义设计', '设计管理', '设计分析'],
    '质量': ['测量系统分析', '过程能力分析', '控制图', '容差区间', '六西格玛质量指标', '质量工具'],
    '质量 → 控制图': ['单值控制图', '子组控制图', '计数控制图', '高级控制图'],
    '图形': ['通用绘图器', '多图布局', 'sep', '分布图', '分类图', '关系图', '趋势图', '概率图',
             '等值线与三维图', '图形管理'],
    '图形 → 图形管理': ['保存图形', '清除图形', 'PDF 报告'],
    '帮助': ['帮助文档', '查看错误日志', '打印数据框', '关于'],
}


@pytest.mark.parametrize('cascade', sorted(EXPECTED_LAYOUT))
def test_pulldown_shows_expected_groups_in_order(app, cascade):
    menu = pulldown(app, cascade)
    layout = ['sep' if kind == 'separator' else label.strip()
              for _, kind, label in read_menu(menu)]
    assert layout == EXPECTED_LAYOUT[cascade]


# (cascade, label, table method, keyword arguments the table must receive)
COMMANDS = [
    ('文件', '新建项目', 'new_file', {}),
    ('文件', '打开项目', 'load_file', {}),
    ('文件 → 导入', '导入 CSV', 'import_csv', {}),
    ('文件 → 导入', '高级导入', 'import_csv', {'advanced': True}),
    ('文件 → 导入', '导入 Excel', 'load_excel', {}),
    ('文件', '导出工作表', 'export_sheet', {}),
    ('编辑', '重做', 'redo', {}),
    ('编辑', '粘贴（含表头）', 'paste_header', {}),
    ('编辑', '清除所选 (Del)', 'clearData', {}),
    ('视图', '放大', 'zoomIn', {}),
    ('视图', '深色主题', 'setTheme', {'name': 'dark'}),
    ('数据 → 筛选与拆分', '筛选行', 'queryBar', {}),
    ('数据', '表格信息', 'showInfo', {}),
]


@pytest.mark.parametrize('cascade,label,method,expected', COMMANDS)
def test_translated_item_invokes_its_original_command(
        app, monkeypatch, cascade, label, method, expected):
    sentinel = Mock()
    if method in ('new_file', 'load_file', 'import_csv', 'load_excel', 'export_sheet'):
        monkeypatch.setattr(app, method, sentinel)
        app.createMenuBar()
    else:
        monkeypatch.setattr(app.table, method, sentinel)
    menu = pulldown(app, cascade)
    index = next(i for i, kind, text in read_menu(menu)
                 if kind == 'command' and text.strip() == label)
    menu.invoke(index)
    sentinel.assert_called_once_with(**expected)


@pytest.mark.parametrize('module,class_name,cascade,label', [
    ('regression_dialog', 'RegressionDialog', '统计 → 回归分析', '完整回归分析'),
    ('pca_dialog', 'PCADialog', '统计 → 多变量分析', '主成分分析'),
    ('advanced_time_series_dialog', 'TimeSeriesAnalysisDialog', '统计', '时间序列分析'),
    ('advanced_spc_dialog', 'AdvancedSPCDialog', '质量 → 控制图 → 高级控制图', '高级 SPC 控制图'),
])
def test_advanced_analysis_menu_uses_current_sheet_and_lazy_dialog(
        app, monkeypatch, module, class_name, cascade, label):
    import sys

    dialog = Mock()
    monkeypatch.setitem(sys.modules, module, SimpleNamespace(**{class_name: dialog}))
    menu = pulldown(app, cascade)
    for values in ([1, 2], [3, 4]):
        table = app.addSheet(dataframe=pd.DataFrame({'x': values}))
        menu.invoke(next(i for i, kind, text in read_menu(menu)
                         if kind == 'command' and text.strip() == label))
        expected = {'model': 'OLS'} if module == 'regression_dialog' else {}
        dialog.assert_called_once_with(parent=table, df=table.model.df, app=app, **expected)
        dialog.reset_mock()


@pytest.mark.parametrize('label,model', [
    ('泊松回归', 'Poisson'), ('名义多分类 Logistic 回归', 'Nominal'),
    ('有序 Logistic 回归', 'Ordinal'), ('偏最小二乘回归（PLS）', 'PLS'),
])
def test_extended_regression_menu_presets_model_on_current_sheet(app, monkeypatch, label, model):
    import sys

    dialog = Mock()
    monkeypatch.setitem(sys.modules, 'regression_dialog', SimpleNamespace(RegressionDialog=dialog))
    menu = pulldown(app, '统计 → 回归分析')
    for values in ([1, 2], [3, 4]):
        table = app.addSheet(dataframe=pd.DataFrame({'Y': values}))
        menu.invoke(next(i for i, kind, text in read_menu(menu)
                         if kind == 'command' and text.strip() == label))
        dialog.assert_called_once_with(parent=table, df=table.model.df, app=app, model=model)
        dialog.reset_mock()


@pytest.mark.parametrize('label,kind', [('帕累托图', 'pareto'), ('运行图', 'run_chart'), ('因果图', 'cause_effect'),
                                      ('多变异图', 'multi_vari'), ('属性一致性分析', 'attribute_agreement')])
def test_quality_tools_menu_uses_current_sheet(app, monkeypatch, label, kind):
    import sys
    dialog = Mock()
    monkeypatch.setitem(sys.modules, 'quality_tools_dialog', SimpleNamespace(QualityToolsDialog=dialog))
    group = '测量系统分析' if kind == 'attribute_agreement' else '质量工具'
    menu = pulldown(app, f'质量 → {group}')
    for values in ([1, 2], [3, 4]):
        table = app.addSheet(dataframe=pd.DataFrame({'x': values}))
        menu.invoke(next(i for i, typ, text in read_menu(menu) if typ == 'command' and text.strip() == label))
        dialog.assert_called_once_with(table, table.model.df, app, kind=kind)
        dialog.reset_mock()


@pytest.fixture
def unposted(monkeypatch):
    """Keep popupMenu from posting a real menu that would block the test."""

    import tkinter as tk
    monkeypatch.setattr(tk.Menu, 'post', lambda self, *args: None)
    monkeypatch.setattr(tk.Menu, 'focus_set', lambda self: None)


def test_cell_popup_menu_is_chinese_and_keeps_submenus(app, unposted):
    table = app.table
    table.model.df = pd.DataFrame({'x': [1, 2, 3], 'y': [4, 5, 6]})
    table.redraw()
    table.prevdf = [table.model.df.copy()]
    table.prevdf_end = 1
    event = SimpleNamespace(x=table.col_positions[0] + 5,
                            y=table.y_start + 5,
                            x_root=0, y_root=0)
    menu = table.popupMenu(event, rows=[0, 1], cols=[0])
    try:
        shown = [text for _, kind, text in read_menu(menu)
                 if kind in ('command', 'cascade')]
        assert shown == ['复制', '粘贴', '撤销', '向下填充', '清除数据',
                         '设置颜色', '全选', '筛选行', '显示为文本',
                         '表格信息', '首选项',
                         '文件', '编辑', '图形', '表格']
        for label in shown:
            assert any('一' <= ch <= '鿿' for ch in label), label
        submenus = {}
        for i, kind, text in read_menu(menu):
            if kind == 'cascade':
                child = menu.nametowidget(menu.entrycget(i, 'menu'))
                submenus[text] = [label for _, k, label in read_menu(child)
                                  if k == 'command']
        assert submenus == {
            '文件': ['打开', '导入文本/CSV', '导入 hdf5', '保存', '另存为', '导出'],
            '编辑': ['撤销上次更改', '复制整表', '查找/替换'],
            '图形': ['绘制所选', '隐藏图形', '显示图形'],
            '表格': ['表格转换为文本', '清理数据', '清除格式'],
        }
    finally:
        menu.destroy()


def test_column_header_popup_menu_is_chinese(app, unposted):
    table = app.table
    table.model.df = pd.DataFrame({'零件': [1, 2], '尺寸': [3, 4]})
    table.redraw()
    table.setSelectedCol(0)
    header = table.colheader
    event = SimpleNamespace(x=20, y=5, x_root=0, y_root=0)
    menu = header.popupMenu(event)
    try:
        shown = [text for _, kind, text in read_menu(menu)
                 if kind == 'command']
        assert shown == ['按 零件 升序排序全表 ↓', '按 零件 降序排序全表 ↑',
                         '复制整列', '粘贴整列', '删除列', '重命名列',
                         '添加列', '设置对齐方式',
                         '填充数据', '设置数据类型']
        menu.invoke(1)
        assert table.model.df['零件'].tolist() == [2, 1]
        menu.invoke(0)
        assert table.model.df['零件'].tolist() == [1, 2]
    finally:
        menu.destroy()


def test_row_header_popup_menu_is_chinese(app, unposted):
    table = app.table
    table.model.df = pd.DataFrame({'x': [1, 2, 3]})
    table.redraw()
    event = SimpleNamespace(x=5, y=table.y_start + 5, x_root=0, y_root=0)
    menu = table.rowheader.popupMenu(event, outside=1)
    try:
        shown = [text for _, kind, text in read_menu(menu)
                 if kind == 'command']
        assert shown == ['按索引排序', '重置索引', '显示/隐藏索引', '重命名索引',
                         '复制索引到列', '在此处插入行', '在末尾添加行',
                         '删除行', '复制行', '复制整行', '粘贴整行']
    finally:
        menu.destroy()


def test_formula_context_submenu_and_calculator_window(app, unposted, monkeypatch):
    from worksheet_formulas import CalculatorDialog

    table = app.table
    table.model.df = pd.DataFrame({'C1': [2.], 'C2': [4.]})
    table.redraw()
    labels = []
    monkeypatch.setattr(CalculatorDialog, '__init__', lambda self, *a, **k: labels.append(a[1:]))
    table.handle_right_click(SimpleNamespace(x=20, y=table.y_start + 5, x_root=0, y_root=0))
    menu = table.rightmenu
    formula_index = next(i for i, kind, text in read_menu(menu)
                         if kind == 'cascade' and text == '公式')
    submenu = menu.nametowidget(menu.entrycget(formula_index, 'menu'))
    assert [text for _, kind, text in read_menu(submenu)
            if kind in ('command', 'checkbutton')] == [
                '向列分配公式', '编辑列公式', '查看列公式', '删除列公式',
                '自动计算所有公式', '立即计算所有公式']
    submenu.invoke(0)
    assert labels == [(0,)]
    menu.destroy()


def test_stored_plot_history_menu_stays_usable(app):
    """Fixed 图形 entries survive adding and clearing the dynamic history."""

    menu = pulldown(app, '图形')
    before = read_menu(menu)
    app.plots['图一'] = Mock()
    app.plots['图二'] = Mock()
    for name in ('图一', '图二'):
        app._add_stored_plot_menu(name)
    assert read_menu(menu)[:-2] == before
    assert labels(menu)[-2:] == ['图一', '图二']
    app.updatePlotsMenu()
    assert read_menu(menu) == before
    app.updatePlotsMenu()
    assert read_menu(menu) == before
    assert app.plots == {}


def test_dynamic_column_label_uses_chinese_suffix(app, unposted):
    table = app.table
    table.model.df = pd.DataFrame({name: [1] for name in ['a', 'b', 'c', 'd']})
    table.redraw()
    table.multiplecollist = [0, 1, 2, 3]
    header = table.colheader
    event = SimpleNamespace(x=20, y=5, x_root=0, y_root=0)
    menu = header.popupMenu(event)
    try:
        shown = [text for _, kind, text in read_menu(menu) if kind == 'command']
        assert shown[0] == '按 a,b+2 其他列 升序排序全表 ↓'
    finally:
        menu.destroy()


@pytest.mark.parametrize('label,method', [
    ('查看错误日志', 'showErrorLog'), ('打印数据框', 'printDF'), ('关于', 'about'),
])
def test_help_commands_keep_their_callbacks(app, monkeypatch, label, method):
    command = Mock()
    monkeypatch.setattr(app, method, command)
    app.createMenuBar()
    menu = pulldown(app, '帮助')
    menu.invoke(next(i for i, kind, text in read_menu(menu) if text.strip() == label))
    command.assert_called_once_with()


def test_offline_help_menu_and_f1_open_home(app, monkeypatch):
    command = Mock()
    monkeypatch.setattr('MiniJMP.open_help', command)
    menu = pulldown(app, '帮助')
    menu.invoke(0)
    command.assert_called_once_with(parent=app.main)
    command.reset_mock()
    script = app.main.bind('<F1>')
    # Invoke the registered Tcl binding even when the window lacks keyboard focus.
    callback = script.split('[', 1)[1].split()[0]
    app.main.tk.call(callback, *(['0'] * 19))
    command.assert_called_once_with(parent=app.main)



def test_translation_inventory_matches_live_menus(app):
    from pathlib import Path

    inventory = (Path(__file__).resolve().parents[1] / 'docs/MENU_TRANSLATION.md').read_text(encoding='utf-8')
    main_menus = inventory.split('## 单元格右键菜单', 1)[0]
    paths = [line[2:] for line in main_menus.splitlines() if line.startswith('- ')]
    for cascade in CASCADES:
        actual = [label for _, _, label in menu_commands(pulldown(app, cascade))]
        documented = [path.split(' → ')[-1] for path in paths if path.startswith(cascade + ' → ')]
        assert actual == documented, cascade
    for path in paths:
        cascade, label = path.rsplit(' → ', 1)
        assert label in [text.strip() for text in labels(pulldown(app, cascade))]


@pytest.mark.parametrize('topic,cascade,label', [
    ('files.csv_import', '文件 → 导入', '导入 CSV'),
    ('files.csv_advanced_import', '文件 → 导入', '高级导入'),
    ('files.pi_import', '文件 → 导入', '导入 PI 数据'),
    ('files.csv_export', '文件', '导出工作表'),
    ('stats.describe', '统计 → 基本统计', '描述性统计'),
    ('stats.advanced_regression', '统计 → 回归分析', '完整回归分析'),
    ('stats.ca', '统计 → 多变量分析', '简单对应分析'),
    ('stats.mca', '统计 → 多变量分析', '多重对应分析'),
    ('stats.discriminant', '统计 → 多变量分析', '判别分析'),
    ('stats.factor', '统计 → 多变量分析', '因子分析'),
    ('stats.kmeans', '统计 → 多变量分析', 'K-means 聚类'),
    ('stats.cluster_observations', '统计 → 多变量分析', '观测聚类'),
    ('stats.cluster_variables', '统计 → 多变量分析', '变量聚类'),
    ('stats.pca', '统计 → 多变量分析', '主成分分析'),
    ('stats.time_series_analysis', '统计', '时间序列分析'),
    ('stats.fit_distribution', '图形 → 分布图', '直方图与分布拟合'),
    ('plots.plot_wizard', '图形', '通用绘图器'),
    ('plots.store_plot', '图形 → 图形管理', '保存图形'),
    ('plots.clear_plots', '图形 → 图形管理', '清除图形'),
    ('plots.pdf_report', '图形 → 图形管理', 'PDF 报告'),
    ('plots.graph_layout', '图形', '多图布局'),
    ('plots.histogram_fit', '统计 → 基本统计', '分布拟合'),
])
def test_help_operation_paths_match_live_menu_labels(app, topic, cascade, label):
    import json
    from tools.build_help_index import build_search_index

    index = json.loads(build_search_index().split(' = ', 1)[1].rstrip()[:-1])
    body = next(item['text'] for item in index if item['id'] == topic)
    assert label in [text.strip() for text in labels(pulldown(app, cascade))]
    assert cascade + ' → ' + label in body



def test_graph_help_directory_and_headings_match_live_menu(app):
    from html import unescape
    from pathlib import Path

    page = (Path(__file__).resolve().parents[1] / 'help/pages/graphs.html').read_text(encoding='utf-8')
    actual = [label for _, _, label in menu_commands(pulldown(app, '图形'))]
    directory = [unescape(text) for text in re.findall(r'<a href="#plots\.[^"]+">([^<]+)</a>', page)]
    headings = [unescape(text) for text in re.findall(r'<h2>([^<]+)</h2>', page) if text != '目录']
    assert directory == headings
    assert directory == actual


@pytest.mark.parametrize("kind,columns", [
    ("sign", ("x",)), ("wilcoxon", ("x",)), ("mann", ("x", "y")),
    ("kruskal", ("x", "y")), ("mood", ("x", "y")),
    ("friedman", ("x",)), ("runs", ("x",)),
])
def test_nonparametric_menu_publishes_report(app, monkeypatch, kind, columns):
    from sample_test_dialog import NONPARAMETRIC_TITLES
    from stat_table import StatTable

    app.table.model.df = pd.DataFrame({
        "x": [1., 2., 3., 4., 6., 5.], "y": [3., 4., 5., 8., 9., 10.],
        "t": ["A", "B", "C"] * 2, "b": [1, 1, 1, 2, 2, 2],
    })
    reports = []
    dialogs = []
    monkeypatch.setattr(app, "print", lambda report, **kw: reports.append(report))
    open_dialog = app.nonparametric
    monkeypatch.setattr(app, "nonparametric", lambda key: dialogs.append(open_dialog(key)))
    stats_menu = pulldown(app, "统计")
    menu = stats_menu.nametowidget(stats_menu.entrycget("非参数检验", "menu"))
    menu.invoke(NONPARAMETRIC_TITLES[kind])
    dialog = dialogs[0]
    dialog.samples.selection_clear(0, "end")
    for i, column in enumerate(dialog.samples.get(0, "end")):
        if column in columns:
            dialog.samples.selection_set(i)
    if hasattr(dialog, "group"):
        dialog.group.set("t" if kind == "friedman" else "")
    if kind == "friedman":
        dialog.block.set("b")
    dialog.ok()
    assert any(isinstance(report, StatTable) and report.title == NONPARAMETRIC_TITLES[kind]
               for report in reports)


def test_project_worksheet_merge_preview_cancel_and_confirm(app, monkeypatch):
    left = app.addSheet("左源", pd.DataFrame({"键": [1, 1, 2], "值": [2, 3, 4]}))
    right = app.addSheet("右源", pd.DataFrame({"键": [1, 1, 3], "值": [5, 6, 7]}))
    left.model.df.attrs["description"] = "来源属性"
    sources = [table.model.df.copy(deep=True) for table in (left, right)]
    opened = []
    # createPulldown captures the bound callback, so capture the actual dialog constructor.
    import worksheet_merge_dialog as worksheet_merge
    constructor = worksheet_merge.WorksheetMergeDialog

    def capture(owner):
        opened.append(constructor(owner))

    monkeypatch.setattr(worksheet_merge, "WorksheetMergeDialog", capture)
    count = len(app.sheets)
    menu = pulldown(app, "工作表")
    for accept in (False, True):
        menu.invoke(next(i for i, _, label in read_menu(menu) if label.strip() == "合并项目工作表"))
        dialog = opened[-1]
        for i, name in enumerate(("左源", "右源")):
            dialog.source[i].set(name)
            dialog._source_changed(i)
            dialog.key_boxes[i].selection_set(0)
        dialog.preview()
        assert len(dialog.grid.get_children()) == 6
        assert len(app.sheets) == count
        if accept:
            dialog.confirm_button.invoke()
        else:
            dialog.main.event_generate("<Escape>")
            if dialog.main.winfo_exists():
                dialog.main.destroy()
            assert len(app.sheets) == count
    result = app.getCurrentTable().model.df
    assert result.shape == (6, 4) and not result.attrs
    for table, source in zip((left, right), sources):
        pd.testing.assert_frame_equal(table.model.df, source)
        assert table.model.df.attrs == source.attrs


def test_variance_ratio_command_publishes_reports(app, monkeypatch):
    import sample_test_dialog
    from stat_table import StatTable

    app.table.model.df = pd.DataFrame({"x": [1., 2., 3., 5., 9., 10.],
                                       "y": [1., 4., 8., 10., 12., 13.]})
    reports = []
    opened = []
    monkeypatch.setattr(app, "print", lambda report, **kw: reports.append(report))
    constructor = sample_test_dialog.VarianceRatioDialog

    def capture(*args):
        opened.append(constructor(*args))

    monkeypatch.setattr(sample_test_dialog, "VarianceRatioDialog", capture)
    menu = pulldown(app, "统计 → 假设检验")
    menu.invoke(next(i for i, _, label in read_menu(menu) if label.strip() == "双样本离散度检验"))
    dialog = opened[0]
    dialog.first.set("x")
    dialog.second.set("y")
    dialog.method.set("Bonett")
    dialog.direction.set("左侧")
    dialog.ok()
    tables = [report for report in reports if isinstance(report, StatTable)]
    assert [report.title for report in tables] == ["样本离散度", "双样本离散度检验"]


@pytest.mark.parametrize("kind", ["one", "independent", "paired"])
def test_equivalence_menu_reports_and_interval_plot(app, monkeypatch, kind):
    from sample_test_dialog import EQUIVALENCE_TITLES
    from stat_table import StatTable

    app.table.model.df = pd.DataFrame({"x": [1., 3., 5., 6., 7.],
                                       "y": [1.2, 3.5, 5.1, 6.3, 7.2]})
    reports, opened = [], []
    monkeypatch.setattr(app, "print", lambda report, **kwargs: reports.append(report))
    original = app.equivalence
    monkeypatch.setattr(app, "equivalence", lambda key: opened.append(original(key)))
    stats_menu = pulldown(app, "统计")
    menu = stats_menu.nametowidget(stats_menu.entrycget("等效性检验", "menu"))
    menu.invoke(EQUIVALENCE_TITLES[kind])
    dialog = opened[0]
    dialog.first.set("x")
    if kind != "one":
        dialog.second.set("y")
    dialog.lower.set("-1")
    dialog.upper.set("9")
    dialog.ok()
    assert [item.title for item in reports if isinstance(item, StatTable)] == [
        "等效性单侧检验", "等效性区间及结论"
    ]
    viewer = app.table.pf
    try:
        assert "90.0%" in viewer.fig.axes[0].get_title()
        assert len(viewer.fig.axes[0].containers) == 1
    finally:
        viewer.close()


@pytest.mark.parametrize("kind,mode", [("Xbar", "fixed"), ("R", "id"), ("S", "wide"), ("中位数", "fixed")])
def test_independent_subgroup_chart_menu_report_and_export(app, monkeypatch, tmp_path, kind, mode):
    import ctrlchart_dialog
    from stat_table import StatTable

    app.table.model.df = pd.DataFrame({
        "x": range(1, 13), "id": ["a"]*3 + ["b"]*4 + ["c"]*5,
        "m1": pd.array([1, 2, 3]+[None]*9, dtype="Int64"),
        "m2": [2, 4, 6]+[None]*9, "m3": [3, None, 9]+[None]*9,
    })
    opened = []
    original = ctrlchart_dialog.SubgroupChartDialog

    def capture(*args):
        opened.append(original(*args))
        return opened[-1]

    monkeypatch.setattr(ctrlchart_dialog, "SubgroupChartDialog", capture)
    menu = pulldown(app, "质量 → 控制图 → 子组控制图")
    label_expected = "中位数控制图" if kind == "中位数" else f"控制图 {kind}"
    menu.invoke(next(i for i, _, label in read_menu(menu) if label.strip() == label_expected))
    dialog = opened[0]
    dialog.wide.selection_clear(0, "end")
    dialog.xvar.set("x")
    dialog.gid.set("id" if mode == "id" else "")
    dialog.gsize.set("3" if mode == "fixed" else "")
    if mode == "wide":
        for i, col in enumerate(dialog.wide.get(0, "end")):
            if col in ("m1", "m2", "m3"):
                dialog.wide.selection_set(i)
    dialog.run_analysis()
    viewer = app.table.pf
    try:
        expected_title = '中位数控制图' if kind == '中位数' else kind
        assert len(viewer.fig.axes) == 1 and viewer.fig.axes[0].get_title() == expected_title
        tables = [b.table for b in app.table.tOut.table_blocks if isinstance(b.table, StatTable)]
        assert len(tables[0].values) == 1
        expected = {"fixed": [3, 3, 3, 3], "id": [3, 4, 5], "wide": [3, 2, 3]}
        assert [row[2] for row in tables[1].values] == expected[mode]
        assert len(app.project_results) == 1 and "png" in app.project_results[0]
        columns = {"fixed": ["x"], "id": ["x", "id"], "wide": ["m1", "m2", "m3"]}
        assert app.project_results[0]["columns"] == columns[mode]
        target = tmp_path / f"{kind}.png"
        viewer.savePlot(target)
        assert target.read_bytes().startswith(b"\x89PNG")
    finally:
        viewer.close()
