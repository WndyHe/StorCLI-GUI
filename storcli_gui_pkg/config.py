# -*- coding: utf-8 -*-
"""Environment helpers, StorCLI executable discovery, and JSON configuration."""

import ctypes
import json
import os
import sys

from .constants import CONFIG_FILENAME

def is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False



def decode_bytes(data):
    if not data:
        return ""
    for enc in ("utf-8", "gbk"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            pass
    return data.decode("utf-8", "replace")



def base_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))



def read_bundled_text(name):
    roots = []
    if getattr(sys, "_MEIPASS", ""):
        roots.append(sys._MEIPASS)
    roots.append(base_dir())
    for root in dict.fromkeys(roots):
        path = os.path.join(root, name)
        try:
            with open(path, "r", encoding="utf-8") as handle:
                return handle.read()
        except OSError:
            continue
    return ""



def default_app_config():
    return {
        "config_version": 1,
        "storcli_path": "",
        "auto_refresh": False,
        "auto_refresh_seconds": 30,
        "show_menubar": True,
    }



def app_config_path():
    return os.path.join(base_dir(), CONFIG_FILENAME)



def load_app_config(path):
    config = default_app_config()
    try:
        with open(path, "r", encoding="utf-8") as handle:
            stored = json.load(handle)
    except (OSError, ValueError, TypeError):
        return config
    if not isinstance(stored, dict):
        return config
    config["storcli_path"] = str(stored.get("storcli_path", "") or "")
    config["auto_refresh"] = bool(stored.get("auto_refresh", False))
    try:
        seconds = int(stored.get("auto_refresh_seconds", 30))
    except (TypeError, ValueError):
        seconds = 30
    config["auto_refresh_seconds"] = max(10, min(3600, seconds))
    config["show_menubar"] = bool(stored.get("show_menubar", True))
    return config



def save_app_config(path, config):
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    temporary = path + ".tmp"
    with open(temporary, "w", encoding="utf-8") as handle:
        json.dump(config, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    os.replace(temporary, path)



def find_storcli():
    here = base_dir()
    for folder in (here, os.getcwd()):
        for name in ("storcli64.exe", "storcli.exe"):
            path = os.path.join(folder, name)
            if os.path.isfile(path):
                return path
    return ""
