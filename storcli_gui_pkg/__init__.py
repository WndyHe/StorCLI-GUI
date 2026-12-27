# -*- coding: utf-8 -*-
"""StorCLI GUI modular package."""

from .app import App, main
from .constants import APP_ICON_B64, APP_TITLE, APP_VERSION

__all__ = ["APP_TITLE", "APP_VERSION", "APP_ICON_B64", "App", "main"]
