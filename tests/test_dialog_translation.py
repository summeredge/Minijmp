"""Exercise real Tk dialogs reached by application menu callbacks."""
import ast
import hashlib
import importlib
import json
from pathlib import Path
import re
import sys
from types import SimpleNamespace
import tkinter as tk

import pandas as pd
import pytest

import MiniJMP
from modified_app import Minijmp_pre
from dialog import Dialogs

ROOT = Path(__file__).resolve().parents[1]
BASELINE = json.loads((ROOT / 'tests/fixtures/dialog_baseline.json').read_text(encoding='utf-8'))
TREE = ast.parse((ROOT / 'code/MiniJMP.py').read_text(encoding='utf-8'))
CALLS = []
DIALOG_CLASSES = {}
for method in next(n for n in TREE.body if isinstance(n, ast.ClassDef)).body:
    if not isinstance(method, ast.FunctionDef):
        continue
    local_dialogs = {}
    for imported in ast.walk(method):
        if not isinstance(imported, ast.ImportFrom) or not imported.module:
            continue
        for alias in imported.names:
            if alias.name not in BASELINE:
                continue
            module = importlib.import_module(imported.module)
            dialog = getattr(module, alias.name, None)
            if isinstance(dialog, type) and issubclass(dialog, Dialogs):
                local_dialogs[alias.asname or alias.name] = dialog
    for n in ast.walk(method):
        if not isinstance(n, ast.Call) or not isinstance(n.func, ast.Name):
            continue
        dialog = local_dialogs.get(n.func.id, getattr(MiniJMP, n.func.id, None))
        if (not isinstance(dialog, type) or dialog.__name__ not in BASELINE
                or not issubclass(dialog, Dialogs)):
            continue
        title = next((k.value.value for k in n.keywords
                      if k.arg == 'title' and isinstance(k.value, ast.Constant)), None)
        if title is not None:
            CALLS.append((method.name, n.func.id, title))
            DIALOG_CLASSES[(method.name, n.func.id, title)] = dialog


def test_dialog_discovery_is_populated():
    assert {dialog.__name__ for dialog in DIALOG_CLASSES.values()} == BASELINE.keys()
    assert ('linear_fit', 'LinearFitDialog', 'Linear Regression') in CALLS


def widgets(parent):
    for child in parent.winfo_children():
        yield child
        yield from widgets(child)


def app_for(root, data=None):
    output = []
    frame = tk.Frame(root)
    frame.model = SimpleNamespace(df=data if data is not None else pd.DataFrame(
        {'测量': [1., 2., 4., 5.], '分组': ['甲', '甲', '乙', '乙']}))
    return SimpleNamespace(table=frame, print=lambda *args, **kw: output.append(args),
        dialog_help_msg=lambda **kw: Minijmp_pre.dialog_help_msg(None, **kw), output=output,
        online_documentation=lambda **kw: None)


def construct(root, callback, data=None):
    root.deiconify()
    root.update()
    app = app_for(root, data)
    before = set(root.winfo_children())
    getattr(MiniJMP.Minijmp, callback)(app)
    top = next(w for w in set(root.winfo_children()) - before if isinstance(w, tk.Toplevel))
    return app, top


@pytest.mark.parametrize('callback,cls,title', CALLS, ids=[c[1] for c in CALLS])
def test_menu_dialog_lifecycle_and_translation(tk_root, callback, cls, title):
    errors = []
    original = tk_root.report_callback_exception
    tk_root.report_callback_exception = lambda *e: errors.append(e)
    app, top = construct(tk_root, callback)
    try:
        top.deiconify()
        tk_root.update()
        assert top.winfo_viewable()
        assert re.search('[\u4e00-\u9fff]', top.title()), top.title()
        for w in widgets(top):
            if 'text' in w.keys():
                text = str(w.cget('text'))
                names = {'USL - LSL', 'Matplotlib'} if cls == 'dotPlotDialog' else {'USL - LSL'}
                assert not re.search('[A-Za-z]{2}', text) or re.search('[\u4e00-\u9fff]', text) or text in names, (cls, text)
            if w.winfo_class() == 'TCombobox':
                values = tuple(w.cget('values'))
                if values != tuple(app.table.model.df.columns):
                    for value in values:
                        names = {'AIAG（ANOVA）', 'EMP（ANOVA）'}
                        if cls == 'NormTestDialog':
                            names.update({'Shapiro–Wilk / Anderson–Darling', 'Ryan–Joiner', 'KS'})
                        assert re.search('[\u4e00-\u9fff]', value) or value in names, (cls, value)
                    for i in range(len(values)):
                        w.current(i)
                        w.event_generate('<<ComboboxSelected>>')
                        tk_root.update()
        for button in widgets(top):
            if button.winfo_class() in ('TButton', 'Button'):
                label = str(button.cget('text'))
                expected = {'确定': ('ok', 'run_analysis'), '取消': ('quit',),
                            '关闭': ('quit',), '绘图': ('preview',), '帮助': ('help',)}[label]
                assert str(button.cget('command')).endswith(expected)
        close = next(w for w in widgets(top) if 'text' in w.keys() and w.cget('text') in ('取消', '关闭'))
        close.invoke()
        assert not top.winfo_exists()
        assert app.output == []
        assert errors == []
    finally:
        if top.winfo_exists(): top.destroy()
        app.table.destroy()
        tk_root.report_callback_exception = original


def test_tolerance_menu_runs_nonparametric_report(tk_root):
    app, top = construct(tk_root, 'ti_norm', pd.DataFrame({'测量': range(1, 101)}))
    try:
        boxes = [w for w in widgets(top) if w.winfo_class() == 'TCombobox']
        method = next(box for box in boxes if tuple(box.cget('values')) == ('正态', '非参数'))
        assert method.get() == '正态'
        method.current(1)
        column = next(box for box in boxes if '测量' in box.cget('values'))
        column.set('测量')
        confirm = next(w for w in widgets(top) if w.winfo_class() in ('TButton', 'Button')
                       and w.cget('text') == '确定')
        confirm.invoke()
        assert not top.winfo_exists()
        report = '\n'.join(str(args[0]) for args in app.output if args)
        assert '统计容差区间（非参数方法）' in report
        assert '有效样本量 N = 100' in report
        table = next(args[0] for args in app.output if args and hasattr(args[0], 'values'))
        assert table.values[0][-2:] == [2, 99]
    finally:
        if top.winfo_exists():
            top.destroy()
        app.table.destroy()


@pytest.mark.parametrize('values', [
    ['Normal', "Student's t", 'Gamma', 'Lognormal', 'Exponential', 'Weibull'],
    ['Normal', 'Chi Square', 'F', 'LogNormal', 't', 'Binomial', 'Poisson'],
    ['Auto', 'On', 'Off'], ['Use Subgrp ID Col.', 'Use Subgrp Size'],
    ['Unbiased Std Dev', 'Ranges'], ['count','frequency','proportion','percent','density'],
    ['layer','dodge','stack','fill'], ['bars','step','poly'], ['Half','Full','1/4']])
def test_display_option_preserves_internal_values(tk_root, values):
    from dialog import option_combobox, display_text
    internal = tk.StringVar(tk_root, value=values[0])
    box = option_combobox(tk_root, values=values, textvariable=internal)
    try:
        assert internal.get() == values[0]
        for index, value in enumerate(values):
            box.current(index)
            box.event_generate('<<ComboboxSelected>>')
            assert internal.get() == value
            assert box.get() == display_text(value)
            other = values[(index + 1) % len(values)]
            internal.set(other)
            assert box.get() == display_text(other)
            internal.set(value)
            assert box.get() == display_text(value)
    finally:
        box.destroy()


def test_distribution_dynamic_labels_and_original_argument_keys(tk_root):
    from dist_plot_dialog import comboNEntries
    top = tk.Toplevel(tk_root)
    try:
        control = comboNEntries('Distribution', ['Normal','F'],
            [['Mean','Standard deviation'], ['Numerator degrees of freedom','Denominator degrees of freedom']], top)
        control.combo.current(1)
        control.combo.event_generate('<<ComboboxSelected>>')
        tk_root.update()
        assert [e['label'].cget('text') for e in control.entries] == ['分子自由度','分母自由度']
        control.entries[0]['input'].set('4')
        control.entries[1]['input'].set('8')
        assert control.get_values() == ({'Numerator degrees of freedom': 4, 'Denominator degrees of freedom': 8}, 'F')
    finally:
        top.destroy()




# Bind expectations to the original analysis variables, independently of widget bindings.
OPTION_VARIABLES = {
    'GRRDialog': ('mvar', 'inter'),
    'CpkSubDialog': ('mvar', 'subm'),
    'singleHistoDialog': ('stat', 'dist'),
    'multiHistoDialog': ('multiple', 'element', 'stat', 'palette'),
    'xyHistoDialog': ('palette',),
    'singleBoxDialog': ('stat',),
    'multiBoxDialog': ('stat', 'palette'),
    'countPlotDialog': ('stat', 'palette'),
    'linePlotDialog': ('palette',),
    'dotPlotDialog': ('palette',),
    'displayProbDialog': ('dist.combo_select',),
    'displayProb2xDialog': ('dist1.combo_select', 'dist2.combo_select'),
}


def variable_values(value):
    if isinstance(value, tk.Variable):
        return value.get()
    if isinstance(value, dict):
        result = {str(k): variable_values(v) for k, v in value.items() if isinstance(v, (tk.Variable, dict))}
        return result or None
    return None


@pytest.mark.parametrize('callback,cls,title', CALLS, ids=[c[1] for c in CALLS])
def test_original_defaults_structure_and_english_removed(tk_root, callback, cls, title):
    app = app_for(tk_root)
    dialog = DIALOG_CLASSES[(callback, cls, title)](
        app.table, df=app.table.model.df, app=app, title=title)
    try:
        expected = BASELINE[cls]
        actual = {k: variable_values(v) for k, v in dialog.__dict__.items() if isinstance(v, (tk.Variable, dict))}
        # 阶段对比的展开区在勾选时才创建，默认窗口结构保持原样。
        actual = {k: v for k, v in actual.items() if k != 'stage_compare'}
        added_defaults = {
            'NormTestDialog': {'method': 'Shapiro–Wilk / Anderson–Darling', 'alpha': 0.05},
            'MultiVarDialog': {'bartlett': False, 'mc': False},
            'TIDialog': {'ti_method': '正态'},
            'dotPlotDialog': {'engine': 'Plotly（试验）'},
        }
        for key, value in added_defaults.get(cls, {}).items():
            assert actual.pop(key) == value
        assert actual == expected['variables']
        # 新增的只是一个勾选项，不进入原窗口控件序列比较。
        stage_toggle = '启用阶段对比（改善前/改善后）'
        shown = [w for w in widgets(dialog.main)
                 if 'text' not in w.keys() or str(w.cget('text')) != stage_toggle]
        hidden = set()
        for name in added_defaults.get(cls, {}):
            variable = str(getattr(dialog, name))
            control = [w for w in shown if any(
                attr in w.keys() and str(w.cget(attr)) == variable
                for attr in ('textvariable', 'variable'))]
            assert len(control) == (2 if name == 'engine' else 1)
            if name == 'method':
                assert list(control[0].cget('values')) == ['Shapiro–Wilk / Anderson–Darling', 'Ryan–Joiner', 'KS']
            if name == 'ti_method':
                assert list(control[0].cget('values')) == ['正态', '非参数']
            if name == 'engine':
                assert {str(w.cget('value')) for w in control} == {'Matplotlib', 'Plotly（试验）'}
            if name in ('engine', 'ti_method', 'alpha'):
                parent = control[0].master
                hidden.update((parent, *widgets(parent)))
            else:
                hidden.update(control)
        shown = [w for w in shown if w not in hidden]
        assert [w.winfo_class() for w in shown] == expected['classes']
        old = {text for text in expected['texts'] if re.search('[A-Za-z]{2}', text)}
        for widget in shown:
            if 'text' in widget.keys():
                assert str(widget.cget('text')) not in old
        # Every displayed fixed option maps back to that exact original spelling.
        boxes = [w for w in shown if 'values' in w.keys()]
        assert len(boxes) == len(expected['options'])
        fixed_boxes = []
        for box, values in zip(boxes, expected['options']):
            if values == list(app.table.model.df.columns):
                assert list(box.cget('values')) == values
            else:
                fixed_boxes.append((box, values))
        variable_paths = OPTION_VARIABLES.get(cls, ())
        assert len(fixed_boxes) == len(variable_paths)
        for (box, values), path in zip(fixed_boxes, variable_paths):
            assert hasattr(box, 'display_variable'), (cls, path)
            assert len(box.cget('values')) == len(values)
            variable = dialog
            for attribute in path.split('.'):
                variable = getattr(variable, attribute)
            for index, value in enumerate(values):
                box.current(index)
                box.event_generate('<<ComboboxSelected>>')
                tk_root.update()
                assert variable.get() == value, (cls, path, value, variable.get())
    finally:
        dialog.quit()
        app.table.destroy()


def test_probability_secondary_dialog_real_confirm_and_cancel(tk_root):
    # Use the same original modal dialog, overriding only its button labels locally.
    from chi2_dialog import ProbabilityDialog
    for confirm in (False, True):
        def finish():
            top = next(w for w in tk_root.winfo_children() if isinstance(w, tk.Toplevel))
            button = next(w for w in widgets(top) if 'text' in w.keys() and w.cget('text') == ('确定' if confirm else '取消'))
            button.invoke()
        tk_root.after(30, finish)
        dialog = ProbabilityDialog(tk_root, title='假设概率（总和须为 1）', labels=['甲','乙'], initialvalues=[0,0], types=['float','float'])
        assert bool(dialog.result) == confirm


def test_real_confirm_calls_statistics_and_invalid_input_is_chinese(tk_root):
    from basic_dialogs import DescribeDialog
    app = app_for(tk_root)
    dialog = DescribeDialog(app.table, df=app.table.model.df, app=app, title='Stats Summary')
    dialog.xvar.set('测量')
    next(w for w in widgets(dialog.main) if 'text' in w.keys() and w.cget('text') == '确定').invoke()
    assert not dialog.main.winfo_exists()
    assert any('均值' in str(row) for row in app.output)
    app.output.clear()
    from sample_test_dialog import Mean1SampleDialog
    dialog = Mean1SampleDialog(app.table, df=app.table.model.df, app=app, title='One sample mean t-test')
    dialog.xvar.set('测量')
    dialog.u0.set('3')
    dialog.alpha.set('2')
    next(w for w in widgets(dialog.main) if 'text' in w.keys() and w.cget('text') == '确定').invoke()
    assert any('检验要求' in str(row) for row in app.output)
    app.table.destroy()


def test_legacy_plot_options_and_all_original_values(tk_root):
    from pandastable_local import plotting
    app = app_for(tk_root)
    parent = SimpleNamespace(table=app.table)
    top = tk.Toplevel(tk_root)
    errors = []
    original = tk_root.report_callback_exception
    tk_root.report_callback_exception = lambda *e: errors.append(e)
    try:
        for cls in (plotting.MPLBaseOptions, plotting.MPL3DOptions, plotting.AnnotationOptions, plotting.ExtraOptions, plotting.AnimateOptions):
            options = cls(parent=parent)
            frame = options.showDialog(top)
            tk_root.update()
            for key, config in options.opts.items():
                if key not in options.tkvars or config['type'] in ('scrolledtext', 'listbox'): continue
                if config['type'] in ('entry', 'combobox') and not isinstance(config['default'], int):
                    assert str(options.tkvars[key].get()) == str(config['default'])
                elif config['type'] == 'checkbutton':
                    assert options.tkvars[key].get() == config['default']
                elif config['type'] == 'scale':
                    assert float(options.tkvars[key].get()) == config['default']
                widget = options.widgets[key]
                if hasattr(widget, 'display_variable'):
                    for i, value in enumerate(config['items']):
                        widget.current(i)
                        widget.event_generate('<<ComboboxSelected>>')
                        assert options.tkvars[key].get() == value
                        options.tkvars[key].set(config['default'])
            for widget in widgets(frame):
                for key in ('text', 'label'):
                    if key in widget.keys():
                        assert str(widget.cget(key)) not in plotting.PLOT_LABELS
            frame.destroy()
        assert not errors
    finally:
        top.destroy()
        app.table.destroy()
        tk_root.report_callback_exception = original


def test_display_traces_are_released_when_dialog_closes(tk_root):
    from dialog import option_combobox
    parent = tk.Frame(tk_root)
    variable = tk.StringVar(tk_root, value='Auto')
    before = variable.trace_info()
    option_combobox(parent, values=['Auto','On','Off'], textvariable=variable)
    assert len(variable.trace_info()) == len(before) + 1
    parent.destroy()
    assert variable.trace_info() == before


def test_actual_menu_commands_open_original_dialogs(tk_root):
    from test_menu_localization import menu_commands, pulldown

    app = MiniJMP.Minijmp.__new__(MiniJMP.Minijmp)
    tk.Frame.__init__(app, tk_root)
    app.main = tk_root
    stub = app_for(tk_root)
    app.table = stub.table
    app.print = stub.print
    errors = []
    original = tk_root.report_callback_exception
    tk_root.report_callback_exception = lambda *e: errors.append(e)
    try:
        app.createMenuBar()
        reached = set()
        methods = {callback for callback, _, _ in CALLS} - {'JMP_t_test'}
        create = next(node for node in ast.walk(TREE)
                      if isinstance(node, ast.FunctionDef) and node.name == 'createMenuBar')
        callbacks = {key.value[2:]: entry.values[0].attr
                     for node in ast.walk(create) if isinstance(node, ast.Dict)
                     for key, entry in zip(node.keys, node.values)
                     if isinstance(key, ast.Constant) and isinstance(entry, ast.Dict)
                     and isinstance(entry.values[0], ast.Attribute) and entry.values[0].attr in methods}
        for root in ('统计', '质量', '图形'):
            for menu, index, label in menu_commands(pulldown(app, root)):
                if label not in callbacks:
                    continue
                before = set(tk_root.winfo_children())
                menu.invoke(index)
                top = next(w for w in set(tk_root.winfo_children()) - before if isinstance(w, tk.Toplevel))
                assert re.search('[\u4e00-\u9fff]', top.title())
                close = next(w for w in widgets(top) if 'text' in w.keys() and w.cget('text') in ('取消','关闭'))
                close.invoke()
                reached.add(callbacks[label])
        assert reached == {c[0] for c in CALLS} - {'JMP_t_test'}
        assert not errors
    finally:
        app.menu.destroy()
        app.destroy()
        app.table.destroy()
        tk_root.report_callback_exception = original


def analysis_method_hashes(source):
    methods = ('apply', 'ok', 'preview', 'get_values', 'get_box_settings', 'get_histo_setting')
    return {f'{cls.name}.{method.name}': hashlib.sha256(
                ast.dump(method, include_attributes=False).encode('utf-8')).hexdigest()
            for cls in ast.parse(source).body if isinstance(cls, ast.ClassDef)
            for method in cls.body if isinstance(method, ast.FunctionDef)
            and method.name in methods}


def test_menu_dialog_analysis_matches_reviewed_baseline():
    baseline = json.loads((ROOT / 'tests/fixtures/dialog_analysis_ast.json').read_text(encoding='utf-8'))
    modules = {dialog.__module__ for dialog in DIALOG_CLASSES.values()}
    assert modules == baseline.keys()
    for module in sorted(modules):
        source = (ROOT / 'code' / (module.replace('.', '/') + '.py')).read_text(encoding='utf-8')
        actual = analysis_method_hashes(source)
        if module == 'chi2_dialog':
            # Missing-row alignment and negative counts have independent F04/F08 tests.
            assert actual.pop('Chi2TableDialog.apply')
        assert actual == baseline[module], module


@pytest.mark.skipif(sys.platform != 'win32', reason='验证 Windows Tk 中文字体回退')
def test_chinese_font_fallback_and_translated_option_width(tk_root):
    import tkinter.font as font
    tk_root.deiconify()
    family = str(tk_root.tk.call('font', 'actual', 'TkDefaultFont', '-family', '--', '中'))
    assert family in font.families(tk_root)
    # Confirm the resolved CJK font actually has each required Chinese glyph.
    from fontTools.ttLib import TTFont
    import winreg
    key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts')
    paths = []
    try:
        index = 0
        while True:
            try:
                name, path, _ = winreg.EnumValue(key, index)
            except OSError:
                break
            index += 1
            if family.lower() in name.lower(): paths.append(path)
    finally:
        winreg.CloseKey(key)
    assert paths, family
    import os
    path = Path(paths[0])
    if not path.is_absolute(): path = Path(os.environ['WINDIR']) / 'Fonts' / path
    with TTFont(path, fontNumber=0) as chinese_font:
        cmap = chinese_font.getBestCmap()
        assert all(ord(c) in cmap for c in '确定取消置信区间显著性水平预测响应子组规格')
    for callback, cls, title in CALLS:
        app = app_for(tk_root)
        dialog = DIALOG_CLASSES[(callback, cls, title)](
            app.table, df=app.table.model.df, app=app, title=title)
        try:
            tk_root.update()
            for widget in widgets(dialog.main):
                if hasattr(widget, 'display_variable'):
                    face = font.Font(root=tk_root, font=widget.cget('font') or 'TkDefaultFont')
                    assert max(face.measure(str(value)) for value in widget.cget('values')) <= widget.winfo_width() - 22, cls
        finally:
            dialog.quit()
            app.table.destroy()


def test_legacy_plot_title_uses_real_modal_buttons(tk_root):
    from pandastable_local.plotting import PlotTitleDialog
    for confirm in (False, True):
        def finish():
            top = next(w for w in tk_root.winfo_children() if isinstance(w, tk.Toplevel))
            button = next(w for w in widgets(top) if 'text' in w.keys() and w.cget('text') == ('确定' if confirm else '取消'))
            button.invoke()
        tk_root.after(30, finish)
        dialog = PlotTitleDialog('子图标题', '标题：', parent=tk_root, initialvalue='用户标题')
        assert dialog.result == ('用户标题' if confirm else None)


def test_legacy_grid_radiobuttons_and_plot_kind_mapping(tk_root):
    from pandastable_local import plotting
    parent = SimpleNamespace(gridaxes={}, removeSubplot=lambda: None, setSubplotTitle=lambda: None)
    top = tk.Toplevel(tk_root)
    try:
        options = plotting.PlotLayoutOptions(parent)
        frame = options.showDialog(top)
        assert options.rowsvar.get() == options.colsvar.get() == 2
        assert options.modevar.get() == 'normal'
        radios = [w for w in widgets(frame) if w.winfo_class() in ('Radiobutton', 'TRadiobutton')]
        assert [str(w.cget('text')) for w in radios] == ['常规','拆分数据','多视图']
        for radio, expected in zip(radios, ('normal','splitdata','multiviews')):
            radio.invoke()
            assert options.modevar.get() == expected
        options.plottypeslistbox.selection_set(0, 2)
        display = plotting.getListBoxSelection(options.plottypeslistbox)
        reverse = {v: k for k, v in plotting.PLOT_OPTIONS.items()}
        assert [reverse[v] for v in display] == ['histogram','line','scatter']
    finally:
        top.destroy()


def test_real_legacy_menu_entry_opens_all_six_panels(tk_root):
    from modified_table import MTable
    from pandastable_local.data import TableModel
    frame = tk.Frame(tk_root)
    table = MTable(frame)
    table.show()
    table.updateModel(TableModel(dataframe=pd.DataFrame({'X': [1.,2.,3.], 'Y': [4.,5.,6.]})))
    table.setSelectedCol(0)
    errors = []
    original = tk_root.report_callback_exception
    tk_root.report_callback_exception = lambda *e: errors.append(e)
    app = SimpleNamespace(table=table, getCurrentTable=lambda: table,
                          getCurrentSheet=lambda: '工作表1',
                          replacePlotViewer=lambda *args, **kwargs: None,
                          _call=lambda method: getattr(table, method)())
    try:
        MiniJMP.Minijmp.plot_selected(app)
        tk_root.update()
        preview = table._plot_preview
        assert preview.main.title() == '通用绘图器 · 工作表1 · 预览'
        assert [preview.nb.tab(tab, 'text') for tab in preview.nb.tabs()] == ['数据配置','基本选项','注释','网格布局','其他选项','三维选项','动画']
        preview.close()
        assert table._plot_preview is None
        assert not errors
    finally:
        if getattr(table, '_plot_preview', None) is not None: table._plot_preview.close()
        frame.destroy()
        tk_root.report_callback_exception = original


def test_auto_placeholder_preserves_original_numeric_input(tk_root):
    from dialog import display_variable
    from utilities import get_number
    parent = tk.Frame(tk_root)
    value = tk.StringVar(tk_root, value='Auto')
    shown = display_variable(value, owner=parent)
    entry = tk.Entry(parent, textvariable=shown)
    assert entry.get() == '自动'
    assert value.get() == 'Auto'
    assert get_number(value) is None
    entry.delete(0, tk.END)
    entry.insert(0, '1.25')
    assert value.get() == '1.25'
    assert get_number(value) == 1.25
    value.set('Auto')
    assert entry.get() == '自动'
    parent.destroy()
    assert value.trace_info() == []


@pytest.mark.parametrize('callback,expected_label', [
    ('cChartNP', '不合格品数（Y）'),
    ('cChartP', '不合格品数（Y）'),
    ('cChartC', '缺陷数（Y）'),
    ('cChartU', '缺陷数（Y）'),
])
def test_control_chart_count_labels_match_analysis(tk_root, callback, expected_label):
    app, top = construct(tk_root, callback)
    try:
        labels = [str(w.cget('text')) for w in widgets(top) if 'text' in w.keys()]
        assert expected_label in labels
        other = '缺陷数（Y）' if expected_label == '不合格品数（Y）' else '不合格品数（Y）'
        assert other not in labels
    finally:
        top.destroy()
        app.table.destroy()
