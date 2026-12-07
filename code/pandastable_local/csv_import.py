"""Compatibility import for the legacy worksheet UI."""
import sys
from worksheet_core import csv_import

sys.modules[__name__] = csv_import
