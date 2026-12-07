"""Compatibility import for the legacy worksheet UI."""
import sys
from worksheet_core import worksheet_selection

sys.modules[__name__] = worksheet_selection
