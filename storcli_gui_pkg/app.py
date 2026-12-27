# -*- coding: utf-8 -*-
"""Main application controller and entry point."""

import ctypes
import os
import queue
import re
import sys
import time
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from .config import (
    app_config_path, base_dir, find_storcli, is_admin, load_app_config,
    read_bundled_text, save_app_config,
)
from .constants import (
    APP_TITLE, APP_VERSION, ATTENTION_COLOR, CONTENT_BG, DANGER_COLOR,
    DEFAULT_TIMEOUT, HOVER_BG, MONO_FONT,
    SELECT_BG, SELECT_FG, TEXT_FG, UI_FONT, WINDOW_BG,
    enable_dpi_awareness,
)
from .dialogs import (
    BatterySummaryWindow, CreateVdDialog, CtrlFwDialog, ModifyDriveGroupDialog,
    PdFwDialog,
)
from .i18n import tr_desc, tr_state
from .parsers import (
    command_status, controller_health_tag, extract_drive_address,
    extract_text_status, is_ugood, iter_tables, parse_battery_payload,
    parse_json_output, parse_pd_records, parse_pd_rows,
    parse_vd_expansion_result, tag_for_state,
)
from .tabs import ConsoleTab, ControllerTab, DataTab, EventsTab, OverviewTab
from .ui_utils import (
    TaskProgressDialog, apply_app_icon, apply_menu_item_colors,
    bind_context_menu, build_text, set_widget_enabled, show_result_window,
    show_structured,
)
from .worker import Worker

class App:
    def __init__(self, root):
        self.root = root
        self.cmd_q = queue.Queue()
        self.result_q = queue.Queue()
        self.pending = 0
        self.visible_pending = 0
        self._silent_requests = set()
        self._poll_job = None
        self.request_seq = 0
        self.controller_refresh_seq = 0
        self._ctrl_all_cache = {}
        self._ctrl_all_inflight = {}
        self._dirty_tabs = set()
        self.operation_active = False
        self.operation_title = ""
        self.config_path = app_config_path()
        self.config = load_app_config(self.config_path)
        self.show_menubar = bool(self.config.get("show_menubar", True))
        self.menubar = None
        self.auto_refresh_var = tk.BooleanVar(
            value=bool(self.config.get("auto_refresh", False)))
        self.auto_refresh_seconds = tk.StringVar(
            value=str(self.config.get("auto_refresh_seconds", 30)))
        self._auto_refresh_job = None
        self._window_was_minimized = False
        self._restore_redraw_job = None
        self.current_ctrl = None
        self.controllers = []
        self.controller_health = {}
        self.bbu_summary_window = None
        self.last_path = None
        self.worker = Worker(self)
        self.worker.start()
        root.title(f"{APP_TITLE} v{APP_VERSION}")
        root.geometry("1320x840")
        root.minsize(1024, 640)
        root.configure(background=WINDOW_BG)
        root.option_add("*Background", WINDOW_BG)
        root.option_add("*Foreground", TEXT_FG)
        root.option_add("*selectBackground", SELECT_BG)
        root.option_add("*selectForeground", SELECT_FG)
        root.option_add("*Menu.background", CONTENT_BG)
        root.option_add("*Menu.foreground", TEXT_FG)
        root.option_add("*Menu.activeBackground", HOVER_BG)
        root.option_add("*Menu.activeForeground", TEXT_FG)
        root.option_add("*Listbox.selectBackground", HOVER_BG)
        root.option_add("*Listbox.selectForeground", TEXT_FG)
        root.option_add("*TCombobox*Listbox.background", CONTENT_BG)
        root.option_add("*TCombobox*Listbox.foreground", TEXT_FG)
        root.option_add("*TCombobox*Listbox.selectBackground", HOVER_BG)
        root.option_add("*TCombobox*Listbox.selectForeground", TEXT_FG)
        style = ttk.Style(root)
        try:
            style.theme_use("vista")
        except Exception:
            pass
        style.configure(".", background=WINDOW_BG, foreground=TEXT_FG)
        style.configure("TFrame", background=WINDOW_BG)
        style.configure("TLabelframe", background=WINDOW_BG)
        style.configure("TLabelframe.Label", background=WINDOW_BG, foreground=TEXT_FG)
        style.configure("TLabel", font=UI_FONT, background=WINDOW_BG, foreground=TEXT_FG)
        style.configure("TButton", font=UI_FONT)
        style.configure("TEntry", fieldbackground=CONTENT_BG, foreground=TEXT_FG)
        style.configure("TCombobox", fieldbackground=CONTENT_BG,
                        background=CONTENT_BG, foreground=TEXT_FG)
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", CONTENT_BG)],
            foreground=[("readonly", TEXT_FG)])
        style.configure("TSpinbox", fieldbackground=CONTENT_BG, foreground=TEXT_FG)
        style.configure("Treeview", font=UI_FONT, rowheight=24,
                        background=CONTENT_BG, fieldbackground=CONTENT_BG,
                        foreground=TEXT_FG)
        style.map(
            "Treeview",
            background=[("selected", SELECT_BG)],
            foreground=[])
        style.configure("TNotebook", background=WINDOW_BG)
        style.configure("TNotebook.Tab", foreground=TEXT_FG)
        self.build_ui()
        self.install_window_paint_guard()
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        root.bind("<F5>", self.on_f5)
        root.bind("<F1>", self.show_help)
        self.refresh_controllers()
        self.schedule_auto_refresh()

    def install_window_paint_guard(self):
        self.root.update_idletasks()
        try:
            disabled = ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                self.root.winfo_id(), 3, ctypes.byref(disabled), ctypes.sizeof(disabled))
        except Exception:
            pass
        self.root.bind("<Unmap>", self.on_root_unmap, add="+")
        self.root.bind("<Map>", self.on_root_map, add="+")
        self.root.bind("<Visibility>", self.on_root_visibility, add="+")

    def on_root_unmap(self, event):
        if event.widget is self.root:
            self.root.after_idle(self.mark_window_minimized)

    def mark_window_minimized(self):
        if self.root.state() == "iconic":
            self._window_was_minimized = True

    def on_root_map(self, event):
        if event.widget is not self.root or not self._window_was_minimized:
            return
        self._window_was_minimized = False
        if self._restore_redraw_job is not None:
            return
        self._restore_redraw_job = self.root.after_idle(self.redraw_after_restore)

    def on_root_visibility(self, event):
        if event.widget is self.root and self._window_was_minimized:
            self.on_root_map(event)

    def redraw_after_restore(self):
        self._restore_redraw_job = None
        if self.root.state() != "normal":
            return
        try:
            self.root.update_idletasks()
            flags = 0x0001 | 0x0004 | 0x0080 | 0x0100
            ctypes.windll.user32.RedrawWindow(
                self.root.winfo_id(), None, None, flags)
        except Exception:
            pass

    def build_ui(self):
        root = self.root
        self.status_var = tk.StringVar(value="就绪")
        statusbar = ttk.Frame(root)
        statusbar.pack(side="bottom", fill="x")
        ttk.Label(statusbar, textvariable=self.status_var, font=UI_FONT,
                  anchor="w").pack(side="left", padx=8, pady=3)
        ttk.Label(statusbar, text="F5 刷新当前页", font=UI_FONT,
                  foreground="#666").pack(side="right", padx=8)
        self.auto_refresh_spin = ttk.Spinbox(
            statusbar, from_=10, to=3600, width=6,
            textvariable=self.auto_refresh_seconds)
        self.auto_refresh_spin.pack(side="right", padx=(2, 0))
        self.auto_refresh_spin.bind(
            "<FocusOut>", self.on_auto_refresh_changed)
        self.auto_refresh_spin.bind(
            "<Return>", self.on_auto_refresh_changed)
        ttk.Label(statusbar, text="秒", font=UI_FONT).pack(side="right")
        ttk.Checkbutton(
            statusbar, text="自动刷新", variable=self.auto_refresh_var,
            command=self.on_auto_refresh_changed).pack(side="right", padx=(12, 2))
        topbar = ttk.Frame(root)
        topbar.pack(side="top", fill="x", padx=8, pady=(8, 2))
        ttk.Label(topbar, text="StorCLI:").pack(side="left")
        configured_path = str(self.config.get("storcli_path", "") or "").strip()
        initial_path = (
            configured_path if os.path.isfile(configured_path)
            else find_storcli())
        self.path_var = tk.StringVar(value=initial_path)
        self.last_path = initial_path
        self.path_short_var = tk.StringVar(
            value=os.path.basename(initial_path) if initial_path else "未找到")
        ttk.Label(topbar, textvariable=self.path_short_var, font=MONO_FONT,
                  foreground="#555").pack(side="left", padx=(6, 8))
        ttk.Button(topbar, text="配置...", command=self.open_settings).pack(side="left")
        ttk.Button(topbar, text="打开目录", command=self.open_folder).pack(side="left", padx=(6, 0))
        self.refresh_ctrl_btn = ttk.Button(
            topbar, text="刷新控制器", command=self.refresh_controllers)
        self.refresh_ctrl_btn.pack(side="left", padx=(8, 0))
        self.refresh_all_btn = ttk.Button(
            topbar, text="刷新全部",
            command=lambda: self.reload_tabs(force=True, all_tabs=True),
            state="disabled")
        self.refresh_all_btn.pack(side="left", padx=(6, 0))
        if is_admin():
            ttk.Label(topbar, text="● 管理员", foreground="#0a7d32", font=UI_FONT).pack(side="left", padx=10)
        else:
            ttk.Label(topbar, text="● 非管理员, 多数操作将失败", foreground="#c62828",
                      font=UI_FONT).pack(side="left", padx=10)
            ttk.Button(topbar, text="以管理员身份重启", command=self.restart_elevated).pack(side="left")
        self.banner_raw = ""
        self.banner_frame = tk.Frame(root, background="#fff7e0")
        self.banner_lbl = tk.Label(
            self.banner_frame, text="", font=UI_FONT, foreground="#7a4b00",
            background="#fff7e0", wraplength=1080, justify="left",
            anchor="w", padx=8, pady=5)
        self.banner_detail_btn = tk.Button(
            self.banner_frame, text="查看详情", command=self.show_banner_detail,
            bg="#fff7e0", fg="#1565c0", relief="flat", font=UI_FONT)
        self.body = ttk.Frame(root)
        self.body.pack(fill="both", expand=True, padx=8, pady=4)
        left = ttk.Frame(self.body, width=280)
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        ttk.Label(left, text="控制器列表", font=(UI_FONT[0], UI_FONT[1], "bold")).pack(anchor="w", pady=(2, 4))
        self.sidebar = ttk.Treeview(left, show="tree", selectmode="browse", height=14)
        self.sidebar.pack(fill="both", expand=True)
        self.sidebar.bind("<<TreeviewSelect>>", self.on_ctrl_select)
        self.sidebar.tag_configure("good", foreground="#0a7d32")
        self.sidebar.tag_configure("attention", foreground=ATTENTION_COLOR)
        self.sidebar.tag_configure("error", foreground=DANGER_COLOR)
        self.ctrl_info_var = tk.StringVar(value="")
        ttk.Label(left, textvariable=self.ctrl_info_var, font=UI_FONT, wraplength=260,
                  justify="left").pack(anchor="w", pady=(6, 0))
        right = ttk.Frame(self.body)
        right.pack(side="left", fill="both", expand=True, padx=(8, 0))
        self.nb = ttk.Notebook(right)
        self.nb.pack(fill="both", expand=True)
        self.tab_overview = OverviewTab(self.nb, self)
        self.tab_ctrl = ControllerTab(self.nb, self)
        self.tab_vd = DataTab(self.nb, self, lambda n: [f"/c{n}/vall", "show"], buttons=(
            ("详情", self.vd_details),
            ("修改磁盘组...", self.vd_expand),
            ("初始化(快)", lambda: self.vd_init("fast"), "danger"),
            ("初始化(全)", lambda: self.vd_init("full"), "danger"),
            ("删除", self.vd_delete, "danger"),
            ("新建...", self.create_vd),
        ), show_raw_hint=False)
        self.tab_pd = DataTab(self.nb, self, lambda n: [f"/c{n}/eall/sall", "show"], buttons=(
            ("详情", self.pd_details),
            ("定位灯 开", self.pd_locate_on),
            ("定位灯 关", self.pd_locate_off),
            ("开始重建", self.pd_rebuild_start),
            ("停止重建", self.pd_rebuild_stop),
            ("置为正常 (Good)", self.pd_set_good, "danger"),
        ), show_export=False, show_raw_hint=False)
        self.tab_encl = DataTab(self.nb, self, lambda n: [f"/c{n}/eall", "show"], buttons=(
            ("详情", self.encl_details),
        ))
        self.tab_events = EventsTab(self.nb, self)
        self.tab_console = ConsoleTab(self.nb, self)
        self.tabs = [self.tab_overview, self.tab_ctrl, self.tab_vd,
                     self.tab_pd, self.tab_encl, self.tab_events, self.tab_console]
        self.nb.add(self.tab_overview.frame, text="  概览  ")
        self.nb.add(self.tab_ctrl.frame, text="  控制器  ")
        self.nb.add(self.tab_vd.frame, text="  虚拟盘  ")
        self.nb.add(self.tab_pd.frame, text="  物理盘  ")
        self.nb.add(self.tab_encl.frame, text="  背板  ")
        self.nb.add(self.tab_events.frame, text="  事件日志  ")
        self.nb.add(self.tab_console.frame, text="  命令控制台  ")
        self.nb.bind("<<NotebookTabChanged>>", self.on_tab_changed)
        bind_context_menu(self.sidebar, self._sidebar_menu_entries)
        bind_context_menu(self.tab_overview.kv_tree, lambda: [
            ("复制值", self._copy_kv_value),
            ("复制行", lambda: self._copy_tree_row(self.tab_overview.kv_tree))])
        bind_context_menu(self.tab_overview.tbl_tree, lambda: [
            ("复制行", lambda: self._copy_tree_row(self.tab_overview.tbl_tree))])
        bind_context_menu(self.tab_vd.tree, self._vd_menu_entries)
        bind_context_menu(self.tab_pd.tree, self._pd_menu_entries)
        bind_context_menu(self.tab_encl.tree, self._encl_menu_entries)
        self.build_menu()
        self.update_all_button_states()

    def _sidebar_menu_entries(self):
        idle = not self.operation_active
        has_ctrl = self.current_ctrl is not None
        ok = idle and has_ctrl
        return [
            ("重新检测控制器", self.op_rescan, None, idle),
            "-",
            ("开始巡检", self.op_patrol_start, None, ok),
            ("停止巡检", self.op_patrol_stop, None, ok),
            ("巡检状态", self.op_patrol_show, None, has_ctrl),
            "-",
            ("查看外来配置", self.op_foreign_show, None, has_ctrl),
            ("导入外来配置", self.op_foreign_import, "danger", ok),
            ("删除外来配置", self.op_foreign_del, "danger", ok),
            "-",
            ("BBU / CacheVault 信息...", self.op_bbu, None, has_ctrl),
            ("控制器固件更新...", self.ctrl_fw, "danger", ok),
            ("报警状态", self.op_alarm_show, None, has_ctrl),
            ("开启报警", self.op_alarm_on, None, ok),
            ("关闭报警", self.op_alarm_off, None, ok),
            "-",
            ("清除控制器全部配置 (危险!)", self.op_clear_config, "danger", ok),
        ]

    def _vd_menu_entries(self):
        valid = (
            self.current_ctrl is not None
            and self.tab_vd.loaded_ctrl == self.current_ctrl)
        idle = valid and not self.operation_active
        sel = self.tab_vd.tree.selection()
        row = self.tab_vd.row_data.get(sel[0]) if sel else None
        has_row = row is not None
        state = str(self.tab_vd.row_state(row)).lower() if has_row else ""
        can_modify = idle and has_row and any(
            w in state for w in ("optl", "optimal", "opt"))
        can_init = idle and has_row and not any(
            w in state for w in ("init", "rbld", "rebuild"))
        return [
            ("详情", self.vd_details, None, valid and has_row),
            ("修改磁盘组...", self.vd_expand, None, can_modify),
            ("初始化(快)", lambda: self.vd_init("fast"), "danger", can_init),
            ("初始化(全)", lambda: self.vd_init("full"), "danger", can_init),
            ("删除...", self.vd_delete, "danger", idle and has_row),
            ("新建...", self.create_vd, None, idle),
            "-",
            ("复制行", lambda: self._copy_tree_row(self.tab_vd.tree), None, has_row),
        ]

    def _pd_menu_entries(self):
        valid = (
            self.current_ctrl is not None
            and self.tab_pd.loaded_ctrl == self.current_ctrl)
        idle = valid and not self.operation_active
        sel = self.tab_pd.tree.selection()
        row = self.tab_pd.row_data.get(sel[0]) if sel else None
        has_row = row is not None
        state = str(self.tab_pd.row_state(row)).lower() if has_row else ""
        can_rbld_start = idle and has_row and not any(
            w in state for w in ("rbld", "rebuild", "init"))
        can_rbld_stop = idle and has_row and (
            "rbld" in state or "rebuild" in state
            or tag_for_state(state) == "orange")
        return [
            ("详情", self.pd_details, None, valid and has_row),
            ("定位灯 开", self.pd_locate_on, None, idle and has_row),
            ("定位灯 关", self.pd_locate_off, None, idle and has_row),
            ("开始重建", self.pd_rebuild_start, None, can_rbld_start),
            ("停止重建", self.pd_rebuild_stop, None, can_rbld_stop),
            ("置为在线 (Online)", self.pd_set_online, None,
             idle and has_row and "offln" in state),
            ("置为离线 (Offline)", self.pd_set_offline, "danger",
             idle and has_row and "onln" in state),
            ("置为 Missing", self.pd_set_missing, "danger",
             idle and has_row and any(w in state for w in ("onln", "offln"))),
            ("转为 JBOD", self.pd_set_jbod, "danger",
             idle and has_row and "ugood" in state),
            ("置为正常 (Good)", self.pd_set_good, "danger",
             idle and has_row and any(w in state for w in ("ubad", "jbod"))),
            "-",
            ("添加热备盘", self.pd_add_hs, None, idle and has_row),
            ("删除热备盘", self.pd_del_hs, None, idle and has_row),
            "-",
            ("SMART 信息", self.pd_smart, None, valid and has_row),
            ("错误计数", self.pd_errcnt, None, valid and has_row),
            ("固件更新进度", self.pd_fw_status, None, valid and has_row),
            ("固件更新...", self.pd_fw, None, idle),
            "-",
            ("复制行", lambda: self._copy_tree_row(self.tab_pd.tree), None, has_row),
        ]

    def _encl_menu_entries(self):
        valid = (
            self.current_ctrl is not None
            and self.tab_encl.loaded_ctrl == self.current_ctrl)
        sel = self.tab_encl.tree.selection()
        has_row = bool(sel and self.tab_encl.row_data.get(sel[0]) is not None)
        return [
            ("详情", self.encl_details, None, valid and has_row),
            ("复制行", lambda: self._copy_tree_row(self.tab_encl.tree), None, has_row),
        ]

    def build_menu(self):
        menubar = tk.Menu(self.root)
        self.menubar = menubar
        misc = tk.Menu(menubar, tearoff=0)
        misc.add_command(label="配置...", command=self.open_settings)
        misc.add_separator()
        misc.add_command(label="打开程序目录", command=self.open_program_folder)
        misc.add_command(label="打开配置目录", command=self.open_config_folder)
        misc.add_command(label="打开 StorCLI 目录", command=self.open_folder)
        menubar.add_cascade(label="杂项", menu=misc)
        helpm = tk.Menu(menubar, tearoff=0)
        helpm.add_command(label="使用帮助", command=self.show_help, accelerator="F1")
        helpm.add_command(label="关于", command=self.about)
        menubar.add_cascade(label="帮助", menu=helpm)
        apply_menu_item_colors(menubar)
        self.apply_menubar_visibility()

    def apply_menubar_visibility(self):
        if self.menubar is None:
            return
        self.root.config(menu=self.menubar if self.show_menubar else "")

    # -- 命令执行

    @staticmethod
    def controller_from_args(args):
        for arg in list(args)[:2]:
            match = re.match(r"^/c(\d+)(?:/|$)", str(arg))
            if match:
                return int(match.group(1))
        return None

    def run_cmd(self, args, on_done, timeout=DEFAULT_TIMEOUT, ctrl=None,
                is_stale=None, silent=False):
        self.pending += 1
        self.request_seq += 1
        req_id = self.request_seq
        if ctrl is None:
            ctrl = self.controller_from_args(args)
        if silent:
            self._silent_requests.add(req_id)
        else:
            self.visible_pending += 1
            if not self.operation_active:
                self.status_var.set(f"执行中: storcli64 {' '.join(args)}")
            self.root.config(cursor="watch")
        self.cmd_q.put((
            self.path_var.get().strip(), list(args), timeout, on_done,
            ctrl, req_id, is_stale))
        self._ensure_polling()

    def _ensure_polling(self):
        if self._poll_job is None:
            self._poll_job = self.root.after(120, self.poll_results)

    def invalidate_ctrl_cache(self, ctrl=None):
        if ctrl is None:
            self._ctrl_all_cache.clear()
        else:
            self._ctrl_all_cache.pop(ctrl, None)

    def fetch_controller_all(self, ctrl, callback, force=False, silent=False,
                             is_stale=None):
        """Deduplicate and briefly cache `/cX show all J` across tabs and health checks."""
        if not force:
            cached = self._ctrl_all_cache.get(ctrl)
            if cached and (time.monotonic() - cached[0]) < 3.0:
                cached_res = cached[1]

                def deliver_cached():
                    if is_stale and is_stale():
                        return
                    callback(cached_res)

                self.root.after_idle(deliver_cached)
                return
            inflight = self._ctrl_all_inflight.get(ctrl)
            if inflight is not None:
                inflight.append((callback, is_stale))
                return

        subscribers = [(callback, is_stale)]
        self._ctrl_all_inflight[ctrl] = subscribers
        refresh_seq = self.controller_refresh_seq

        def any_active():
            return any(not (check and check()) for _cb, check in subscribers)

        def on_complete(res):
            if self._ctrl_all_inflight.get(ctrl) is subscribers:
                del self._ctrl_all_inflight[ctrl]
            if res.get("ok"):
                self._ctrl_all_cache[ctrl] = (time.monotonic(), res)
                self.on_controller_health(res, ctrl, refresh_seq)
            for cb, stale_check in list(subscribers):
                if stale_check and stale_check():
                    continue
                cb(res)

        self.run_cmd(
            [f"/c{ctrl}", "show", "all", "J"], on_complete,
            timeout=DEFAULT_TIMEOUT, ctrl=ctrl,
            is_stale=lambda: not any_active(), silent=silent)

    def require_operation_idle(self):
        if not self.operation_active:
            return True
        messagebox.showwarning(
            APP_TITLE,
            f"操作正在进行: {self.operation_title}\n\n"
            "请等待当前操作结束，再执行新的阵列配置或固件操作。",
            parent=self.root)
        return False

    def begin_operation(self, title):
        if not self.require_operation_idle():
            return False
        self.operation_active = True
        self.operation_title = title
        self.status_var.set(f"操作进行中: {title}")
        self.update_all_button_states()
        return True

    def end_operation(self):
        self.operation_active = False
        self.operation_title = ""
        self.update_all_button_states()
        if self.visible_pending == 0:
            self.status_var.set("就绪")

    def run_exclusive_cmd(self, args, on_done, title, timeout=DEFAULT_TIMEOUT, ctrl=None):
        if not self.begin_operation(title):
            return False

        def done(res):
            try:
                on_done(res)
            finally:
                self.end_operation()

        try:
            self.run_cmd(args, done, timeout=timeout, ctrl=ctrl)
        except Exception:
            self.end_operation()
            raise
        return True

    def poll_results(self):
        self._poll_job = None
        try:
            while True:
                res = self.result_q.get_nowait()
                self.pending = max(0, self.pending - 1)
                req_id = res.get("request_id")
                was_silent = req_id in self._silent_requests
                self._silent_requests.discard(req_id)
                if not was_silent:
                    self.visible_pending = max(0, self.visible_pending - 1)
                callback = res.pop("callback", None)
                if not res.get("skipped"):
                    try:
                        if callback:
                            callback(res)
                    except Exception as exc:
                        messagebox.showerror(
                            APP_TITLE, f"界面处理出错: {exc}", parent=self.root)
                if self.visible_pending == 0 and not self.operation_active:
                    self.status_var.set("就绪")
                    self.root.config(cursor="")
        except queue.Empty:
            pass
        if self.pending > 0:
            self._poll_job = self.root.after(120, self.poll_results)

    # -- 控制器发现

    def refresh_controllers(self):
        self.close_battery_summary()
        self.invalidate_ctrl_cache()
        self.controller_refresh_seq += 1
        seq = self.controller_refresh_seq
        self.controllers = []
        self.controller_health = {}
        self.current_ctrl = None
        self.update_all_button_states()
        self.sidebar.delete(*self.sidebar.get_children())
        self.ctrl_info_var.set("正在检测控制器...")
        self.banner(None)
        self.run_cmd(["show", "ctrlcount", "J"],
                     lambda res: self.on_ctrl_count(res, seq))

    def on_ctrl_count(self, res, seq):
        if seq != self.controller_refresh_seq:
            return
        count = None
        if res.get("ok"):
            try:
                payload = parse_json_output(res["stdout"])
                count = int(payload["Controllers"][0]["Response Data"]["Controller Count"])
            except Exception:
                m = re.search(r"Controller Count\s*=\s*(\d+)", res.get("stdout", ""))
                count = int(m.group(1)) if m else None
        self.ctrl_count = count or 0
        if count is None or count == 0:
            if not is_admin():
                msg = ("未检测到控制器。StorCLI 需要管理员权限，"
                       "请点击右上角「以管理员身份重启」。")
            elif res.get("ok"):
                msg = "未检测到 Broadcom / LSI 控制器。可展开详情查看 StorCLI 原始反馈。"
            else:
                msg = f"控制器检测失败: {res.get('error', '')}"
            detail = res.get("stdout", "") if res.get("ok") else res.get("error", "")
            self.banner(msg, detail)
            self.ctrl_info_var.set("未发现控制器")
            return
        self.run_cmd(["/call", "show", "J"],
                     lambda result: self.on_call_show(result, seq))

    def on_call_show(self, res, seq):
        if seq != self.controller_refresh_seq:
            return
        found = []
        if res.get("ok"):
            try:
                payload = parse_json_output(res["stdout"])
                for idx, entry in enumerate(payload.get("Controllers", [])):
                    if not isinstance(entry, dict):
                        continue
                    try:
                        cid = int(entry["Command Status"]["Controller"])
                    except Exception:
                        cid = idx
                    rd = entry.get("Response Data", {})
                    model = str(rd.get("Product Name", "")) if isinstance(rd, dict) else ""
                    found.append((cid, model))
            except Exception:
                pass
            if not found:
                try:
                    payload = parse_json_output(res["stdout"])
                    for _title, headers, rows in iter_tables(payload["Controllers"][0].get("Response Data", {})):
                        upper = [str(h).strip().upper() for h in headers]
                        if "CTL" in upper and "MODEL" in upper:
                            for row in rows:
                                cid = None
                                model = ""
                                for key, value in row.items():
                                    if str(key).strip().upper() == "CTL":
                                        m = re.search(r"\d+", str(value))
                                        cid = int(m.group(0)) if m else None
                                    if str(key).strip().upper() == "MODEL":
                                        model = str(value)
                                if cid is not None:
                                    found.append((cid, model))
                            break
                except Exception:
                    pass
        if not found:
            m = re.findall(r"Controller\s*=\s*(\d+)", res.get("stdout", "") or "")
            found = [(int(x), "") for x in dict.fromkeys(m)]
        if not found and getattr(self, "ctrl_count", 0):
            found = [(i, "") for i in range(self.ctrl_count)]
        if not found:
            self.banner("检测到控制器数量大于 0, 但无法解析列表。可在「命令控制台」执行 /call show 查看原始输出。")
            self.ctrl_info_var.set("")
            return
        self.controllers = found
        for cid, model in found:
            self.sidebar.insert("", "end", iid=f"c{cid}",
                                text=f"控制器 {cid}    {model}".strip())
        first = found[0][0]
        self.sidebar.selection_set(f"c{first}")
        self.sidebar.focus(f"c{first}")
        self.current_ctrl = first
        self.ctrl_info_var.set(f"共发现 {len(found)} 个控制器")
        self.reload_tabs(force=True, all_tabs=False)
        self.refresh_controller_healths(found, seq)
        self.update_all_button_states()

    def refresh_controller_healths(self, found, seq):
        for cid, _model in found:
            self.fetch_controller_all(
                cid,
                lambda res, controller_id=cid, request_seq=seq:
                    self.on_controller_health(res, controller_id, request_seq),
                force=False, silent=True,
                is_stale=lambda request_seq=seq:
                    request_seq != self.controller_refresh_seq)

    def on_controller_health(self, res, cid, seq):
        if seq != self.controller_refresh_seq:
            return
        status = ""
        if res.get("ok"):
            try:
                payload = parse_json_output(res.get("stdout", ""))
                rd = payload["Controllers"][0].get("Response Data", {}) or {}
                status_block = rd.get("Status", {})
                if isinstance(status_block, dict):
                    status = str(status_block.get("Controller Status", "")).strip()
            except Exception:
                pass
            if not status:
                match = re.search(
                    r"Controller Status\s*[:=]\s*([^\r\n]+)",
                    res.get("stdout", "") or "", re.I)
                if match:
                    status = match.group(1).strip()
        tag = controller_health_tag(status)
        self.controller_health[cid] = status
        item_id = f"c{cid}"
        if self.sidebar.exists(item_id):
            self.sidebar.item(item_id, tags=(tag,) if tag else ())

    def on_ctrl_select(self, _event=None):
        sel = self.sidebar.selection()
        if not sel:
            return
        try:
            cid = int(sel[0][1:])
        except ValueError:
            return
        if cid == self.current_ctrl:
            return
        self.close_battery_summary()
        self.current_ctrl = cid
        self.reload_tabs(force=False, all_tabs=False)
        self.update_all_button_states()

    def active_tab(self):
        try:
            return self.tabs[self.nb.index(self.nb.select())]
        except Exception:
            return self.tab_overview

    def on_tab_changed(self, _event=None):
        if self.current_ctrl is None:
            return
        tab = self.active_tab()
        if tab in self._dirty_tabs:
            self._dirty_tabs.discard(tab)
            if hasattr(tab, "load"):
                tab.load()

    def reload_tabs(self, force=True, all_tabs=False):
        if force:
            self.invalidate_ctrl_cache(self.current_ctrl)
        self.tab_events.prepare_controller(self.current_ctrl)
        data_tabs = (
            self.tab_overview, self.tab_ctrl, self.tab_vd,
            self.tab_pd, self.tab_encl)
        if all_tabs:
            self._dirty_tabs.clear()
            for tab in data_tabs:
                tab.load(force=force)
        else:
            current = self.active_tab()
            self._dirty_tabs = set(data_tabs)
            if current in self._dirty_tabs:
                self._dirty_tabs.discard(current)
                current.load(force=force)
            else:
                self._dirty_tabs.discard(self.tab_overview)
                self.tab_overview.load(force=force)
        self.update_all_button_states()

    def refresh_after_mutation(self, ctrl=None):
        target = self.current_ctrl if ctrl is None else ctrl
        self.invalidate_ctrl_cache(target)
        if target != self.current_ctrl:
            return
        self.reload_tabs(force=True, all_tabs=False)

    def schedule_auto_refresh(self):
        if self._auto_refresh_job is not None:
            try:
                self.root.after_cancel(self._auto_refresh_job)
            except Exception:
                pass
            self._auto_refresh_job = None
        if not self.auto_refresh_var.get():
            return
        try:
            seconds = max(10, int(self.auto_refresh_seconds.get()))
        except ValueError:
            seconds = 30
            self.auto_refresh_seconds.set("30")
        self._auto_refresh_job = self.root.after(seconds * 1000, self.run_auto_refresh)

    def on_auto_refresh_changed(self, _event=None):
        self.schedule_auto_refresh()
        self.save_config()

    def config_snapshot(self):
        try:
            seconds = int(self.auto_refresh_seconds.get())
        except ValueError:
            seconds = 30
        return {
            "config_version": 1,
            "storcli_path": self.path_var.get().strip(),
            "auto_refresh": bool(self.auto_refresh_var.get()),
            "auto_refresh_seconds": max(10, min(3600, seconds)),
            "show_menubar": bool(self.show_menubar),
        }

    def save_config(self, notify=False):
        self.config = self.config_snapshot()
        try:
            save_app_config(self.config_path, self.config)
            return True
        except OSError as exc:
            if notify:
                messagebox.showerror(
                    APP_TITLE, f"配置保存失败:\n{exc}", parent=self.root)
            return False

    def open_config_folder(self):
        folder = os.path.dirname(self.config_path)
        if folder and os.path.isdir(folder):
            os.startfile(folder)

    def run_auto_refresh(self):
        self._auto_refresh_job = None
        if not self.auto_refresh_var.get():
            return
        if (not self.operation_active and self.pending == 0
                and self.current_ctrl is not None):
            try:
                tab = self.active_tab()
                if tab in (self.tab_overview, self.tab_ctrl):
                    tab.load(force=True)
                elif hasattr(tab, "load"):
                    tab.load()
            except Exception:
                pass
        self.schedule_auto_refresh()

    def update_data_action_state(self, tab):
        valid = (
            self.current_ctrl is not None
            and tab.loaded_ctrl == self.current_ctrl
            and not self.operation_active)
        selection = tab.tree.selection()
        row = tab.row_data.get(selection[0]) if selection else None
        state = str(tab.row_state(row)).lower() if row else ""
        enabled = {}
        if tab is self.tab_pd:
            enabled = {
                "详情": bool(row),
                "定位灯 开": bool(row),
                "定位灯 关": bool(row),
                "开始重建": bool(row) and not any(
                    word in state for word in ("rbld", "rebuild", "init")),
                "停止重建": bool(row) and (
                    "rbld" in state or "rebuild" in state
                    or tag_for_state(state) == "orange"),
                "置为正常 (Good)": bool(row) and any(
                    word in state for word in ("ubad", "jbod")),
            }
        elif tab is self.tab_vd:
            enabled = {
                "详情": bool(row),
                "修改磁盘组...": bool(row) and any(
                    word in state for word in ("optl", "optimal", "opt")),
                "初始化(快)": bool(row) and not any(
                    word in state for word in ("init", "rbld", "rebuild")),
                "初始化(全)": bool(row) and not any(
                    word in state for word in ("init", "rbld", "rebuild")),
                "删除": bool(row),
                "新建...": True,
            }
        elif tab is self.tab_encl:
            enabled = {"详情": bool(row)}
        for label, widget in tab.button_widgets.items():
            set_widget_enabled(
                widget, valid and enabled.get(label, False))
        if hasattr(tab, "update_button_states"):
            tab.update_button_states()

    def update_all_button_states(self):
        set_widget_enabled(
            getattr(self, "refresh_ctrl_btn", None),
            not self.operation_active)
        set_widget_enabled(
            getattr(self, "refresh_all_btn", None),
            self.current_ctrl is not None and not self.operation_active)
        for tab in getattr(self, "tabs", []):
            update = getattr(tab, "update_button_states", None)
            if update:
                update()
        for tab in (self.tab_vd, self.tab_pd, self.tab_encl):
            self.update_data_action_state(tab)

    def tab_double_click(self, tab):
        if tab is self.tab_pd:
            self.pd_details()
        elif tab is self.tab_vd:
            self.vd_details()
        elif tab is self.tab_encl:
            self.encl_details()

    # -- 物理盘操作

    def pd_address(self):
        ctrl = self.tab_pd.loaded_ctrl
        if ctrl is None or ctrl != self.current_ctrl:
            messagebox.showerror(APP_TITLE, "当前物理盘表格不属于已选择的控制器，请刷新后重试。",
                                 parent=self.root)
            return None
        row = self.tab_pd.selected_dict()
        if row is None:
            return None
        addr = extract_drive_address(row)
        if addr:
            return ctrl, addr[0], addr[1]
        messagebox.showerror(APP_TITLE, "无法从所选行解析出 Enclosure:Slot 信息。", parent=self.root)
        return None

    def pd_current_state(self):
        row = self.tab_pd.selected_dict()
        if not row:
            return None
        for key, value in row.items():
            if str(key).strip().lower() == "state":
                return str(value).strip()
        return None

    PD_STATE_REQUIRE = {
        "good": (["ubad", "jbod"], "未配置(坏) UBad / 直通 JBOD"),
        "jbod": (["ugood"], "未配置(好) UGood"),
        "online": (["offln"], "离线 Offln"),
        "offline": (["onln"], "在线 Onln"),
        "missing": (["onln", "offln"], "在线 Onln / 离线 Offln"),
    }

    def pd_check_state(self, op_key):
        need, label = self.PD_STATE_REQUIRE[op_key]
        state = self.pd_current_state()
        if not state:
            return True
        low = state.lower()
        if any(w in low for w in need):
            return True
        messagebox.showwarning(
            APP_TITLE,
            f"当前物理盘状态: {tr_state(state)}\n\n"
            f"此操作仅适用于状态为 {label} 的物理盘,\n"
            "storcli 会拒绝执行, 已阻止本次操作。",
            parent=self.root)
        return False

    def pd_details(self):
        addr = self.pd_address()
        if not addr:
            return
        ctrl, eid, slt = addr
        args = [f"/c{ctrl}/e{eid}/s{slt}", "show", "all", "J"]
        self.run_cmd(args, lambda res: show_structured(self, f"物理盘 {eid}:{slt} 详情", res, " ".join(args)),
                     ctrl=ctrl)

    def pd_locate_on(self):
        addr = self.pd_address()
        if addr:
            self.pd_action(addr, ["start", "locate"], "点亮定位灯")

    def pd_locate_off(self):
        addr = self.pd_address()
        if addr:
            self.pd_action(addr, ["stop", "locate"], "关闭定位灯")

    def pd_rebuild_start(self):
        addr = self.pd_address()
        if addr:
            self.pd_action(addr, ["start", "rebuild"], "开始重建", confirm=True)

    def pd_rebuild_stop(self):
        addr = self.pd_address()
        if addr:
            self.pd_action(addr, ["stop", "rebuild"], "停止重建", confirm=True)

    def pd_set_good(self):
        if not self.pd_check_state("good"):
            return
        addr = self.pd_address()
        if addr:
            state = (self.pd_current_state() or "").lower()
            force = "jbod" in state
            tail = ["set", "good"] + (["force"] if force else [])
            if force:
                note = "将物理盘标记为 Unconfigured(Good)。\n当前为 JBOD 状态, 需要 force 参数, 该盘数据将被永久删除!"
            else:
                note = "将物理盘标记为 Unconfigured(Good)。\n适用于未配置(坏) UBad 状态的盘。"
            self.pd_action(addr, tail, "置为未配置(好)", confirm=True, danger=True, note=note)

    def pd_set_online(self):
        if not self.pd_check_state("online"):
            return
        addr = self.pd_address()
        if addr:
            self.pd_action(addr, ["set", "online"], "置为在线", confirm=True,
                           note="将物理盘置为在线 (Online)。\n仅适用于离线 Offln 状态的盘, 用于恢复被手动下线的磁盘。")

    def pd_set_offline(self):
        if not self.pd_check_state("offline"):
            return
        addr = self.pd_address()
        if addr:
            self.pd_action(addr, ["set", "offline"], "置为离线", confirm=True, danger=True,
                           note="将物理盘置为离线 (Offline)。\n仅适用于在线 Onln 状态的盘; 若该盘是 RAID 成员, 对应虚拟盘将降级甚至失败!")

    def pd_set_missing(self):
        if not self.pd_check_state("missing"):
            return
        addr = self.pd_address()
        if addr:
            self.pd_action(addr, ["set", "missing"], "置为 Missing", confirm=True, danger=True,
                           note="将物理盘标记为 Missing (视为已拔出)。\n关联的 RAID 可能因此降级!")

    def pd_set_jbod(self):
        if not self.pd_check_state("jbod"):
            return
        addr = self.pd_address()
        if addr:
            self.pd_action(addr, ["set", "jbod"], "转为 JBOD", confirm=True, danger=True,
                           note="将物理盘转为 JBOD 直通模式。\n仅适用于未配置(好) UGood 状态的盘, 转换后由系统直接访问。")

    def pd_smart(self):
        addr = self.pd_address()
        if not addr:
            return
        ctrl, eid, slt = addr
        args = [f"/c{ctrl}/e{eid}/s{slt}", "show", "smart"]
        self.run_cmd(args, lambda res: show_result_window(self, f"物理盘 {eid}:{slt} SMART", res, " ".join(args)),
                     ctrl=ctrl)

    def pd_errcnt(self):
        addr = self.pd_address()
        if not addr:
            return
        ctrl, eid, slt = addr
        args = [f"/c{ctrl}/e{eid}/s{slt}", "show", "errorcounters"]
        self.run_cmd(args, lambda res: show_result_window(self, f"物理盘 {eid}:{slt} 错误计数", res, " ".join(args)),
                     ctrl=ctrl)

    def pd_add_hs(self):
        addr = self.pd_address()
        if not addr:
            return
        choice = messagebox.askyesnocancel(
            "添加热备盘",
            "是否将该盘添加为全局热备？\n\n"
            "「是」= 全局热备\n"
            "「否」= 指定磁盘组热备\n"
            "「取消」= 放弃操作",
            parent=self.root)
        if choice is None:
            return
        tail = ["add", "hotsparedrive"]
        note = "添加为全局热备，可供所有磁盘组使用。"
        if not choice:
            row = self.tab_pd.selected_dict()
            current_dg = str(row.get("DG", "")).strip() if row else ""
            if current_dg in ("-", "255"):
                current_dg = ""
            dgs = simpledialog.askstring(
                "指定磁盘组热备", "请输入目标磁盘组编号，多个编号用逗号分隔:",
                initialvalue=current_dg, parent=self.root)
            if dgs is None:
                return
            dgs = re.sub(r"\s+", "", dgs)
            if not dgs or not re.fullmatch(r"\d+(,\d+)*", dgs):
                messagebox.showerror(
                    APP_TITLE, "磁盘组编号格式无效，应类似 0 或 0,1。", parent=self.root)
                return
            tail.append(f"dgs={dgs}")
            note = f"添加为磁盘组 {dgs} 的专用热备。"
        self.pd_action(addr, tail, "添加热备盘", confirm=True, note=note)

    def pd_del_hs(self):
        addr = self.pd_address()
        if addr:
            self.pd_action(addr, ["delete", "hotsparedrive"], "删除热备盘", confirm=True)

    def pd_action(self, addr, tail, title, confirm=False, danger=False, note=""):
        ctrl, eid, slt = addr
        args = [f"/c{ctrl}/e{eid}/s{slt}"] + tail
        if confirm:
            prompt = f"将执行:\n\nstorcli64 {' '.join(args)}\n\n"
            if danger:
                head = f"警告 - 危险操作: {title}\n"
                head += (note if note else "可能影响现有配置或数据。") + "\n\n"
                prompt = head + prompt + "确认继续?"
            else:
                if note:
                    prompt = note + "\n\n" + prompt
                prompt += "确认继续?"
            if not messagebox.askyesno(APP_TITLE, prompt,
                                       icon="warning" if danger else "question",
                                       parent=self.root):
                return
        self.run_exclusive_cmd(args, lambda res: self.after_pd_action(res, title), title,
                               ctrl=ctrl)

    def after_pd_action(self, res, title):
        self.report_action(title, res)
        self.refresh_after_mutation(res.get("ctrl"))

    # -- 虚拟盘操作

    def vd_index(self):
        ctrl = self.tab_vd.loaded_ctrl
        if ctrl is None or ctrl != self.current_ctrl:
            messagebox.showerror(APP_TITLE, "当前虚拟盘表格不属于已选择的控制器，请刷新后重试。",
                                 parent=self.root)
            return None
        row = self.tab_vd.selected_dict()
        if row is None:
            return None
        for key, value in row.items():
            k = str(key).strip().upper()
            if k in ("VC", "VD"):
                m = re.search(r"\d+", str(value))
                if m:
                    return ctrl, int(m.group(0))
            if k in ("DG/VD", "DG/VDID"):
                m = re.search(r"\d+\s*/\s*(\d+)", str(value))
                if m:
                    return ctrl, int(m.group(1))
        messagebox.showerror(APP_TITLE, "无法从所选行解析出 VD 索引。", parent=self.root)
        return None

    def vd_details(self):
        target = self.vd_index()
        if target is None:
            return
        ctrl, idx = target
        args = [f"/c{ctrl}/v{idx}", "show", "all", "J"]
        self.run_cmd(args, lambda res: show_structured(self, f"虚拟盘 {idx} 详情", res, " ".join(args)),
                     ctrl=ctrl)

    def vd_expand(self):
        target = self.vd_index()
        if target is None:
            return
        ctrl, idx = target
        row = self.tab_vd.selected_dict()
        if row is None:
            return
        if not messagebox.askyesno(
                "修改磁盘组 - 风险警告",
                "“修改磁盘组”可能执行 RAID 级别迁移、添加成员盘或扩容容量。\n\n"
                "这些操作会触发长时间后台重建，期间不应断电、重启或拔盘。"
                "操作前必须确认已有可用备份，并核对目标控制器、磁盘组和 VD。\n\n"
                "是否继续进入修改向导?",
                icon="warning", parent=self.root):
            return
        dg_text = str(row.get("DG/VD", row.get("DG", ""))).strip()
        match = re.match(r"\s*(\d+)\s*/", dg_text)
        current_dg = match.group(1) if match else dg_text.split("/", 1)[0].strip()
        self.status_var.set(f"查询磁盘组 {current_dg or '-'} 的成员盘...")
        args = [f"/c{ctrl}/eall/sall", "show", "J"]
        self.run_cmd(
            args,
            lambda res: self.on_vd_modify_drives(
                res, ctrl, idx, dict(row), current_dg),
            timeout=DEFAULT_TIMEOUT, ctrl=ctrl)

    def on_vd_modify_drives(self, res, ctrl, idx, row, current_dg):
        if ctrl != self.current_ctrl:
            return
        drives = []
        if res.get("ok"):
            try:
                drives = parse_pd_records(parse_json_output(res.get("stdout", "")))
            except Exception:
                drives = []
        self.status_var.set(f"查询 VD {idx} 可扩容范围...")
        args = [f"/c{ctrl}/v{idx}", "show", "expansion", "J"]
        self.run_cmd(
            args,
            lambda expansion_res: self.on_vd_modify_expansion(
                expansion_res, ctrl, idx, row, current_dg, drives),
            timeout=DEFAULT_TIMEOUT, ctrl=ctrl)

    def on_vd_modify_expansion(self, res, ctrl, idx, row, current_dg, drives):
        if ctrl != self.current_ctrl:
            return
        expansion = parse_vd_expansion_result(res, idx)
        ModifyDriveGroupDialog(
            self, ctrl, idx, row, drives, current_dg, expansion)

    def run_vd_long_operation(self, title, args, ctrl):
        if not self.begin_operation(title):
            return False
        task = TaskProgressDialog(self, title, 1)
        task.update_step(1, f"控制器 {ctrl}，{title}")

        def done(res):
            try:
                ok, desc = self.summarize(res)
                task.add_result(
                    f"控制器 {ctrl}", ok, desc,
                    res.get("elapsed", 0.0), res)
                task.finish(ok)
                if ok:
                    task.step_var.set(
                        f"{title}命令已提交，请继续观察 VD / 物理盘状态")
                    self.status_var.set(
                        f"{title}命令已完成 · {time.strftime('%H:%M:%S')}")
                    self.refresh_after_mutation(ctrl)
            finally:
                self.end_operation()

        self.run_cmd(args, done, timeout=7200, ctrl=ctrl)
        return True

    def run_vd_expand(self, args, ctrl):
        return self.run_vd_long_operation("虚拟盘扩容", args, ctrl)

    def run_vd_migration(self, args, ctrl):
        return self.run_vd_long_operation("修改磁盘组", args, ctrl)

    def vd_init(self, mode):
        target = self.vd_index()
        if target is None:
            return
        ctrl, idx = target
        args = [f"/c{ctrl}/v{idx}", "start", "init"]
        if mode == "full":
            args.append("full")
        label = "快速初始化" if mode == "fast" else "完全初始化"
        danger = True
        prompt = f"将执行:\n\nstorcli64 {' '.join(args)}\n\n"
        if mode == "full":
            prompt = f"警告: 完全初始化会擦除该虚拟盘上的所有数据!\n\n{prompt}确认继续?"
        else:
            prompt = (f"警告: 快速初始化同样会破坏该虚拟盘上的现有数据!\n\n"
                      f"{prompt}确认继续?")
        if not messagebox.askyesno(APP_TITLE, prompt,
                                   icon="warning" if danger else "question", parent=self.root):
            return
        self.run_exclusive_cmd(args, lambda res: self.after_vd_action(res, label), label,
                               ctrl=ctrl)

    def vd_delete(self):
        target = self.vd_index()
        if target is None:
            return
        ctrl, idx = target
        choice = messagebox.askyesnocancel(
            APP_TITLE,
            f"警告: 删除虚拟盘 {idx} 将导致其上数据不可访问!\n\n"
            "是否在遇到主机 IO 挂起等情况时使用 force 强制删除?\n\n"
            "「是」= 带 force 删除   「否」= 普通删除   「取消」= 放弃操作",
            icon="warning", parent=self.root)
        if choice is None:
            return
        args = [f"/c{ctrl}/v{idx}", "del"]
        if choice:
            args.append("force")
        if not messagebox.askyesno(APP_TITLE,
                                   f"最后确认, 将执行:\n\nstorcli64 {' '.join(args)}\n\n确定删除虚拟盘 {idx}?",
                                   icon="warning", parent=self.root):
            return
        self.run_exclusive_cmd(args, lambda res: self.after_vd_action(res, f"删除虚拟盘 {idx}"),
                               f"删除虚拟盘 {idx}", ctrl=ctrl)

    def after_vd_action(self, res, title):
        self.report_action(title, res)
        self.refresh_after_mutation(res.get("ctrl"))

    def create_vd(self):
        if self.current_ctrl is None:
            messagebox.showinfo(APP_TITLE, "未选择控制器。", parent=self.root)
            return
        if not self.require_operation_idle():
            return
        ctrl = self.current_ctrl
        self.status_var.set("查询可用物理盘...")
        self.run_cmd(
            [f"/c{ctrl}/eall/sall", "show", "J"],
            lambda res: self.on_pd_list_for_vd(res, ctrl), ctrl=ctrl)

    def on_pd_list_for_vd(self, res, ctrl):
        if ctrl != self.current_ctrl:
            return
        drives = []
        if res.get("ok"):
            try:
                payload = parse_json_output(res["stdout"])
                drives = [d for d in parse_pd_rows(payload) if is_ugood(d[4])]
            except Exception:
                pass
        CreateVdDialog(self, drives, ctrl)

    # -- 固件更新

    def ctrl_fw(self):
        if self.current_ctrl is None:
            messagebox.showinfo(APP_TITLE, "未选择控制器。", parent=self.root)
            return
        if not self.require_operation_idle():
            return
        CtrlFwDialog(self)

    def pd_fw(self):
        if self.current_ctrl is None:
            messagebox.showinfo(APP_TITLE, "未选择控制器。", parent=self.root)
            return
        if not self.require_operation_idle():
            return
        ctrl = self.current_ctrl
        self.status_var.set("查询物理盘列表...")
        self.run_cmd(
            [f"/c{ctrl}/eall/sall", "show", "J"],
            lambda res: self.on_pd_list_for_fw(res, ctrl), ctrl=ctrl)

    def on_pd_list_for_fw(self, res, ctrl):
        if ctrl != self.current_ctrl:
            return
        drives = []
        if res.get("ok"):
            try:
                drives = parse_pd_rows(parse_json_output(res["stdout"]))
            except Exception:
                pass
        PdFwDialog(self, drives, ctrl)

    def run_pd_fw(self, drives, filepath, mode, ctrl):
        if not self.begin_operation("物理盘固件更新"):
            return False
        self._fw_queue = []
        self._fw_ctrl = ctrl
        for eid, slt, _size, _model, _state in drives:
            args = [f"/c{ctrl}/e{eid}/s{slt}", "download", f"src={filepath}"]
            if mode:
                args.append(f"mode={mode}")
            self._fw_queue.append((args, f"{eid}:{slt}"))
        self._fw_results = []
        self.task_dialog = TaskProgressDialog(self, "物理盘固件更新", len(drives))
        self._fw_next()
        return True

    def _fw_next(self):
        if not self._fw_queue:
            self._fw_done()
            return
        args, label = self._fw_queue.pop(0)
        if getattr(self, "task_dialog", None) and self.task_dialog.winfo_exists():
            self.task_dialog.update_step(
                len(self._fw_results) + 1,
                f"物理盘 {label}，共 {len(self._fw_results) + len(self._fw_queue) + 1} 块")
        self.run_cmd(
            args, lambda res, lbl=label: self._fw_step(res, lbl),
            timeout=900, ctrl=getattr(self, "_fw_ctrl", None))

    def _fw_step(self, res, label):
        ok, desc = self.summarize(res)
        self._fw_results.append((label, ok, desc, res))
        if getattr(self, "task_dialog", None) and self.task_dialog.winfo_exists():
            self.task_dialog.add_result(
                label, ok, desc, res.get("elapsed", 0.0), res)
        self._fw_next()

    def _fw_done(self):
        try:
            all_ok = bool(self._fw_results) and all(ok for _l, ok, _d, _r in self._fw_results)
            if getattr(self, "task_dialog", None) and self.task_dialog.winfo_exists():
                self.task_dialog.finish(all_ok)
        finally:
            self.end_operation()
        if self.current_ctrl == getattr(self, "_fw_ctrl", None):
            self.refresh_after_mutation(self.current_ctrl)

    def pd_fw_status(self):
        addr = self.pd_address()
        if not addr:
            return
        ctrl, eid, slt = addr
        args = [f"/c{ctrl}/e{eid}/s{slt}", "download", "status"]
        self.run_cmd(args, lambda res: show_result_window(self, f"物理盘 {eid}:{slt} 固件更新进度", res, " ".join(args)),
                     ctrl=ctrl)

    # -- 背板操作

    def encl_details(self):
        ctrl = self.tab_encl.loaded_ctrl
        if ctrl is None or ctrl != self.current_ctrl:
            messagebox.showerror(APP_TITLE, "当前背板表格不属于已选择的控制器，请刷新后重试。",
                                 parent=self.root)
            return
        row = self.tab_encl.selected_dict()
        if row is None:
            return
        eid = None
        for key, value in row.items():
            if str(key).strip().upper() == "EID":
                m = re.search(r"\d+", str(value))
                if m:
                    eid = int(m.group(0))
        if eid is None:
            messagebox.showerror(APP_TITLE, "无法从所选行解析出 EID。", parent=self.root)
            return
        args = [f"/c{ctrl}/e{eid}", "show", "all", "J"]
        self.run_cmd(args, lambda res: show_structured(self, f"Enclosure {eid} 详情", res, " ".join(args)),
                     ctrl=ctrl)

    # -- 控制器操作(菜单栏与右键菜单共用)

    def op_rescan(self):
        if self.require_operation_idle():
            self.status_var.set("正在重新检测控制器列表...")
            self.refresh_controllers()

    def query_controller(self, title, build):
        if self.current_ctrl is None:
            messagebox.showinfo(APP_TITLE, "未选择控制器。", parent=self.root)
            return
        ctrl = self.current_ctrl
        args = build(ctrl)
        self.status_var.set(f"查询中: storcli64 {' '.join(args)}")

        def done(res):
            if ctrl != self.current_ctrl:
                return
            self.show_query_result(title, res, args)

        self.run_cmd(args, done, ctrl=ctrl)

    def show_query_result(self, title, res, args):
        if not res.get("ok") and not (res.get("stdout") or "").strip():
            failure = dict(res)
            failure["stdout"] = res.get("error", "StorCLI 未返回任何结果。")
            show_result_window(self, title, failure, " ".join(args))
            return
        show_structured(self, title, res, " ".join(args))

    @staticmethod
    def query_has_result(res):
        if not res.get("ok") or not (res.get("stdout") or "").strip():
            return False
        try:
            payload = parse_json_output(res.get("stdout", ""))
            status, _desc = command_status(payload)
            data = payload["Controllers"][0].get("Response Data", {}) or {}
            return str(status).casefold() == "success" and bool(data)
        except Exception:
            return res.get("code") == 0

    def op_patrol_start(self):
        self.op("开始巡检", lambda n: [f"/c{n}", "start", "patrolread"], confirm=True, refresh=True)

    def op_patrol_stop(self):
        self.op("停止巡检", lambda n: [f"/c{n}", "stop", "patrolread"], confirm=True, refresh=True)

    def op_patrol_show(self):
        self.query_controller(
            "巡检状态", lambda n: [f"/c{n}", "show", "patrolread", "J"])

    def op_foreign_show(self):
        self.query_controller(
            "外来配置", lambda n: [f"/c{n}/fall", "show", "J"])

    def op_foreign_import(self):
        self.op("导入外来配置", lambda n: [f"/c{n}/fall", "import"], confirm=True, danger=True, refresh=True)

    def op_foreign_del(self):
        self.op("删除外来配置", lambda n: [f"/c{n}/fall", "del"], confirm=True, danger=True, refresh=True)

    def op_bbu(self):
        if self.current_ctrl is None:
            messagebox.showinfo(APP_TITLE, "未选择控制器。", parent=self.root)
            return
        self.close_battery_summary()
        ctrl = self.current_ctrl
        bbu_args = [f"/c{ctrl}/bbu", "show", "all", "J"]
        cv_args = [f"/c{ctrl}/cv", "show", "all", "J"]
        self.status_var.set(f"查询中: storcli64 {' '.join(bbu_args)}")
        self.run_cmd(
            bbu_args,
            lambda res: self.on_bbu_query(res, ctrl, bbu_args, cv_args),
            ctrl=ctrl)

    def close_battery_summary(self):
        window = self.bbu_summary_window
        try:
            if window is not None and window.winfo_exists():
                window.close()
        except tk.TclError:
            self.bbu_summary_window = None

    def on_bbu_query(self, res, ctrl, bbu_args, cv_args):
        if ctrl != self.current_ctrl:
            return
        if self.query_has_result(res):
            if self.open_battery_summary(res, ctrl):
                return
            show_structured(self, "BBU 信息", res, " ".join(bbu_args))
            return
        self.status_var.set(f"BBU 不可用，尝试查询 CacheVault: {' '.join(cv_args)}")
        self.run_cmd(
            cv_args,
            lambda cv_res: self.on_cachevault_query(
                cv_res, ctrl, res, bbu_args, cv_args),
            ctrl=ctrl)

    def on_cachevault_query(self, res, ctrl, bbu_res, bbu_args, cv_args):
        if ctrl != self.current_ctrl:
            return
        if self.query_has_result(res):
            if self.open_battery_summary(res, ctrl):
                return
            show_structured(self, "CacheVault 信息", res, " ".join(cv_args))
            return
        combined = []
        for label, args, result in (
                ("BBU", bbu_args, bbu_res),
                ("CacheVault", cv_args, res)):
            combined.append(f"===== {label}: storcli64 {' '.join(args)} =====")
            if result.get("error"):
                combined.append(f"错误: {result.get('error')}")
            if result.get("stdout"):
                combined.append(result["stdout"].rstrip())
            if result.get("stderr"):
                combined.append("--- stderr ---\n" + result["stderr"].rstrip())
            combined.append("")
        show_result_window(
            self, "BBU / CacheVault 查询结果",
            {"ok": False, "stdout": "\n".join(combined), "stderr": "",
             "error": "未检测到可用的 BBU 或 CacheVault；请查看下方两次命令的原始返回。",
             "code": 1, "elapsed": (
                 float(bbu_res.get("elapsed", 0.0))
                 + float(res.get("elapsed", 0.0)))},
            "BBU show all J / CacheVault show all J")

    def open_battery_summary(self, res, ctrl):
        try:
            payload = parse_json_output(res.get("stdout", ""))
            data = parse_battery_payload(payload)
        except Exception:
            data = None
        if not data:
            return False
        command = " ".join(res.get("args", []))
        window = BatterySummaryWindow(self, ctrl, data, res, command)
        self.bbu_summary_window = window
        window.lift()
        return True

    def op_alarm_show(self):
        self.query_controller(
            "报警状态", lambda n: [f"/c{n}", "show", "alarm", "J"])

    def op_alarm_on(self):
        self.op("开启报警", lambda n: [f"/c{n}", "set", "alarm=on"], refresh=True)

    def op_alarm_off(self):
        self.op("关闭报警", lambda n: [f"/c{n}", "set", "alarm=off"], refresh=True)

    def op_clear_config(self):
        self.op("清除控制器配置", lambda n: [f"/c{n}", "delete", "config"],
                confirm=True, danger=True, double_confirm=True, refresh=True)

    # -- 操作结果弹窗

    def summarize(self, res):
        if not res.get("ok"):
            return False, tr_desc(res.get("error", ""))
        status, desc = "", ""
        try:
            status, desc = command_status(parse_json_output(res["stdout"]))
        except Exception:
            status = extract_text_status(res.get("stdout", ""))
            m = re.search(r"^\s*Description\s*=\s*(.+)$", res.get("stdout", "") or "", re.M)
            desc = m.group(1).strip() if m else ""
        if not status:
            status = "Success" if res.get("code") == 0 else "Failure"
        return status == "Success", tr_desc(desc or "")

    def report_action(self, title, res):
        ok, desc = self.summarize(res)
        msg = f"{title}\n\n结果: {'成功' if ok else '失败'}"
        if desc and desc != "None":
            msg += f"\n说明: {desc}"
        if ok:
            messagebox.showinfo(APP_TITLE, msg, parent=self.root)
        else:
            messagebox.showerror(APP_TITLE, msg, parent=self.root)
        if messagebox.askyesno(APP_TITLE, "是否查看 storcli 完整输出?", parent=self.root):
            show_result_window(self, title, res, " ".join(res.get("args", [])))
        return ok

    # -- 菜单操作

    def op(self, title, build, confirm=False, danger=False, double_confirm=False, need_ctrl=True,
             refresh=False):
        if need_ctrl and self.current_ctrl is None:
            messagebox.showinfo(APP_TITLE, "未选择控制器。", parent=self.root)
            return
        args = build(self.current_ctrl if need_ctrl else 0)
        if confirm:
            prompt = f"将执行:\n\nstorcli64 {' '.join(args)}\n\n"
            if danger:
                prompt = f"警告 - 危险操作: {title}\n可能影响现有配置或数据。\n\n{prompt}确认继续?"
            else:
                prompt += "确认继续?"
            if not messagebox.askyesno(APP_TITLE, prompt,
                                       icon="warning" if danger else "question", parent=self.root):
                return
            if double_confirm and not messagebox.askyesno(
                    APP_TITLE, "再次确认: 此操作不可撤销。仍要继续?", icon="warning", parent=self.root):
                return
        def _done(res):
            self.report_action(title, res)
            if refresh:
                self.refresh_after_mutation(self.controller_from_args(args))

        if confirm or refresh:
            self.run_exclusive_cmd(args, _done, title,
                                   ctrl=self.controller_from_args(args))
        else:
            self.run_cmd(args, _done)

    # -- 杂项

    def banner(self, text, detail=""):
        self.banner_raw = detail or ""
        if text:
            self.banner_lbl.config(text=text)
            self.banner_lbl.pack(side="left", fill="x", expand=True)
            if self.banner_raw:
                self.banner_detail_btn.pack(side="right", padx=(4, 8), pady=4)
            else:
                self.banner_detail_btn.pack_forget()
            self.banner_frame.pack(side="top", fill="x", padx=8, pady=(2, 0),
                                   before=self.body)
        else:
            self.banner_frame.pack_forget()

    def show_banner_detail(self):
        if not self.banner_raw:
            return
        show_result_window(
            self, "控制器检测详情",
            {"ok": True, "stdout": self.banner_raw, "stderr": "",
             "code": 0, "elapsed": 0.0},
            "show ctrlcount J")

    def open_settings(self):
        win = tk.Toplevel(self.root)
        win.title("StorCLI GUI 配置")
        win.geometry("760x470")
        win.minsize(680, 430)
        win.transient(self.root)
        win.resizable(True, True)
        path_var = tk.StringVar(value=self.path_var.get())
        refresh_var = tk.BooleanVar(value=self.auto_refresh_var.get())
        seconds_var = tk.StringVar(value=self.auto_refresh_seconds.get())
        menubar_var = tk.BooleanVar(value=self.show_menubar)
        body = ttk.Frame(win)
        body.pack(fill="both", expand=True, padx=12, pady=12)

        storcli_frame = ttk.LabelFrame(body, text="StorCLI", padding=(8, 6))
        storcli_frame.pack(fill="x")
        ttk.Label(storcli_frame, text="可执行文件:").pack(anchor="w")
        row = ttk.Frame(storcli_frame)
        row.pack(fill="x", pady=(4, 8))
        entry = ttk.Entry(row, textvariable=path_var, font=MONO_FONT)
        entry.pack(side="left", fill="x", expand=True)

        interface_frame = ttk.LabelFrame(body, text="界面", padding=(8, 6))
        interface_frame.pack(fill="x", pady=(8, 0))
        ttk.Checkbutton(
            interface_frame, text="显示顶部菜单栏",
            variable=menubar_var).pack(anchor="w")
        ttk.Label(
            interface_frame,
            text=("关闭后仍可通过右键菜单、页面按钮和 F1 使用主要功能。"),
            foreground="#666").pack(anchor="w", pady=(2, 0))

        refresh_frame = ttk.LabelFrame(body, text="自动刷新", padding=(8, 6))
        refresh_frame.pack(fill="x", pady=(8, 0))
        refresh_row = ttk.Frame(refresh_frame)
        refresh_row.pack(fill="x")
        ttk.Checkbutton(
            refresh_row, text="启用自动刷新",
            variable=refresh_var).pack(side="left")
        ttk.Label(refresh_row, text="间隔:").pack(side="left", padx=(18, 4))
        ttk.Spinbox(
            refresh_row, from_=10, to=3600, width=8,
            textvariable=seconds_var).pack(side="left")
        ttk.Label(refresh_row, text="秒").pack(side="left", padx=(4, 0))

        config_frame = ttk.LabelFrame(body, text="配置文件", padding=(8, 6))
        config_frame.pack(fill="x", pady=(8, 0))
        ttk.Label(
            config_frame, text=self.config_path,
            font=MONO_FONT, wraplength=700,
            justify="left").pack(anchor="w")
        ttk.Label(
            config_frame,
            text="配置默认保存于程序同一目录。",
            foreground="#666").pack(anchor="w", pady=(2, 0))

        def choose():
            selected = filedialog.askopenfilename(
                parent=win, title="选择 StorCLI 可执行文件",
                initialdir=(os.path.dirname(path_var.get())
                            if path_var.get() else base_dir()),
                filetypes=[("可执行文件", "*.exe"), ("所有文件", "*.*")])
            if selected:
                path_var.set(selected)

        def apply():
            path = path_var.get().strip()
            if not path or not os.path.isfile(path):
                messagebox.showerror(APP_TITLE, "请选择有效的 StorCLI 可执行文件。", parent=win)
                return
            try:
                seconds = int(seconds_var.get())
            except ValueError:
                messagebox.showerror(APP_TITLE, "刷新间隔必须是数字。", parent=win)
                return
            if not 10 <= seconds <= 3600:
                messagebox.showerror(
                    APP_TITLE, "刷新间隔必须在 10 到 3600 秒之间。", parent=win)
                return
            self.path_var.set(path)
            self.last_path = path
            self.path_short_var.set(os.path.basename(path))
            self.auto_refresh_var.set(refresh_var.get())
            self.auto_refresh_seconds.set(str(seconds))
            self.show_menubar = bool(menubar_var.get())
            self.apply_menubar_visibility()
            self.schedule_auto_refresh()
            if not self.save_config(notify=True):
                return
            win.destroy()
            self.refresh_controllers()

        ttk.Button(row, text="浏览...", command=choose).pack(
            side="left", padx=(6, 0))
        buttons = ttk.Frame(body)
        buttons.pack(fill="x", pady=(10, 0))
        ttk.Button(
            buttons, text="打开配置目录",
            command=self.open_config_folder).pack(side="left")
        ttk.Button(
            buttons, text="关于", command=self.about).pack(
                side="left", padx=(6, 0))
        ttk.Button(
            buttons, text="保存并应用", command=apply).pack(side="right")
        ttk.Button(
            buttons, text="取消", command=win.destroy).pack(
                side="right", padx=8)
        win.bind("<Return>", lambda _e: apply())
        win.bind("<Escape>", lambda _e: win.destroy())

    def restart_elevated(self):
        if not self.require_operation_idle():
            return
        try:
            if getattr(sys, "frozen", False):
                ret = ctypes.windll.shell32.ShellExecuteW(
                    None, "runas", sys.executable, None, os.path.dirname(sys.executable), 1)
            else:
                script = os.path.join(base_dir(), "storcli_gui.py")
                ret = ctypes.windll.shell32.ShellExecuteW(
                    None, "runas", sys.executable, f'"{script}"', None, 1)
            if int(ret) > 32:
                self.root.destroy()
        except Exception as exc:
            messagebox.showerror(APP_TITLE, f"提权重启失败: {exc}", parent=self.root)

    def open_folder(self):
        path = self.path_var.get().strip() or find_storcli()
        folder = os.path.dirname(path) if path else base_dir()
        if folder and os.path.isdir(folder):
            os.startfile(folder)

    def open_program_folder(self):
        folder = base_dir()
        if folder and os.path.isdir(folder):
            os.startfile(folder)

    def show_help(self, _event=None):
        top = tk.Toplevel(self.root)
        top.title("使用帮助")
        top.geometry("800x640")
        top.transient(self.root)
        bar = ttk.Frame(top)
        bar.pack(fill=tk.X, padx=10, pady=(10, 0))
        ttk.Label(bar, text=f"{APP_TITLE} v{APP_VERSION} 使用帮助",
                  font=(UI_FONT[0], UI_FONT[1] + 2, "bold"),
                  foreground="#1565c0").pack(side="left")
        body = ttk.Frame(top)
        body.pack(fill=tk.BOTH, expand=True, padx=10, pady=8)
        scroll = ttk.Scrollbar(body)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        txt = tk.Text(
            body, wrap="word", font=(UI_FONT[0], UI_FONT[1] + 1),
            yscrollcommand=scroll.set, borderwidth=1, relief="solid",
            highlightthickness=0, padx=12, pady=10,
            background=CONTENT_BG, foreground=TEXT_FG,
            selectbackground=SELECT_BG, selectforeground=SELECT_FG)
        txt.pack(fill=tk.BOTH, expand=True)
        scroll.config(command=txt.yview)
        txt.tag_configure("h2", font=(UI_FONT[0], UI_FONT[1] + 1, "bold"),
                          foreground="#1565c0", spacing1=10, spacing3=3)
        txt.tag_configure("li", lmargin1=18, lmargin2=18, spacing1=1)
        txt.tag_configure("note", lmargin1=18, lmargin2=18, foreground="#c62828")
        content = [
            ("h2", "一、概述"),
            ("li", "· 本工具是 Broadcom MegaRAID StorCLI (storcli64.exe) 的图形化前端, 所有操作最终转换为 storcli 命令执行。"),
            ("li", "· 需以管理员权限运行 (exe 已内置 UAC 提权清单)。"),
            ("li", "· 顶部「配置...」可指定 storcli64.exe、自动刷新和顶部菜单栏；配置保存在程序同目录的 storcli_gui_config.json。"),
            ("li", "· F1 打开本帮助, F5 刷新当前页面; 表格支持搜索、状态筛选、排序、导出和右键菜单。"),
            ("h2", "二、页面说明"),
            ("li", "· 概览: 仪表盘式展示控制器属性、容量使用、后台操作、高级软件选项、固件版本与构建时间、物理盘列表。后台操作每 10 秒刷新，可通过「更多详情」查看逐项进度和预计剩余时间。"),
            ("li", "· 控制器: 包含「概览 / 详细属性 / 原始 JSON」子页；概览显示健康、固件、硬件和资源摘要，详细属性支持筛选。"),
            ("li", "· 虚拟盘: VD 列表; 支持搜索、状态筛选和 CSV 导出; 选中后可编辑/删除/查看详情。"),
            ("li", "· 物理盘: PD 列表; 右键可详情、定位灯、重建、状态设置、热备、SMART、错误计数、固件更新等。"),
            ("li", "· 背板: 背板 (Enclosure) 与槽位信息。"),
            ("li", "· 事件日志: 自动解析为时间、级别、对象和描述表格，支持严重/警告筛选、搜索、导出及原始日志切换。"),
            ("li", "· 命令控制台: 手动输入并执行任意 storcli 参数, 适合高级用户。"),
            ("h2", "三、常用操作"),
            ("li", "· 创建虚拟驱动器: 选择磁盘和 RAID 后会实时检查最低磁盘数、容量和请求大小，并显示预计可用容量。"),
            ("li", "· 修改磁盘组: 在虚拟盘页选择 VD 后点击「修改磁盘组...」；可根据当前和新增磁盘数量选择可用 RAID 级别、添加成员盘，或在第二个子页中仅扩容容量。"),
            ("li", "· 删除虚拟驱动器: 选中 VD 后操作, 需二次确认, 数据不可恢复!"),
            ("li", "· PD 状态设置: 右键物理盘 → 状态设置, 支持 Online / Offline / Missing / JBOD / Good; 涉及数据丢失的操作会给出红色警告。"),
            ("li", "· 热备盘: 右键物理盘 → 添加热备盘 / 删除热备盘；支持全局热备和指定磁盘组热备。"),
            ("li", "· 定位灯: 右键物理盘 → 定位灯 开 / 关, 用于在机箱中识别硬盘位置。"),
            ("li", "· 固件更新: 物理盘批量固件更新会显示逐盘进度、当前目标、耗时和成功/失败结果。"),
            ("li", "· 外来配置: 控制器操作 → 查看 / 导入 / 删除外来配置, 用于迁移带旧 RAID 配置的磁盘。"),
            ("li", "· 重新检测控制器: 重新运行控制器发现并刷新左侧控制器列表；StorCLI 本身没有独立的硬件总线 rescan 命令。"),
            ("li", "· 巡检 (Patrol Read): 控制器操作 → 开始 / 停止巡检、巡检状态。"),
            ("li", "· BBU / CacheVault: 控制器操作 → BBU / CacheVault 信息；先显示状态、温度、电容/电量和充电状态，点击「高级属性」查看制造信息、容量、学习设置及固件健康详情。"),
            ("li", "· 报警: 控制器操作 → 报警状态 / 开启报警 / 关闭报警。"),
            ("h2", "四、状态颜色"),
            ("li", "· 在线 (Onln) 显示为绿色; 故障 (Fault / Failed) 为红色; 重建 (Rebuild) 为橙色; 其余状态各有标识色。"),
            ("h2", "五、注意事项"),
            ("note", "· 标注 (危险!) 的操作会清除配置或销毁数据, 执行前请务必核对目标对象!"),
            ("li", "· 每个操作的完整 storcli 命令与原始输出都会显示在结果窗口, 便于排错。"),
            ("li", "· 若识别不到控制器: 确认以管理员运行、驱动已安装; 可经 杂项 → 打开 StorCLI 目录 检查程序是否存在。"),
            ("h2", "六、关于"),
            ("li", f"· {APP_TITLE} v{APP_VERSION}, Made By Windy He。"),
        ]
        for tag, line in content:
            txt.insert(tk.END, line + "\n", tag)
        txt.config(state="disabled")
        ttk.Button(top, text="关闭", command=top.destroy).pack(pady=(0, 10))
        top.bind("<Escape>", lambda _e: top.destroy())

    def about(self):
        exe = self.path_var.get().strip() or "(未找到)"
        license_text = read_bundled_text("LICENSE") or (
            "Apache License\nVersion 2.0, January 2004\n"
            "http://www.apache.org/licenses/\n\n"
            "The full license text is distributed in the LICENSE file.")
        win = tk.Toplevel(self.root)
        win.title(f"关于 {APP_TITLE} v{APP_VERSION}")
        win.geometry("860x680")
        win.minsize(680, 520)
        win.transient(self.root)

        body = ttk.Frame(win)
        body.pack(fill="both", expand=True, padx=12, pady=12)
        ttk.Label(
            body, text=f"{APP_TITLE} v{APP_VERSION}",
            font=(UI_FONT[0], UI_FONT[1] + 5, "bold")).pack(anchor="w")
        ttk.Label(
            body, text="Broadcom MegaRAID StorCLI 的图形化前端",
            foreground="#555").pack(anchor="w", pady=(2, 8))
        info = ttk.LabelFrame(body, text="程序信息", padding=(8, 6))
        info.pack(fill="x")
        ttk.Label(info, text=f"StorCLI: {exe}", wraplength=790).pack(anchor="w")
        ttk.Label(
            info, text=f"Python: {sys.version.split()[0]}").pack(
                anchor="w", pady=(2, 0))
        ttk.Label(
            info,
            text=("所有操作最终转换为 storcli 命令执行，"
                  "可在结果窗口中查看完整命令。"),
            wraplength=790).pack(anchor="w", pady=(2, 0))
        ttk.Label(info, text="Made By Windy He").pack(
            anchor="w", pady=(2, 0))

        license_frame = ttk.LabelFrame(
            body, text="许可证 - Apache License 2.0", padding=6)
        license_frame.pack(fill="both", expand=True, pady=(8, 0))
        text_frame, text = build_text(license_frame)
        text_frame.pack(fill="both", expand=True)
        text.insert("1.0", license_text)
        text.config(state="disabled")

        actions = ttk.Frame(body)
        actions.pack(fill="x", pady=(8, 0))

        def copy_license():
            win.clipboard_clear()
            win.clipboard_append(license_text)

        ttk.Button(
            actions, text="复制许可证", command=copy_license).pack(side="left")
        ttk.Button(
            actions, text="关闭", command=win.destroy).pack(side="right")
        win.bind("<Escape>", lambda _e: win.destroy())

    def _copy_tree_row(self, tree):
        sel = tree.selection()
        if not sel:
            return
        vals = [str(v) for v in tree.item(sel[0], "values")]
        self.root.clipboard_clear()
        self.root.clipboard_append("\t".join(vals))

    def _copy_kv_value(self):
        sel = self.tab_overview.kv_tree.selection()
        if not sel:
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(str(self.tab_overview.kv_tree.item(sel[0], "values")[1]))

    def on_f5(self, _event=None):
        tab = self.active_tab()
        if tab in (self.tab_overview, self.tab_ctrl):
            tab.load(force=True)
        elif hasattr(tab, "load"):
            tab.load()

    def on_close(self):
        if self.operation_active:
            messagebox.showwarning(
                APP_TITLE,
                f"操作仍在进行: {self.operation_title}\n\n"
                "此时关闭界面不会安全地停止底层 storcli 子进程。\n"
                "请等待操作完成后再关闭。",
                parent=self.root)
            return
        for job_owner, attr in (
                (self, "_poll_job"),
                (self, "_auto_refresh_job"),
                (self, "_restore_redraw_job"),
                (self.tab_overview, "_bg_refresh_job")):
            job = getattr(job_owner, attr, None)
            if job is not None:
                try:
                    self.root.after_cancel(job)
                except Exception:
                    pass
                setattr(job_owner, attr, None)
        self.save_config()
        self.cmd_q.put(None)
        self.root.destroy()



def main():
    if sys.platform != "win32":
        print("本 GUI 针对 Windows 版 StorCLI。")
        return
    enable_dpi_awareness()
    root = tk.Tk()
    apply_app_icon(root)
    App(root)
    root.mainloop()
