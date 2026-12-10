#!/usr/bin/env python3
"""Raining Md entry point.

The app lives in the `rainingmd` package. This file stays as the launcher that
PyInstaller, run.bat and the installer point at, and re-exports the public names
so `import main as ui` keeps working for installer.py and the tools.
"""
from rainingmd import APP_NAME, APP_VERSION, ORG_NAME  # noqa: F401
from rainingmd.app import App, main  # noqa: F401
from rainingmd.chrome import *  # noqa: F401,F403
from rainingmd.editor import *  # noqa: F401,F403
from rainingmd.render import *  # noqa: F401,F403
from rainingmd.theme import *  # noqa: F401,F403
from rainingmd.window import MainWindow  # noqa: F401

if __name__ == "__main__":
    main()
