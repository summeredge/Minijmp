from pathlib import Path
import ast
import copy
import hashlib
import json


ROOT = Path(__file__).resolve().parent / 'fixtures' / 'source_baselines'


def assert_remediated_statistics_source(name, source):
    """冻结本轮核准的统计源码，另以独立反例验证预期行为变化。"""
    expected = {
        # STA-01/04/06/07: independent examples in test_final_audit_statistics_a.py.
        'utilities.py': '1bd87dfc7fc301b7ae60355b0c9bac29fc14138bcdefd8bd11ff7fa2a2929fc1',
        # B-03/10/12: preserve counts, reject bad spans and incomplete median groups.
        'ctrlchart_dialog.py': '21c5d78abe7c3f764dc1edc5cdcdcece8a4e0c9d40f7d8e24ef9da628406f6be',
        'two_way_anova.py': 'd4700bfb7b444046c51f117a7573b65aecad9cbd639299e60d9425c3d1e2fb2b',
        'one_way_ANOVA.py': '78e60099f7657ba0164938c86fb9aa8e0a543623704bd091f2e5fa11fe72f76c',
    }
    assert hashlib.sha256(ast.dump(ast.parse(source)).encode()).hexdigest() == expected[name]


def read_source_baseline(revision, path):
    return (ROOT / revision / f'{path}.txt').read_text(encoding='utf-8')


def normalize_spec_calls(tree):
    """把 Cpk 规格限参数的关键字传递还原为基线的位置顺序，其余语句保持不变。"""
    order = {'cpk_plot': ('data', 'lsl', 'target', 'usl'),
             'cpk': ('data', 'target', 'usl', 'lsl')}
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
            continue
        names = order.get(node.func.id)
        if names is None:
            continue
        keywords = {kw.arg: kw.value for kw in node.keywords if kw.arg in names}
        node.args = list(node.args) + [keywords.pop(name) for name in names[len(node.args):]
                                       if name in keywords]
        node.keywords = [kw for kw in node.keywords if kw.arg not in names]
    return tree


def strip_main_guard(tree):
    """去掉模块级示例调用；示例不参与共享实现比较。"""
    tree.body = [n for n in tree.body if not (
        isinstance(n, ast.If) and ast.unparse(n.test) == "__name__ == '__main__'")]
    return tree


def normalize_phase3_press(tree):
    """保留既有 ANOVA 守卫，仅移除由独立留一测试接管的 PRESS 增量。"""
    if isinstance(tree, ast.Module):
        tree.body = [node for node in tree.body if not (
            isinstance(node, ast.FunctionDef) and node.name == 'prediction_statistics')]
        for node in tree.body:
            if isinstance(node, ast.ImportFrom) and node.module == 'utilities':
                node.names = [name for name in node.names if name.name != 'prediction_statistics']
    for fn in ast.walk(tree):
        if not isinstance(fn, ast.FunctionDef):
            continue
        if fn.name in ('SSA_SSB', 'SSA_SSB_simple') and [a.arg for a in fn.args.kwonlyargs] == ['return_model']:
            fn.args.kwonlyargs.clear()
            fn.args.kw_defaults.clear()
            assign, ret = fn.body[-2:]
            assert ast.unparse(assign.targets[0]) == 'sums'
            assert ast.unparse(ret.value) == '(*sums, full_model) if return_model else sums'
            fn.body[-2:] = [ast.Return(value=assign.value)]
        if fn.name not in ('one_way_anova', 'two_way_anova'):
            continue
        fn.body = [node for node in fn.body if not (
            isinstance(node, ast.Assign) and ast.unparse(node.targets[0]) == '(press, pred_r_squared)'
            and isinstance(node.value, ast.Call) and ast.unparse(node.value.func) == 'prediction_statistics')]
        for node in fn.body:
            if isinstance(node, ast.If) and ast.unparse(node.test) == 'interaction':
                for branch in (node.body, node.orelse):
                    call = branch[0]
                    if isinstance(call, ast.Assign) and ast.unparse(call.value) in (
                        'SSA_SSB(d, return_model=True)', 'SSA_SSB_simple(d, return_model=True)',
                    ):
                        assert ast.unparse(call.targets[0].elts[-1]) == 'fit'
                        call.targets[0].elts.pop()
                        call.value.keywords.clear()
            if isinstance(node, ast.If) and ast.unparse(node.test) == 'print_out':
                report = ast.parse('print(f"模型摘要 · PRESS = {format_stat(press)}，预测 R² = {format_stat(pred_r_squared)}")').body[0]
                node.body = [statement for statement in node.body if ast.dump(statement) != ast.dump(report)]
            if isinstance(node, ast.Return):
                fields = {'press', 'pred_r_squared'}
                entries = [(key, val) for key, val in zip(node.value.keys, node.value.values)
                           if not (isinstance(key, ast.Constant) and key.value in fields
                                   and ast.unparse(val) == key.value)]
                node.value.keys[:], node.value.values[:] = zip(*entries)
    return tree


def normalize_two_way_observations(tree):
    """Restore the pre-V2 import/validation nodes used by the ANOVA guard."""
    helper = next((node for node in tree.body if isinstance(node, ast.FunctionDef)
                   and node.name == 'two_way_observations'), None)
    if helper is None:
        return tree
    assert hashlib.sha256(ast.dump(helper).encode()).hexdigest() == (
        '20dcdba3da6dbd83e5ee027337024be8c2e0a0b01ec94f3ef679c5a41f626665')
    tree.body.remove(helper)
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module == 'pandas':
            node.names = [alias for alias in node.names if alias.name != 'isna']
        elif isinstance(node, ast.ImportFrom) and node.module == 'utilities':
            node.names = [alias for alias in node.names if alias.name != 'is_number']
    return tree


def normalize_p2_legacy(tree, module, baseline):
    """仅接管已批准的精确函数；含报告在内的任何后续变动均拒绝。"""
    name = {'cpk.py': 'cpk', 'qc_dialog.py': 'CpkSubDialog.apply'}[module]
    owner, original = tree, baseline
    if '.' in name:
        cls, name = name.split('.')
        owner, original = [next(n for n in t.body if isinstance(n, ast.ClassDef)
                                and n.name == cls) for t in (tree, baseline)]
    node = next(n for n in owner.body if isinstance(n, ast.FunctionDef) and n.name == name)
    hashes = json.loads((ROOT.parent / 'p2_guard_nodes.json').read_text())
    key = f'{module}:{"CpkSubDialog.apply" if module == "qc_dialog.py" else name}'
    assert hashlib.sha256(ast.dump(node).encode()).hexdigest() == hashes[key], key
    before = next(n for n in original.body if isinstance(n, ast.FunctionDef) and n.name == name)
    owner.body[owner.body.index(node)] = copy.deepcopy(before)
    if module == 'qc_dialog.py':
        # Final source review: one new import for fixed row subgrouping,
        # independently exercised in test_review_final_round.py.
        utilities = next(n for n in tree.body if isinstance(n, ast.ImportFrom)
                         and n.module == 'utilities')
        helper = next(n for n in utilities.names if n.name == 'fixed_measurement_subgroups')
        assert helper.asname is None
        utilities.names.remove(helper)
    return normalize_spec_calls(tree)


def normalize_f2_f3_approved(tree, module, baseline):
    """匹配已验收提交中的完整节点，再与原冻结基线比较其余源码。"""
    hashes = {
        'qc_dialog.py': {
            # 7ccd961：保持统计入口，绘图委派给共享 gage_plots。
            'Type1GageDialog': 'ce72a8a261ae8ee465b018d996548665a62088aff9e51ae8e231c9eff596620b',
            'GageLinearityDialog': 'd79415821220ca20fc2959a411d07ffd65c4050813f3fc0e47a2e3cc3d95c8dd',
        },
        'utilities.py': {
            # 4745378
            'is_number': 'c645cc62904a4511a3161795516f213f3394c65b2cd39af79e76c7231cbe69c7',
            'norm_test': '91394e4b9ccb857860d57ad0e7800de659d19d7767367e94729e57aa7ed853f6',
            # V2 数值列快速路径；输入对照见 test_statistics_regressions.py。
            'number_list': '8b8aa8963b836abdaf33e2c0815a30115cf6052d33e87b689563d386d942cae0',
            'number_2lists': '55579b013fd187d862bd33781f502db6f73e5ed334896c241188ef84cd8d97b7',
            # 7b70fb6
            'normality_option': '4eb8c9e19a1bc59c93881a4847b3b0f3fa384485cd8e551db29fa57b7d4112a4',
        },
    }[module]
    for name, expected in hashes.items():
        node, = [n for n in tree.body if getattr(n, 'name', None) == name]
        assert hashlib.sha256(ast.dump(node).encode()).hexdigest() == expected, name
        original = next((n for n in baseline.body if getattr(n, 'name', None) == name), None)
        i = tree.body.index(node)
        if original is None:
            del tree.body[i]
        else:
            restored = copy.deepcopy(original)
            if name == 'norm_test':
                # 保留延迟导入供下面的导入守卫验证，比较前由该守卫移除。
                restored.body[:0] = [n for n in node.body if isinstance(n, ast.ImportFrom)]
            tree.body[i] = restored
    if module == 'utilities.py':
        imports = [n for n in tree.body if isinstance(n, ast.ImportFrom)
                   and n.module == 'worksheet_columns']
        assert len(imports) == 1
        assert [(alias.name, alias.asname) for alias in imports[0].names] == [
            ('is_void', None), ('verifyNewColName', None)]
        tree.body.remove(imports[0])
        for after, name in (('is_number', 'is_void'),
                            ('number_2Dlist', 'verifyNewColName')):
            owner = next(i for i, n in enumerate(tree.body)
                         if getattr(n, 'name', None) == after)
            original = next(n for n in baseline.body
                            if getattr(n, 'name', None) == name)
            tree.body.insert(owner + 1, copy.deepcopy(original))
        for node in tree.body:
            if isinstance(node, ast.ImportFrom) and node.module == 'pandas':
                node.names = [alias for alias in node.names if alias.name != 'Series']
            elif isinstance(node, ast.ImportFrom) and node.module == 'math':
                node.names = [ast.alias(name='isnan')]



def normalize_p1_numeric(tree, module, baseline):
    """校验已审查的完整函数后还原旧节点；其他 AST 仍由原守卫比较。"""
    names = {'utilities.py': ('pearson_correlation', 'c4_values'),
             'cpk.py': ('cpl_cpu_95',)}[module]
    hashes = json.loads((ROOT.parent / 'p1_numeric_nodes.json').read_text())
    for name in names:
        nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name]
        assert len(nodes) == 1, name
        node = nodes[0]
        expected = {hashes[f'{module}:{name}']}
        if module == 'utilities.py':
            # 51b01f2 延迟导入归一后保留此前 23672e0 的 Pearson 输入校验。
            expected.add({'pearson_correlation': 'c54f6fd40c5f7c70987906cbf54e29ac5bc7a46d477dd428cdb2e6b1f1cd4594', 'c4_values': 'f5f039490f4f3e2f8caaeccfc5607ae40c4e6fb85e82cb58039ccb2ea15ef387'}[name])
            if name == 'pearson_correlation':
                # STA-01: residual centering near one ULP; verified in test_final_audit_statistics_a.
                expected.add('a198f884b038d4670a1c5ccb7827703e587b8796fddf0d5e86066375b6d15fa6')
                # SRC-06 小样本与有效配对由独立数值反例保护。
                expected.add('d1f2c2acd6505b78d833bc2ec4a545793afb99f8a452dce5d70adaa57a14a745')
        assert hashlib.sha256(ast.dump(node).encode()).hexdigest() in expected, name
        original = next(n for n in baseline.body if isinstance(n, ast.FunctionDef) and n.name == name)
        tree.body[tree.body.index(node)] = copy.deepcopy(original)
    if module == 'utilities.py':
        current = ast.parse('from scipy.special import gammaln').body[0]
        matches = [i for i, n in enumerate(tree.body) if ast.dump(n) == ast.dump(current)]
        if matches:
            # 重依赖延迟导入后该语句不再位于模块级，无需再做别名归一。
            assert len(matches) == 1
            tree.body[matches[0]] = ast.parse('from scipy.special import gamma').body[0]
    return tree


_DEFERRED_IMPORT_ROOTS = {'scipy', 'statsmodels', 'chi_sq', 't_test'}


def _import_root(node):
    if isinstance(node, ast.Import):
        return {alias.name.split('.')[0] for alias in node.names}
    if isinstance(node, ast.ImportFrom):
        return {(node.module or '').lstrip('.').split('.')[0]}
    return set()


def normalize_deferred_imports(tree, baseline, *, normalize_baseline=False):
    """只放行重依赖导入语句的位置变化；计算与输出语句仍逐字比较。

    启动优化把 scipy/statsmodels 等从模块级移入首次使用的函数：这里剔除这些
    导入语句（含承载它们的 try/except），并校验延迟导入的名字集合与基线一致。
    """
    def names(nodes):
        found = set()
        for node in nodes:
            for inner in ast.walk(node):
                if (isinstance(inner, (ast.Import, ast.ImportFrom))
                        and _import_root(inner) & _DEFERRED_IMPORT_ROOTS):
                    found |= {(alias.asname or alias.name).split('.')[0]
                              for alias in inner.names}
        return found

    def strip(nodes):
        kept = []
        for node in nodes:
            if (isinstance(node, (ast.Import, ast.ImportFrom))
                    and _import_root(node) & _DEFERRED_IMPORT_ROOTS):
                continue
            if isinstance(node, ast.Try):
                node.body = strip(node.body)
                for handler in node.handlers:
                    handler.body = strip(handler.body)
                if not node.body:
                    continue
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                node.body = strip(node.body)
            kept.append(node)
        return kept

    assert not [n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))
                and _import_root(n) & _DEFERRED_IMPORT_ROOTS], 'module-level heavy imports remain'
    # gammaln/gamma 是 REVIEW 已批准的别名差异，由 normalize_p1_numeric 归一。
    same = lambda found: {'gamma' if n == 'gammaln' else n for n in found}
    assert same(names(tree.body)) == same(names(baseline.body)), (
        sorted(names(baseline.body)), sorted(names(tree.body)))
    tree.body = strip(tree.body)
    if normalize_baseline:
        baseline.body = strip(baseline.body)
    return tree


def normalize_review_d2(tree):
    """仅还原已验收的维度校验及 MJ-A01 的单个表值，其余 d2* 源码仍冻结。"""
    function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'd2_2D')
    approved = ast.parse('''
"""n >= 2、k >= 1 的整数维度；超出表格上限时沿用末列/末行。"""
if (isinstance(n, (bool, np.bool_)) or not isinstance(n, (int, np.integer)) or n < 2
        or isinstance(k, (bool, np.bool_)) or not isinstance(k, (int, np.integer)) or k < 1):
    raise ValueError("d2 需要整数维度 n >= 2 且 k >= 1。")
''').body
    assert [ast.dump(n) for n in function.body[:2]] == [ast.dump(n) for n in approved]
    del function.body[:2]
    data = next(n.value for n in function.body if isinstance(n, ast.Assign)
                and [ast.unparse(t) for t in n.targets] == ['data'])
    assert data.elts[2].elts[0].value == 1.231
    data.elts[2].elts[0].value = 1.197


def normalize_green_belt_report(tree, module):
    """Remove only V1.5 presentation additions from the older source guard."""
    if module == 'utilities.py':
        helper = next(n for n in tree.body if isinstance(n, ast.FunctionDef)
                      and n.name == 'hypothesis_conclusion')
        tree.body.remove(helper)
        return
    if module == 'qc_dialog.py':
        owner = next(n for n in tree.body if isinstance(n, ast.ClassDef)
                     and n.name == 'Type1GageDialog')
        method = next(n for n in owner.body if isinstance(n, ast.FunctionDef) and n.name == 'ok')
        removed = [n for n in method.body if ast.unparse(n) == 'from utilities import hypothesis_conclusion'
                   or (isinstance(n, ast.If) and '偏倚随参考值改变的斜率检验' in ast.unparse(n)
                       and '偏倚为零的检验' in ast.unparse(n))]
        assert len(removed) == 2
        method.body = [n for n in method.body if n not in removed]
        return
    method = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'one_way_anova')
    report = next(n for n in method.body if isinstance(n, ast.If) and ast.unparse(n.test) == 'print_out')
    removed = [n for n in report.body if ast.unparse(n) == 'from utilities import hypothesis_conclusion'
               or '整体 F 检验' in ast.unparse(n)
               or (isinstance(n, ast.If) and '数据支持至少一组总体均值有差异' in ast.unparse(n))]
    assert len(removed) == 3
    report.body = [n for n in report.body if n not in removed]


def normalize_column_memory(tree, module):
    """仅还原逐项审查的列记忆增量；旧计算、验证和输出继续冻结。"""
    def remove_exact(owner, source):
        expected = ast.dump(ast.parse(source).body[0])
        matches = [n for n in ast.walk(owner) if ast.dump(n) == expected]
        assert len(matches) == 1, source
        target = matches[0]
        for parent in ast.walk(owner):
            for _, value in ast.iter_fields(parent):
                if isinstance(value, list) and target in value:
                    value.remove(target)
                    return

    classes = {n.name: n for n in tree.body if isinstance(n, ast.ClassDef)}
    if module == 'dialog.py':
        for source in ('import json', 'import os', 'from pathlib import Path',
                       'from numbers import Integral', 'import warnings',
                       'from pandas.api.types import is_numeric_dtype, is_bool_dtype'):
            remove_exact(tree, source)
        remove_exact(tree, r"_COLUMN_SETTINGS_KEY = r'Software\MiniJMP\ColumnSelections'")
        hashes = json.loads((ROOT.parent / 'review015_column_memory_nodes.json').read_text())
        for key, expected in hashes.items():
            owner = classes['Dialogs'] if key.startswith('Dialogs.') else tree
            node = next(n for n in owner.body if isinstance(n, ast.FunctionDef)
                        and n.name == key.split('.')[-1])
            assert hashlib.sha256(ast.dump(node).encode()).hexdigest() == expected, key
            owner.body.remove(node)
        remove_exact(classes['Dialogs'], 'column_roles = ()')
        remove_exact(classes['Dialogs'], 'self._init_column_selection(parent)')
        return tree
    roles = {
        'qc_dialog.py': {
            'GRR_Nested_Dialog': "(('xvar', True), ('yvar', False), ('ovar', False))",
            'GRRDialog': "(('xvar', True), ('yvar', False), ('ovar', False))",
            'CpkDialog': "(('xvar', True),)",
            'CpkSubDialog': "(('xvar', True), ('subid', False))",
            'TIDialog': "(('xvar', True),)"},
        'ctrlchart_dialog.py': {
            'IMRDialog': "(('xvar', True), ('xlabelID', False))",
            'XBRDialog': "(('xvar', True), ('gid', False), ('xlabelID', False))",
            'NPDialog': "(('xvar', True), ('xlabelID', False))",
            'PDialog': "(('xvar', True), ('N', True), ('xlabelID', False))",
            'CDialog': "(('xvar', True), ('xlabelID', False))",
            'UDialog': "(('xvar', True), ('N', True), ('xlabelID', False))"}}
    for name, value in roles[module].items():
        remove_exact(classes[name], 'column_roles = ' + value)
    if module == 'ctrlchart_dialog.py':
        # 改善前后对比复用普通控制图窗口的判异入口，只新增该关键字。
        function = next(n for n in classes['IMRDialog'].body
                        if isinstance(n, ast.FunctionDef) and n.name == 'apply')
        calls = [n for n in ast.walk(function) if isinstance(n, ast.Call)
                 and ast.unparse(n.func) == 'x_plot']
        assert len(calls) == 1
        keywords = [n for n in calls[0].keywords if n.arg == 'detect_rules']
        assert len(keywords) == 1 and ast.unparse(keywords[0].value) == 'True'
        calls[0].keywords.remove(keywords[0])
        # 阶段对比只在三个变量图窗口追加可选设置，移除后应与原窗口一致。
        remove_exact(tree, 'import stage_compare')
        remove_exact(tree, "STAGE_CHARTS = {'IMRDialog': 'I-MR', "
                           "'XBRDialog': 'Xbar-R', 'XBSDialog': 'Xbar-S'}")
        create = next(n for n in classes['IMRDialog'].body
                      if isinstance(n, ast.FunctionDef) and n.name == 'createWidgets')
        remove_exact(create, 'if type(self).__name__ in STAGE_CHARTS:\n'
                             '    stage_compare.settings(self, m)')
        remove_exact(function, 'if getattr(self, \'stage_compare\', None) is not None '
                               'and self.stage_compare.get():\n'
                               '    try:\n'
                               '        stage_compare.run(self, STAGE_CHARTS[type(self).__name__])\n'
                               '    except Exception as exc:\n'
                               '        self.error(str(exc))\n'
                               '    return')
    names = ('GRR_Nested_Dialog', 'GRRDialog', 'CpkDialog', 'CpkSubDialog') if module == 'qc_dialog.py' else ('IMRDialog', 'NPDialog', 'CDialog')
    for name in names:
        function = next(n for n in classes[name].body if isinstance(n, ast.FunctionDef) and n.name == 'apply')
        remove_exact(function, 'self.remember_columns(roles=None if "ID" in m else ("xvar",))'
                     if name == 'CpkSubDialog' else 'self.remember_columns()')
    if module == 'qc_dialog.py':
        tolerance = classes['TIDialog']
        function = next(n for n in tolerance.body if isinstance(n, ast.FunctionDef) and n.name == 'apply')
        # G07 的选择分支及输入验证由非参数对话框测试接管。
        options = [n for n in function.body if isinstance(n, ast.If)
                   and ast.unparse(n.test) == "self.ti_method.get() == '非参数'"]
        assert len(options) == 1
        function.body.remove(options[0])
        selection = next(n for n in tolerance.body
                         if isinstance(n, ast.FunctionDef) and n.name == 'createWidgets')
        for statement in (
            "method = tk.LabelFrame(m, text='方法')",
            "method.pack(side=TOP, fill=BOTH, padx=2)",
            "self.ti_method = tk.StringVar(value='正态')",
            "ttk.Combobox(method, values=('正态', '非参数'), textvariable=self.ti_method, "
            "state='readonly', width=14).pack(side=LEFT, padx=2)",
        ):
            remove_exact(selection, statement)
        labels = [node for node in ast.walk(selection) if isinstance(node, ast.Constant)
                  and node.value == '汇总数据（仅正态方法，优先使用）']
        assert len(labels) == 1
        labels[0].value = '汇总数据（优先使用）'
        imports = next(n for n in tree.body if isinstance(n, ast.ImportFrom) and n.module == 'ti')
        assert [name.name for name in imports.names] == ['ti_norm', 'ti_nonparametric']
        imports.names.pop()
        remove_exact(function, 'if result is not None and None in [mean, n, std]:\n    self.remember_columns()')
        assignment = next(n for n in function.body if isinstance(n, ast.Assign)
                          and ast.unparse(n.targets[0]) == 'result')
        assert isinstance(assignment.value, ast.Call) and ast.unparse(assignment.value.func) == 'ti_norm'
        function.body[function.body.index(assignment)] = ast.Expr(value=assignment.value)
    return tree


def normalize_review003(tree):
    """只还原 REVIEW-003 的已验差异；其余 AST 冻结继续生效。

    新数值及秩亏边界由 test_review003_anova 的独立矩阵检验保护。
    """
    rank_guard = ("if full_model.model.rank < full_model.model.exog.shape[1]:\n"
                  "    raise ValueError('双因素方差分析模型秩亏，无法独立估计所选效应。')")
    for function in ast.walk(tree):
        if not isinstance(function, ast.FunctionDef):
            continue
        if function.name in ('SSA_SSB', 'SSA_SSB_simple'):
            function.body = [node for node in function.body
                             if ast.dump(node) != ast.dump(ast.parse(rank_guard).body[0])]
        if function.name == 'SSA_SSB_simple':
            for node in function.body:
                if isinstance(node, ast.Return) and ast.unparse(node.value) == (
                        '(anova_table.sum_sq.iloc[1], anova_table.sum_sq.iloc[2], full_model.ssr)'):
                    node.value.elts.pop()
        if function.name == 'two_way_anova':
            for node in function.body:
                if isinstance(node, ast.If) and ast.unparse(node.test) == 'interaction':
                    if [ast.unparse(n) for n in node.orelse] == [
                            'SSA, SSB, SSE = SSA_SSB_simple(d)', 'SSAB = 0']:
                        node.orelse = ast.parse(
                            'SSA, SSB = SSA_SSB_simple(d)\nSSAB = 0\nSSE = SST - SSB - SSA - SSAB').body
    return tree


def normalize_v14_finite_tails(tree, filename):
    """Only the approved tail expressions are covered by independent V1.4 tests."""
    expressions = {
        'linear_fit.py': [
            ('f_dist.sf(F_reg, dfn=1, dfd=n - 2)', '1 - f_dist.cdf(F_reg, dfn=1, dfd=n - 2)'),
            ('f_dist.sf(F_lack, dfn=DFLF, dfd=DFPE)', '1 - f_dist.cdf(F_lack, dfn=DFLF, dfd=DFPE)'),
            ('2 * t_dist.sf(slope_t, n - 2)', '(1 - t_dist.cdf(slope_t, n - 2)) * 2'),
            ('2 * t_dist.sf(int_t, n - 2)', '(1 - t_dist.cdf(int_t, n - 2)) * 2'),
        ],
        'cpk.py': [(f'norm.sf((usl - u) / {sd})', f'1 - norm.cdf((usl - u) / {sd})')
                   for sd in ('sw', 'so')],
        'one_way_ANOVA.py': [('f_dist.sf(F, df_between, df_within)', '1 - f_dist.cdf(F, df_between, df_within)')],
        'two_way_anova.py': [(f'f_stat.sf(F{k}, DF{k}, DFE)', f'1 - f_stat.cdf(F{k}, DF{k}, DFE)')
                             for k in ('A', 'B', 'AB')],
        'GRR.py': [('f_dist.sf(FO, DFO, DFPO)', '1 - f_dist.cdf(FO, DFO, DFPO)'),
                   ('f_dist.sf(FPO, DFPO, DFR)', '1 - f_dist.cdf(FPO, DFPO, DFR)')],
    }
    originals = {new: old for new, old in expressions.get(filename, ())}

    class Restore(ast.NodeTransformer):
        def visit_BinOp(self, node):
            return self.replace(node)

        def visit_Call(self, node):
            return self.replace(node)

        def replace(self, node):
            expression = originals.get(ast.unparse(node))
            return ast.parse(expression, mode='eval').body if expression else self.generic_visit(node)

    return Restore().visit(tree)
