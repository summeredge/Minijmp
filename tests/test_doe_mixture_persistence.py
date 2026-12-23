import copy
from dataclasses import replace

import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from doe_mixture import (MixtureSpec, mixture_metadata, restore_mixture,
                         mixture_model_config, restore_mixture_model,
                         validate_mixture_metadata)
from doe_mixture_constraints import ComponentSpec, VariableSpec
from doe_mixture_designs import create_mixture_design
from worksheet_io import write_project_file


def full_spec():
    return MixtureSpec('MIX', (ComponentSpec('A', 'A'), ComponentSpec('B', 'B'),
                               ComponentSpec('C', 'C')), ('Y1', 'Y2'),
                       'simplex_centroid', None,
                       process_variables=(VariableSpec('P1', '温度', 20, 40, 'C'),),
                       amount_variables=(VariableSpec('T', '总量', 100, 300, 'g', 'amount'),),
                       amount_settings=(('T', 200),), seed=9)


def test_roles_amount_and_run_ids_survive_roundtrip():
    spec = full_spec()
    frame, meta = create_mixture_design(spec, 2)
    frame['响应_Y1'] = 1.0
    restored, rows = restore_mixture(frame, meta['mixture'])
    assert restored.process_variables[0].role == 'process'
    assert restored.amount_variables[0].role == 'amount'
    assert restored.amount_settings == (('T', 200),)
    assert restored.seed == spec.seed
    assert [item['run_id'] for item in rows] == list(frame['运行ID'])
    assert validate_mixture_metadata(frame, meta['mixture']) == meta['mixture']


def test_tampered_design_inputs_and_bad_metadata_are_rejected():
    spec = full_spec()
    frame, meta = create_mixture_design(spec)
    changed = frame.copy()
    changed.loc[0, '设定_T'] = 250
    with pytest.raises(ValueError):
        restore_mixture(changed, meta['mixture'])
    bad = copy.deepcopy(meta['mixture'])
    bad['schema_version'] = 99
    with pytest.raises(ValueError, match='schema'):
        restore_mixture(frame, bad)
    bad = copy.deepcopy(meta['mixture'])
    bad['spec']['components'][0]['lower'] = 0.9
    with pytest.raises(ValueError):
        restore_mixture(frame, bad)
    bad = copy.deepcopy(meta['mixture'])
    bad['improvement_lineage'] = {}
    with pytest.raises(ValueError, match='结构'):
        restore_mixture(frame, bad)
    bad = copy.deepcopy(meta['mixture'])
    bad['schema_version'] = True
    with pytest.raises(ValueError, match='schema'):
        restore_mixture(frame, bad)


def test_model_terms_config_roundtrip_and_stale_rejection():
    spec = full_spec()
    frame, meta = create_mixture_design(spec)
    config = mixture_model_config(frame, meta['mixture'], 'Y1', 2,
                                  ('A', 'B', 'C', 'A*B'))
    response, degree, terms = restore_mixture_model(frame, meta['mixture'], config)
    assert (response, degree) == ('Y1', 2)
    assert terms == ('A', 'B', 'C', 'A*B')
    changed = frame.copy()
    changed.loc[0, '设定_T'] = 250
    with pytest.raises(ValueError, match='失效|已变化'):
        restore_mixture_model(changed, meta['mixture'], config)
