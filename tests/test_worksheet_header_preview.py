import pandas as pd
import pytest

from start_web import Desktop


def test_promote_preview_matches_applied_labels_without_an_edit():
    host = Desktop(None)
    space = host._workspace
    big = 2**60 + 1
    columns = ['original', 'duplicate', 'missing', 'large', 'space'] + list('abcdefghij')
    frame = pd.DataFrame([['A', 'A', pd.NA, big, '  '] + list(range(10)),
                          ['B', 'C', 'x', 3, 'y'] + list(range(10))], columns=columns)
    name, = space._add({'样表': frame})
    original_rows = space.page(name)
    preview = host.preview_promoted_headers(name)
    assert preview['total'] == 15 and len(preview['columns']) == 12
    expected = ['A', 'A_1', 'missing', str(big), 'space']
    assert [item['proposed'] for item in preview['columns'][:5]] == expected
    assert [item['value'] for item in preview['columns'][:5]] == ['A', 'A', None, str(big), '  ']
    assert [column['name'] for column in space.schema(name)] == columns
    assert not host._dirty and not space._undo
    host.calculate_worksheet(name, 'promote_headers', {})
    assert [item['proposed'] for item in preview['columns']] == [column['name'] for column in space.schema(name)[:12]]
    assert space.page(name) == original_rows


def test_empty_sheet_cannot_be_promoted_or_previewed():
    host = Desktop(None)
    name, = host._workspace._add({'空表': pd.DataFrame(columns=['A'])})
    with pytest.raises(ValueError, match='没有可用的首行'):
        host.preview_promoted_headers(name)
    assert not host._dirty
