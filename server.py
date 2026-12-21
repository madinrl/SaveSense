"""Compatibility entry point for launchers, evaluation and existing imports."""
import sys

from savesense.api import server

if __name__ == "__main__":
    server.main()
else:
    sys.modules[__name__] = server
