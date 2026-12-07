"""Compatibility import for the legacy worksheet UI."""
import sys
from worksheet_core import plot_data

sys.modules[__name__] = plot_data
