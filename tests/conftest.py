import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'code'))


@pytest.fixture(autouse=True)
def isolated_pi_session(monkeypatch):
    # A PI config picked in one test must not leak into the next test.
    import pi_reader
    monkeypatch.setattr(pi_reader, '_session_config_path', None)
