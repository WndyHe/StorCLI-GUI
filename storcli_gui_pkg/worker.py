# -*- coding: utf-8 -*-
"""Background StorCLI subprocess execution worker thread."""

import os
import subprocess
import threading
import time

from .config import decode_bytes
from .constants import CREATE_NO_WINDOW

class Worker(threading.Thread):
    def __init__(self, app):
        super().__init__(daemon=True)
        self.app = app

    def run(self):
        while True:
            job = self.app.cmd_q.get()
            if job is None:
                break
            exe, args, timeout, callback, ctrl, request_id, is_stale = job
            try:
                skip = bool(is_stale and is_stale())
            except Exception:
                skip = False
            if skip:
                result = {"ok": False, "skipped": True}
            else:
                result = self.execute(exe, args, timeout)
            result["args"] = args
            result["callback"] = callback
            result["ctrl"] = ctrl
            result["request_id"] = request_id
            self.app.result_q.put(result)

    def execute(self, exe, args, timeout):
        if not exe or not os.path.isfile(exe):
            return {"ok": False, "error": f"未找到 StorCLI 可执行文件: {exe or '(未设置)'}"}
        started = time.time()
        try:
            proc = subprocess.run([exe] + list(args), capture_output=True,
                                  timeout=timeout, cwd=os.path.dirname(exe),
                                  creationflags=CREATE_NO_WINDOW)
            return {"ok": True, "stdout": decode_bytes(proc.stdout),
                    "stderr": decode_bytes(proc.stderr),
                    "code": proc.returncode, "elapsed": time.time() - started}
        except subprocess.TimeoutExpired:
            return {"ok": False, "error": f"命令超时 ({timeout}s)", "elapsed": time.time() - started}
        except Exception as exc:
            return {"ok": False, "error": str(exc), "elapsed": time.time() - started}
