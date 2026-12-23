import gc
import weakref
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
import matplotlib as mpl
from matplotlib.backend_bases import MouseEvent, PickEvent, KeyEvent


def test_general_plotter_help_anchor_stays_compatible():
    import json
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    topics = json.loads((root / 'help/help-map.json').read_text(encoding='utf-8'))['topics']
    topic = next(item for item in topics if item['id'] == 'plots.plot_wizard')
    assert topic['title'] == '通用绘图器'
    assert topic['page'] == 'pages/graphs.html#plots.plot_wizard'
    assert (root / 'help/pages/graphs.html').read_text(encoding='utf-8').count(
        'id="plots.plot_wizard"') == 1
