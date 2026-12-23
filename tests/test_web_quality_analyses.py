import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from GRR import type1_gage
from quality_tools import pareto_chart, quality_stat_table
from stat_table import StatTable
from web_quality_analyses import ANALYSES


def test_quality_analysis_metadata_matches_tk_defaults_and_roles():
    pareto = ANALYSES['pareto']
    assert pareto['label'] == '帕累托图'
    assert pareto['columns'] == ['缺陷类别列', '频数列']
    assert pareto['optional_columns'] == 1
    assert [(p['id'], p['type'], p['default'], p.get('required', False)) for p in pareto['parameters']] == [
        ('threshold', 'number', 95, False), ('max_categories', 'number', None, False),
        ('reference', 'boolean', True, False),
        ('title', 'text', '', False), ('xlabel', 'text', '', False), ('ylabel', 'text', '', False),
    ]

    gage = ANALYSES['type1_gage']
    assert gage['label'] == '量具研究（1 型）'
    assert gage['columns'] == ['测量列']
    assert [(p['id'], p['default'], p['required']) for p in gage['parameters']] == [
        ('reference', None, True), ('tolerance', None, True), ('percent', None, True),
        ('multiplier', None, True), ('alpha', .05, False),
    ]
    assert all(p['type'] == 'number' for p in gage['parameters'])


def test_pareto_adapter_preserves_calculation_and_emits_structured_report_tables():
    categories = pd.Series(['甲', '乙', '甲', '丙'], name='缺陷')
    frequencies = pd.Series([3, 1, 2, 4], name='频数')
    parameters = {'threshold': 100, 'max_categories': 2}
    emitted = []

    result = ANALYSES['pareto']['run']([categories, frequencies], parameters, emitted.append)
    expected = pareto_chart(
        pd.DataFrame({'类别': categories, '频数': frequencies}),
        category='类别', frequency='频数', threshold=100, max_categories=2,
    )

    assert result['kind'] == 'pareto'
    pd.testing.assert_frame_equal(result['tables']['分组 全部'], expected['tables']['分组 全部'])
    assert result['tables']['分组 全部']['频数'].tolist() == [5, 5]
    assert emitted[0] == '帕累托图（来源工作表快照）'
    assert isinstance(emitted[1], StatTable)
    assert emitted[1].title == '分组 全部'
    assert emitted[1].headers == ['类别', '频数', '百分比', '累计百分比']


def test_pareto_adapter_uses_raw_category_counts_and_rejects_missing_values():
    emitted = []
    result = ANALYSES['pareto']['run'](
        [pd.Series(['甲', '乙', '甲'])], {}, emitted.append,
    )
    table = result['tables']['分组 全部']
    assert table['类别'].tolist() == ['甲', '乙']
    assert table['频数'].tolist() == [2, 1]

    emitted.clear()
    with pytest.raises(ValueError, match='不能为空'):
        ANALYSES['pareto']['run']([pd.Series(['甲', None])], {}, emitted.append)
    assert emitted == []


def test_type1_gage_adapter_preserves_result_and_report():
    measurements = pd.Series([9.0, 10.0, 11.0], name='测量')
    parameters = {
        'reference': 10.0, 'tolerance': 12.0, 'percent': 50.0,
        'multiplier': 6.0, 'alpha': 0.05,
    }
    emitted = []

    result = ANALYSES['type1_gage']['run']([measurements], parameters, emitted.append)
    expected = type1_gage(measurements, **{k: parameters[k] for k in (
        'reference', 'tolerance', 'percent', 'multiplier',
    )}, alpha=parameters['alpha'])

    assert result == expected
    assert result['cg'] == result['cgk'] == 1
    assert isinstance(emitted[0], str) and '偏倚为零的检验' in emitted[0]
    assert isinstance(emitted[1], StatTable)
    assert emitted[1].title == 'Type 1 量具研究'
    assert emitted[1].headers == ['统计量', '数值']
    assert emitted[1].values[0] == ['测量数', 3]


def test_type1_gage_adapter_keeps_existing_missing_value_rejection():
    with pytest.raises(ValueError, match='有限测量值'):
        ANALYSES['type1_gage']['run'](
            [pd.Series([10.0, np.nan])],
            {'reference': 10.0, 'tolerance': 5.0, 'percent': 50.0, 'multiplier': 6.0},
            lambda _: None,
        )


def test_quality_adapter_run_loads_no_tk_modules():
    root = Path(__file__).resolve().parents[1]
    script = """
import sys
sys.path.insert(0, 'code')
import pandas as pd
from web_quality_analyses import ANALYSES
out = []
ANALYSES['pareto']['run']([pd.Series(['甲', '乙'])], {}, out.append)
ANALYSES['type1_gage']['run'](
    [pd.Series([9.0, 10.0, 11.0])],
    {'reference': 10.0, 'tolerance': 12.0, 'percent': 50.0, 'multiplier': 6.0},
    out.append,
)
assert not any(name == 'tkinter' or name.startswith('tkinter.') for name in sys.modules)
assert 'quality_tools_dialog' not in sys.modules
"""
    env = os.environ.copy()
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    subprocess.run([sys.executable, '-c', script], cwd=root, env=env, check=True)


def test_pure_quality_stat_table_preserves_source_labels_and_large_counts():
    table = quality_stat_table('结果', pd.DataFrame({
        'source_index': [123], '频数': [2**53 + 1], '类别': ['甲'],
    }))
    assert isinstance(table, StatTable)
    assert table.values == [['123', str(2**53 + 1), '甲']]
    assert table.display == [['123', str(2**53 + 1), '甲']]
