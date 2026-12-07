"""Compatibility import for the legacy worksheet UI."""
import sys
from worksheet_core import import_limits

sys.modules[__name__] = import_limits
