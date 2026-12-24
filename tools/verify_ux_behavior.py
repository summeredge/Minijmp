"""Compatibility entry for the current WebView2 workspace checks."""
import sys
from smoke_web_ui import main


if __name__ == '__main__':
    args = sys.argv[1:]
    main(['--output', args[0]] if len(args) == 1 and not args[0].startswith('-') else args)
