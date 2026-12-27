# -*- coding: utf-8 -*-
"""Main notebook tabs: Overview, Controller, VD/PD/Enclosure tables, Events, Console."""

import csv
import os
import re
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .constants import (
    APP_TITLE, CONTENT_BG, DANGER_COLOR, DEFAULT_TIMEOUT, HOVER_BG,
    LINK_COLOR, MONO_FONT, MUTED_COLOR, SELECT_BG, SELECT_FG, TEXT_FG, UI_FONT,
    WARNING_COLOR, WINDOW_BG,
)
from .dialogs import BackgroundOperationsDialog
from .i18n import (
    CONTROLLER_SECTION_CN, SECTION_CN, TITLE_CN, clean_section_name,
    tr_controller_prop, tr_desc, tr_header, tr_prop, tr_state, tr_status,
    tr_title,
)
from .parsers import (
    background_operation_entry, build_background_operations, command_status,
    filter_termlog_for_controller, firmware_build_time_from_json,
    firmware_version_candidates_from_json, fmt_cell, fmt_size, iter_tables,
    natural_sort_key, normalize_fw_build_time, normalized_field,
    operation_rows_from_payload, parse_console_args, parse_fw_build_time,
    parse_fw_build_time_for_version, parse_json_output, parse_size_bytes,
    row_state_tag, tag_for_state,
)
from .ui_utils import (
    bind_context_menu, build_text, render_tables, set_widget_enabled,
)

class DataTab:
    """表格标签页: 以 JSON 模式执行命令并自动解析为表格, 失败则回退纯文本."""

    FILTERS = ("全部", "异常", "正常", "在线", "离线", "未配置", "热备", "重建/初始化")

    def __init__(self, parent, app, build_args, buttons=(),
                 hint="双击行查看详情", show_export=True,
                 show_raw_hint=True):
        self.app = app
        self.build_args = build_args
        self.tables = []
        self.headers = []
        self.row_data = {}
        self.sort_state = {}
        self.loaded_ctrl = None
        self._load_seq = 0
        self.tree_mode = True
        self.raw_text = ""
        self.friendly_text = ""
        self.last_status = ""
        self.last_refresh = ""
        self._count_summary = ""
        self._filter_job = None
        self.hint = hint
        self.show_raw_hint = show_raw_hint
        self.button_widgets = {}
        self.frame = ttk.Frame(parent)

        bar = ttk.Frame(self.frame)
        bar.pack(fill="x", padx=6, pady=(6, 3))
        self.refresh_btn = ttk.Button(
            bar, text="刷新", command=lambda: self.load(force=True))
        self.refresh_btn.pack(side="left")
        style = ttk.Style(self.frame)
        style.configure("Danger.TButton", foreground=DANGER_COLOR)
        for item in buttons:
            kw = {}
            if len(item) > 2 and item[2] == "danger":
                kw["style"] = "Danger.TButton"
            button = ttk.Button(
                bar, text=item[0], command=item[1], state="disabled", **kw)
            button.pack(side="left", padx=(6, 0))
            self.button_widgets[item[0]] = button
        self.info = ttk.Label(bar, text=hint, font=UI_FONT)
        self.info.pack(side="left", padx=10)
        self.mode_btn = ttk.Button(bar, text="原始输出", command=self.toggle_mode, width=10)
        self.mode_btn.pack(side="right")
        self.export_btn = None
        if show_export:
            self.export_btn = ttk.Button(
                bar, text="导出...", command=self.export_table, width=8)
            self.export_btn.pack(side="right", padx=(0, 4))

        filter_bar = ttk.Frame(self.frame)
        filter_bar.pack(fill="x", padx=6, pady=(0, 4))
        ttk.Label(filter_bar, text="搜索:").pack(side="left")
        self.filter_var = tk.StringVar()
        self.filter_entry = ttk.Entry(
            filter_bar, textvariable=self.filter_var, width=28)
        self.filter_entry.pack(side="left", padx=(4, 8))
        ttk.Label(filter_bar, text="状态:").pack(side="left")
        self.state_filter_var = tk.StringVar(value="全部")
        self.state_filter = ttk.Combobox(
            filter_bar, textvariable=self.state_filter_var, values=self.FILTERS,
            state="readonly", width=12)
        self.state_filter.pack(side="left", padx=4)
        self.clear_btn = ttk.Button(
            filter_bar, text="清空", command=self.clear_filters, width=6)
        self.clear_btn.pack(side="left", padx=(4, 8))
        self.selection_label = ttk.Label(filter_bar, text="", font=UI_FONT)
        self.selection_label.pack(side="left", padx=4)
        ttk.Label(filter_bar, text=hint, foreground="#666").pack(side="right")

        self.tree_frame = ttk.Frame(self.frame)
        self.tree = ttk.Treeview(self.tree_frame, show="headings", selectmode="browse")
        vsb = ttk.Scrollbar(self.tree_frame, orient="vertical", command=self.tree.yview)
        hsb = ttk.Scrollbar(self.tree_frame, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        self.tree_frame.rowconfigure(0, weight=1)
        self.tree_frame.columnconfigure(0, weight=1)
        self.tree.bind("<Double-1>", lambda _e: self.app.tab_double_click(self))
        self.tree.bind("<<TreeviewSelect>>", self.on_selection_changed)
        self.text_frame, self.text = build_text(self.frame)
        self.text_frame.pack_forget()
        self.tree_frame.pack(fill="both", expand=True, padx=6, pady=(0, 6))
        self.filter_var.trace_add("write", lambda *_: self.schedule_filter_refresh())
        self.state_filter.bind(
            "<<ComboboxSelected>>", lambda _e: self.refresh_table_view())
        self.update_button_states()

    def schedule_filter_refresh(self):
        if self._filter_job is not None:
            try:
                self.frame.after_cancel(self._filter_job)
            except tk.TclError:
                pass
        self._filter_job = self.frame.after(150, self._run_debounced_filter)

    def _run_debounced_filter(self):
        self._filter_job = None
        self.refresh_table_view()

    def load(self, force=False):
        if self.app.current_ctrl is None:
            self.info.config(text="未选择控制器")
            self.update_button_states()
            return
        ctrl = self.app.current_ctrl
        if self.loaded_ctrl != ctrl:
            self.tree.delete(*self.tree.get_children())
            self.tree.configure(columns=())
            self.tables = []
            self.headers = []
            self.row_data.clear()
            self.raw_text = ""
            self.friendly_text = ""
            self.loaded_ctrl = ctrl
            if not self.tree_mode:
                self.show_text("正在加载所选控制器的数据...")
        self._load_seq += 1
        seq = self._load_seq
        args = self.build_args(ctrl)
        self.info.config(text="加载中: storcli64 " + " ".join(args) + " J")
        self.update_button_states()
        self.app.update_data_action_state(self)

        def done(res):
            if ctrl != self.app.current_ctrl or seq != self._load_seq:
                return
            self.on_done(res)

        self.app.run_cmd(
            args + ["J"], done, timeout=DEFAULT_TIMEOUT, ctrl=ctrl,
            is_stale=lambda c=ctrl, s=seq:
                c != self.app.current_ctrl or s != self._load_seq)

    def on_done(self, res):
        if not res.get("ok"):
            self.raw_text = f"[错误] {res.get('error', '')}"
            self.show_text(self.raw_text)
            self.show_mode(False)
            self.info.config(text="失败")
            self.update_button_states()
            self.app.update_data_action_state(self)
            return
        self.raw_text = res["stdout"]
        if res["stderr"].strip():
            self.raw_text += "\n--- stderr ---\n" + res["stderr"]
        tables = []
        status_text = ""
        desc = ""
        try:
            payload = parse_json_output(res["stdout"])
            status_text, desc = command_status(payload)
            tables = list(iter_tables(payload["Controllers"][0].get("Response Data", {})))
        except Exception:
            tables = []
        if tables:
            self.tables = tables
            self.sort_state = {}
            self.refresh_table_view()
            self.show_mode(True)
            rows = sum(len(r) for _t, _h, r in tables)
            self.last_status = f"{tr_status(status_text) or '成功'} · {res['elapsed']:.1f}s · {rows} 行"
            self.last_refresh = time.strftime("%H:%M:%S")
            self.info.config(text=f"{self.last_status} · {self.last_refresh}")
        else:
            desc = str(desc or "")
            if desc and desc != "None":
                lines = [
                    f"状态: {tr_status(status_text) or '-'}",
                    f"说明: {tr_desc(desc)}",
                    "",
                    "该页当前没有数据。",
                ]
                if self.show_raw_hint:
                    lines.append("点右上「原始输出」可查看 storcli 原始返回。")
                self.friendly_text = "\n".join(lines)
                self.show_text(self.friendly_text)
            else:
                self.friendly_text = ""
                self.show_text(self.raw_text)
            self.show_mode(False)
            brief = tr_desc(desc) if desc and desc != "None" else "无表格数据"
            self.last_refresh = time.strftime("%H:%M:%S")
            self.info.config(
                text=f"{tr_status(status_text) or '完成'} · {brief} · "
                     f"{res['elapsed']:.1f}s · {self.last_refresh}")
        self.update_button_states()
        self.app.update_data_action_state(self)

    def update_button_states(self):
        available = (
            self.app.current_ctrl is not None
            and self.loaded_ctrl == self.app.current_ctrl)
        busy = self.app.operation_active
        has_tables = bool(self.tables)
        has_raw = bool(self.raw_text)
        has_filters = (
            bool(self.filter_var.get().strip())
            or self.state_filter_var.get() != "全部")
        set_widget_enabled(
            self.refresh_btn, available and not busy)
        set_widget_enabled(
            self.mode_btn, has_tables and has_raw)
        set_widget_enabled(self.export_btn, has_raw)
        set_widget_enabled(self.clear_btn, has_tables and has_filters)
        self.filter_entry.configure(
            state="normal" if has_tables else "disabled")
        self.state_filter.configure(
            state="readonly" if has_tables else "disabled")

    def show_tables(self, tables):
        self.headers = render_tables(self.tree, tables, row_data=self.row_data,
                                     heading_cmd=lambda hh: (lambda: self.sort_by(hh)))
        for header in self.headers:
            ascending = self.sort_state.get(header)
            suffix = " ▲" if ascending is True else " ▼" if ascending is False else ""
            self.tree.heading(
                header, text=tr_header(header) + suffix,
                command=lambda hh=header: self.sort_by(hh))
        self._count_summary = f"显示 {sum(len(r) for _t, _h, r in tables)} 行"
        self.selection_label.config(text=f"{self._count_summary} · 未选择")
        self.app.update_data_action_state(self)

    def row_state(self, row):
        for key, value in row.items():
            if "state" in str(key).lower() or "status" in str(key).lower():
                return str(value)
        return ""

    def row_matches(self, title, row):
        query = self.filter_var.get().strip().lower()
        searchable = " ".join(
            [str(title)]
            + [f"{tr_header(str(key))} {fmt_cell(value)}" for key, value in row.items()]
        ).lower()
        if query and query not in searchable:
            return False
        selected_filter = self.state_filter_var.get()
        if selected_filter == "全部":
            return True
        state = self.row_state(row)
        low = state.lower()
        tag = tag_for_state(state)
        if selected_filter == "异常":
            return tag == "red" or any(word in low for word in
                                      ("dgd", "dgrd", "degraded", "failed", "missing", "offln"))
        if selected_filter == "正常":
            return tag == "green" or any(word in low for word in
                                        ("optimal", "optl", "online", "onln", "good", "ok"))
        if selected_filter == "在线":
            return "onln" in low or "online" in low
        if selected_filter == "离线":
            return "offln" in low or "offline" in low
        if selected_filter == "未配置":
            return any(word in low for word in ("ugood", "ubad", "unconfigured"))
        if selected_filter == "热备":
            return any(word in low for word in ("ghs", "dhs", "hsp", "hot spare"))
        if selected_filter == "重建/初始化":
            return tag == "orange" or any(word in low for word in
                                         ("rbld", "rebuild", "init", "copyback"))
        return True

    def refresh_table_view(self):
        self.update_button_states()
        if not self.tables:
            return
        tables = self.visible_tables()
        self.show_tables(tables)
        total = sum(len(rows) for _title, _headers, rows in self.tables)
        shown = sum(len(rows) for _title, _headers, rows in tables)
        if not shown:
            self._count_summary = f"没有匹配数据 · 共 {total} 行"
            self.selection_label.config(text=self._count_summary)
        else:
            self._count_summary = f"显示 {shown}/{total} 行"
            self.selection_label.config(text=f"{self._count_summary} · 未选择")
        if self.last_status:
            self.info.config(
                text=f"{self.last_status}" +
                     (f" · {self.last_refresh}" if self.last_refresh else ""))

    def visible_tables(self):
        tables = []
        for title, headers, rows in self.tables:
            filtered = [row for row in rows if self.row_matches(title, row)]
            if filtered:
                tables.append((title, headers, filtered))
        return tables

    def export_table(self):
        if self.tree_mode and not self.tables:
            messagebox.showinfo(APP_TITLE, "当前没有可导出的表格数据。", parent=self.frame)
            return
        path = filedialog.asksaveasfilename(
            parent=self.frame, title="导出表格", defaultextension=".csv",
            filetypes=[("CSV 文件", "*.csv"), ("文本文件", "*.txt"), ("所有文件", "*.*")])
        if not path:
            return
        try:
            if path.lower().endswith(".csv"):
                tables = self.visible_tables()
                if not tables:
                    messagebox.showinfo(APP_TITLE, "当前没有可导出的表格数据。", parent=self.frame)
                    return
                headers = []
                for _title, table_headers, _rows in tables:
                    for h in table_headers:
                        if h not in headers:
                            headers.append(h)
                multi = len(tables) > 1
                with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                    writer = csv.writer(handle)
                    header_row = ([tr_header(h) for h in headers]
                                  if not multi
                                  else ["分组"] + [tr_header(h) for h in headers])
                    writer.writerow(header_row)
                    for title, _headers, rows in tables:
                        group_name = tr_title(title)
                        for row in rows:
                            values = [tr_state(fmt_cell(row.get(h))) for h in headers]
                            writer.writerow([group_name] + values if multi else values)
            else:
                with open(path, "w", encoding="utf-8") as handle:
                    handle.write(self.raw_text)
            self.info.config(
                text=f"已导出 {os.path.basename(path)} · {time.strftime('%H:%M:%S')}")
        except OSError as exc:
            messagebox.showerror(APP_TITLE, f"导出失败: {exc}", parent=self.frame)

    def clear_filters(self):
        self.filter_var.set("")
        self.state_filter_var.set("全部")
        self.refresh_table_view()

    def on_selection_changed(self, _event=None):
        selection = self.tree.selection()
        row = self.row_data.get(selection[0]) if selection else None
        prefix = self._count_summary or f"显示 {len(self.row_data)} 行"
        if row is None:
            self.selection_label.config(text=f"{prefix} · 未选择")
        else:
            state = tr_state(self.row_state(row))
            parts = []
            for key in ("EID:Slt", "DG/VD", "TYPE", "Model", "Name", "Size"):
                if key in row:
                    value = str(tr_state(fmt_cell(row[key]))).strip()
                    if len(value) > 28:
                        value = value[:25] + "..."
                    parts.append(value)
            if not parts:
                parts = [str(tr_state(fmt_cell(v)))[:28]
                         for _k, v in list(row.items())[:3]]
            if state:
                parts.append(state)
            self.selection_label.config(
                text=f"{prefix} · 选择: {' · '.join(parts)}")
        self.app.update_data_action_state(self)

    def state_tag(self, row):
        return row_state_tag(row)

    def sort_by(self, col):
        ascending = self.sort_state.get(col, True)
        self.sort_state[col] = not ascending
        reverse = not ascending

        self.tables = [
            (t, h, sorted(rows, key=lambda row: natural_sort_key(row.get(col, "")),
                          reverse=reverse))
            for t, h, rows in self.tables
        ]
        self.refresh_table_view()

    def show_mode(self, tree):
        self.tree_mode = tree
        if tree:
            self.text_frame.pack_forget()
            self.tree_frame.pack(fill="both", expand=True, padx=6, pady=(0, 6))
            self.mode_btn.config(text="原始输出")
        else:
            self.tree_frame.pack_forget()
            self.text_frame.pack(fill="both", expand=True, padx=6, pady=(0, 6))
            self.mode_btn.config(text="表格视图")

    def show_text(self, content):
        self.text.delete("1.0", "end")
        self.text.insert("end", content)

    def toggle_mode(self):
        if self.tree_mode:
            self.show_text(self.raw_text)
            self.show_mode(False)
        elif self.tables:
            self.show_mode(True)
        elif self.friendly_text:
            current = self.text.get("1.0", "end-1c")
            self.show_text(self.raw_text if current == self.friendly_text else self.friendly_text)

    def selected_dict(self):
        if self.loaded_ctrl != self.app.current_ctrl:
            messagebox.showinfo(APP_TITLE, "当前表格不属于已选择的控制器，请刷新后再操作。",
                                parent=self.frame)
            return None
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo(APP_TITLE, "请先在列表中选择一行数据。", parent=self.frame)
            return None
        row = self.row_data.get(sel[0])
        if row is None:
            messagebox.showinfo(APP_TITLE, "请选择数据行(不是分组标题行)。", parent=self.frame)
            return None
        return row



class EventsTab:
    SEVERITIES = ("全部", "严重", "警告", "信息")

    def __init__(self, parent, app):
        self.app = app
        self._load_seq = 0
        self.loaded_ctrl = None
        self.rows = []
        self.raw_text = ""
        self.raw_only_mode = False
        self.tree_mode = True
        self._filter_job = None
        self.frame = ttk.Frame(parent)
        bar = ttk.Frame(self.frame)
        bar.pack(fill="x", padx=6, pady=(6, 3))
        ttk.Label(bar, text="最近").pack(side="left")
        self.count_var = tk.StringVar(value="50")
        ttk.Spinbox(bar, from_=10, to=2000, textvariable=self.count_var, width=6).pack(side="left", padx=4)
        self.query_btn = ttk.Button(bar, text="查询事件", command=self.load)
        self.query_btn.pack(side="left", padx=4)
        self.tty_btn = ttk.Button(bar, text="TTY 日志", command=self.load_tty)
        self.tty_btn.pack(side="left", padx=4)
        self.export_btn = ttk.Button(bar, text="导出...", command=self.save_log)
        self.export_btn.pack(side="left", padx=4)
        self.info = ttk.Label(bar, text="", font=UI_FONT)
        self.info.pack(side="left", padx=10)
        self.view_btn = ttk.Button(bar, text="原始日志", command=self.toggle_mode, width=10)
        self.view_btn.pack(side="right")

        filter_bar = ttk.Frame(self.frame)
        filter_bar.pack(fill="x", padx=6, pady=(0, 4))
        ttk.Label(filter_bar, text="搜索:").pack(side="left")
        self.filter_var = tk.StringVar()
        self.filter_entry = ttk.Entry(
            filter_bar, textvariable=self.filter_var, width=32)
        self.filter_entry.pack(side="left", padx=(4, 8))
        ttk.Label(filter_bar, text="级别:").pack(side="left")
        self.severity_var = tk.StringVar(value="全部")
        self.severity = ttk.Combobox(
            filter_bar, textvariable=self.severity_var, values=self.SEVERITIES,
            state="readonly", width=8)
        self.severity.pack(side="left", padx=4)
        self.clear_btn = ttk.Button(
            filter_bar, text="清空", command=self.clear_filters, width=6)
        self.clear_btn.pack(side="left", padx=4)
        self.count_label = ttk.Label(filter_bar, text="", font=UI_FONT)
        self.count_label.pack(side="left", padx=8)

        self.tree_frame = ttk.Frame(self.frame)
        self.tree = ttk.Treeview(
            self.tree_frame, show="headings",
            columns=("time", "severity", "object", "message"), selectmode="browse")
        vsb = ttk.Scrollbar(self.tree_frame, orient="vertical", command=self.tree.yview)
        hsb = ttk.Scrollbar(self.tree_frame, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        self.tree_frame.rowconfigure(0, weight=1)
        self.tree_frame.columnconfigure(0, weight=1)
        for key, label, width in (
                ("time", "时间", 180), ("severity", "级别", 70),
                ("object", "对象", 130), ("message", "事件描述", 680)):
            self.tree.heading(key, text=label)
            self.tree.column(key, width=width, minwidth=60, anchor="w",
                             stretch=(key == "message"))
        self.tree.tag_configure("critical", foreground="#c62828")
        self.tree.tag_configure("warning", foreground="#b26a00")
        self.text_frame, self.text = build_text(self.frame)
        self.text_frame.pack_forget()
        self.tree_frame.pack(fill="both", expand=True, padx=6, pady=(0, 6))
        self.filter_var.trace_add("write", lambda *_: self.schedule_filter_render())
        self.severity.bind(
            "<<ComboboxSelected>>", lambda _e: self.render_events())
        self.update_button_states()

    def schedule_filter_render(self):
        if self._filter_job is not None:
            try:
                self.frame.after_cancel(self._filter_job)
            except tk.TclError:
                pass
        self._filter_job = self.frame.after(150, self._run_debounced_render)

    def _run_debounced_render(self):
        self._filter_job = None
        self.render_events()

    def load(self):
        if self.app.current_ctrl is None:
            return
        try:
            count = max(1, int(self.count_var.get()))
        except ValueError:
            count = 50
        self._run([f"/c{self.app.current_ctrl}", "show", "events", f"type=latest={count}"],
                  raw_only=False)

    def load_tty(self):
        if self.app.current_ctrl is None:
            return
        self._run([f"/c{self.app.current_ctrl}", "show", "termlog"], raw_only=True)

    def _run(self, args, raw_only=False):
        ctrl = self.app.current_ctrl
        self.prepare_controller(ctrl)
        self._load_seq += 1
        seq = self._load_seq
        self.info.config(text="加载中...")

        def done(res):
            if ctrl != self.app.current_ctrl or seq != self._load_seq:
                return
            self.on_done(res, raw_only)

        self.app.run_cmd(
            args, done, timeout=DEFAULT_TIMEOUT, ctrl=ctrl,
            is_stale=lambda c=ctrl, s=seq:
                c != self.app.current_ctrl or s != self._load_seq)

    def prepare_controller(self, ctrl):
        if self.loaded_ctrl == ctrl:
            return
        self.loaded_ctrl = ctrl
        self.rows = []
        self.raw_text = ""
        self.raw_only_mode = False
        self.tree.delete(*self.tree.get_children())
        self.text.delete("1.0", "end")
        self.count_label.config(text="")
        if ctrl is not None:
            self.text.insert("end", "控制器已切换，请重新查询事件日志。")
        self.update_button_states()

    def on_done(self, res, raw_only=False):
        if not res.get("ok"):
            self.raw_only_mode = False
            self.raw_text = f"[错误] {res.get('error', '')}"
            self.show_text(self.raw_text)
            self.show_mode(False)
            self.info.config(text="失败")
            self.update_button_states()
            return
        self.raw_text = res.get("stdout", "") or ""
        if (res.get("stderr") or "").strip():
            self.raw_text += "\n--- stderr ---\n" + res["stderr"]
        self.raw_only_mode = raw_only
        self.rows = [] if raw_only else self.parse_events(self.raw_text)
        if raw_only:
            self.render_raw_log()
            self.show_mode(False)
        elif self.rows:
            self.render_events()
            self.show_mode(True)
        else:
            self.show_text(self.raw_text or "(无输出)")
            self.show_mode(False)
        self.info.config(text=f"{res['elapsed']:.1f}s · {time.strftime('%H:%M:%S')}")
        self.update_button_states()

    def update_button_states(self):
        available = (
            self.app.current_ctrl is not None
            and self.loaded_ctrl == self.app.current_ctrl)
        busy = self.app.operation_active
        has_data = bool(self.rows or self.raw_text)
        has_filters = (
            bool(self.filter_var.get().strip())
            or self.severity_var.get() != "全部")
        set_widget_enabled(
            self.query_btn, available and not busy)
        set_widget_enabled(
            self.tty_btn, available and not busy)
        set_widget_enabled(self.export_btn, has_data)
        set_widget_enabled(
            self.view_btn, has_data and not self.raw_only_mode and bool(self.rows))
        set_widget_enabled(
            self.clear_btn, has_data and has_filters)
        self.filter_entry.configure(
            state="normal" if has_data else "disabled")
        self.severity.configure(
            state="readonly" if has_data else "disabled")

    _CRITICAL_RE = re.compile(
        r"\b(?:critical|fatal|dead|failed|failure|offline|degraded|missing|"
        r"unrecoverable|uncorrectable|medium error|media error|bad block|sense error)\b",
        re.I)
    _GENERIC_ERROR_RE = re.compile(r"\berror\b", re.I)
    _BENIGN_ERROR_RE = re.compile(
        r"(?:\bno\s+errors?\b|\berror\s*(?:count)?\s*[:=]\s*0\b|\b0\s+errors?\b)",
        re.I)
    _WARNING_RE = re.compile(
        r"\b(?:warning|rebuild(?:ing)?|foreign|predictive|copyback|punctur|"
        r"attention|temperature|over\s*temp|battery|degrad)\b",
        re.I)

    @classmethod
    def severity_for(cls, text, event_class=None):
        if event_class is not None:
            cls_str = str(event_class).strip().lower()
            if cls_str in ("2", "3", "4", "critical", "fatal", "dead"):
                return "严重"
            if cls_str in ("1", "warning"):
                return "警告"
            if cls_str in ("0", "-1", "-2", "info", "information", "progress", "debug"):
                return "信息"
        raw = str(text or "")
        if cls._CRITICAL_RE.search(raw):
            return "严重"
        if cls._GENERIC_ERROR_RE.search(raw) and not cls._BENIGN_ERROR_RE.search(raw):
            return "严重"
        if cls._WARNING_RE.search(raw):
            return "警告"
        return "信息"

    @staticmethod
    def object_for(text):
        patterns = (
            r"\b(?:PD|Drive)\s+[0-9a-fx]+(?:\([^)]+\)|:\d+)",
            r"\b(?:PD|Drive)\s+(\d+:\d+)", r"\bEID[: ]\s*(\d+)[ /:]Slt\s*(\d+)",
            r"\bVD\s*[\d/]+", r"\bDG\s*\d+", r"\bController\s*\d+",
        )
        for pattern in patterns:
            match = re.search(pattern, text, re.I)
            if match:
                return match.group(0)
        return "-"

    def parse_events(self, text):
        rows = []
        try:
            payload = parse_json_output(text)
            data = payload["Controllers"][0].get("Response Data", {})
            for _title, _headers, table_rows in iter_tables(data):
                for row in table_rows:
                    joined = " ".join(f"{k}={v}" for k, v in row.items())
                    time_value = next(
                        (str(v) for k, v in row.items()
                         if any(word in str(k).lower() for word in ("time", "date"))), "")
                    event_class = next(
                        (v for k, v in row.items()
                         if str(k).strip().lower() in ("class", "severity")), None)
                    message = next(
                        (str(v) for k, v in row.items()
                         if any(word in str(k).lower() for word in
                                ("description", "event", "value", "message"))), joined)
                    rows.append((time_value, self.severity_for(message, event_class),
                                 self.object_for(message), message))
            if rows:
                return rows
        except Exception:
            pass

        # Parse StorCLI multi-line event blocks (seqNum / Time / Class / Event Description)
        if re.search(r"^\s*(?:seqNum|Event Description)\s*:", text, re.M | re.I):
            current = {}

            def flush():
                desc = current.get("description", "").strip()
                if not desc:
                    return
                ts = current.get("time", "").strip()
                cls_val = current.get("class")
                rows.append((ts, self.severity_for(desc, cls_val),
                             self.object_for(desc), desc))

            for line in text.splitlines():
                stripped = line.strip()
                if not stripped:
                    continue
                if re.match(r"^seqNum\s*:", stripped, re.I):
                    flush()
                    current = {}
                    continue
                m_time = re.match(r"^Time\s*:\s*(.+)$", stripped, re.I)
                if m_time:
                    current["time"] = m_time.group(1).strip()
                    continue
                m_cls = re.match(r"^Class\s*:\s*(.+)$", stripped, re.I)
                if m_cls:
                    current["class"] = m_cls.group(1).strip()
                    continue
                m_desc = re.match(r"^Event Description\s*:\s*(.+)$", stripped, re.I)
                if m_desc:
                    current["description"] = m_desc.group(1).strip()
                    continue
            flush()
            if rows:
                return rows

        for line in text.splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            if re.fullmatch(r"Event Description", stripped, re.I):
                continue
            if re.match(
                    r"^(CLI Version|Operating system|Controller\s*=|"
                    r"Status\s*=|Description\s*=|[-=+]{3,})",
                    stripped, re.I):
                continue
            timestamp = ""
            message = stripped
            match = re.match(
                r"^(\d{4}[-/]\d{2}[-/]\d{2}[ T]\d{2}:\d{2}:\d{2})\s+(.+)$",
                stripped)
            if match:
                timestamp, message = match.group(1), match.group(2)
            elif re.match(r"^\d{2}/\d{2}/\d{4}", stripped):
                parts = re.split(r"\s{2,}", stripped, maxsplit=1)
                timestamp = parts[0]
                message = parts[1] if len(parts) > 1 else stripped
            else:
                parts = [p.strip() for p in re.split(r"\s{2,}|\t+", stripped) if p.strip()]
                if len(parts) >= 3:
                    timestamp = parts[0]
                    message = " ".join(parts[1:])
            rows.append((timestamp, self.severity_for(message),
                         self.object_for(message), message))
        return rows

    def render_events(self):
        if self.raw_only_mode:
            self.render_raw_log()
            return
        self.tree.delete(*self.tree.get_children())
        query = self.filter_var.get().strip().lower()
        severity = self.severity_var.get()
        shown = 0
        for time_value, level, obj, message in self.rows:
            text = " ".join((time_value, level, obj, message)).lower()
            if query and query not in text:
                continue
            if severity != "全部" and level != severity:
                continue
            tag = {"严重": "critical", "警告": "warning"}.get(level, "")
            self.tree.insert("", "end", values=(time_value, level, obj, message),
                             tags=(tag,) if tag else ())
            shown += 1
        self.count_label.config(text=f"显示 {shown}/{len(self.rows)} 条")
        self.update_button_states()

    def render_raw_log(self):
        query = self.filter_var.get().strip().casefold()
        severity = self.severity_var.get()
        lines = self.raw_text.splitlines()
        if not query and severity == "全部":
            shown = lines
        else:
            shown = [
                line for line in lines
                if (not query or query in line.casefold())
                and (severity == "全部"
                     or self.severity_for(line) == severity)
            ]
        if shown:
            self.show_text("\n".join(shown))
        elif query or severity != "全部":
            self.show_text("(没有匹配的 TTY 日志行)")
        else:
            self.show_text("(无输出)")
        self.count_label.config(
            text=f"显示 {len(shown)}/{len(lines)} 行")
        self.update_button_states()

    def clear_filters(self):
        self.filter_var.set("")
        self.severity_var.set("全部")
        self.render_events()

    def show_text(self, content):
        self.text.delete("1.0", "end")
        self.text.insert("end", content)

    def show_mode(self, tree):
        self.tree_mode = tree
        if tree:
            self.text_frame.pack_forget()
            self.tree_frame.pack(fill="both", expand=True, padx=6, pady=(0, 6))
            self.view_btn.config(text="原始日志")
        else:
            self.tree_frame.pack_forget()
            self.text_frame.pack(fill="both", expand=True, padx=6, pady=(0, 6))
            self.view_btn.config(text="表格视图")

    def toggle_mode(self):
        if self.raw_only_mode:
            self.render_raw_log()
            self.show_mode(False)
            return
        if self.tree_mode:
            self.show_text(self.raw_text or "(尚未查询事件)")
            self.show_mode(False)
        elif self.rows:
            self.render_events()
            self.show_mode(True)
        else:
            self.show_text(self.raw_text or "(尚未查询事件)")

    def save_log(self):
        if not self.raw_text:
            messagebox.showinfo(APP_TITLE, "当前没有可保存的日志。", parent=self.frame)
            return
        path = filedialog.asksaveasfilename(
            parent=self.frame, title="保存事件日志", defaultextension=".txt",
            filetypes=[("文本文件", "*.txt"), ("所有文件", "*.*")])
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(self.raw_text)
            self.info.config(text=f"已保存: {os.path.basename(path)}")
        except OSError as exc:
            messagebox.showerror(APP_TITLE, f"保存失败: {exc}", parent=self.frame)



class ConsoleTab:
    def __init__(self, parent, app):
        self.app = app
        self.history = []
        self.hist_idx = 0
        self.frame = ttk.Frame(parent)
        bar = ttk.Frame(self.frame)
        bar.pack(fill="x", padx=6, pady=6)
        ttk.Label(bar, text="storcli64", font=MONO_FONT).pack(side="left")
        self.entry = ttk.Entry(bar, font=MONO_FONT)
        self.entry.pack(side="left", fill="x", expand=True, padx=6)
        self.entry.bind("<Return>", lambda _e: self.run())
        self.entry.bind("<Up>", self.hist_prev)
        self.entry.bind("<Down>", self.hist_next)
        self.entry.bind("<KeyRelease>", lambda _e: self.update_button_states())
        self.entry.bind(
            "<<Paste>>",
            lambda _e: self.entry.after_idle(self.update_button_states),
            add="+")
        bind_context_menu(self.entry, lambda: [
            ("粘贴", lambda: self.entry.event_generate("<<Paste>>")),
            ("清空", lambda: self.entry.delete(0, "end"))])
        self.json_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(bar, text="JSON", variable=self.json_var).pack(side="left")
        self.run_btn = ttk.Button(
            bar, text="执行", command=self.run, state="disabled")
        self.run_btn.pack(side="left", padx=(6, 0))
        self.text_frame, self.text = build_text(self.frame)
        self.append("直接输入 StorCLI 参数并回车执行, 例如:\n"
                    "  /call show\n"
                    "  /c0 show all\n"
                    "  /c0/eall/sall show\n"
                    "  help\n")

    def update_button_states(self):
        set_widget_enabled(
            self.run_btn,
            bool(self.entry.get().strip())
            and not self.app.operation_active)

    def append(self, s):
        self.text.insert("end", s)
        self.text.see("end")

    def run(self):
        line = self.entry.get().strip()
        if not line:
            return
        if not self.app.require_operation_idle():
            return
        try:
            args = parse_console_args(line)
        except ValueError as exc:
            messagebox.showerror(APP_TITLE, f"参数解析失败: {exc}", parent=self.frame)
            return
        if not args:
            return
        if self.json_var.get() and args[-1].upper() != "J":
            args.append("J")
        self.history.append(line)
        self.hist_idx = len(self.history)
        self.append(f"\n{'-' * 72}\nstorcli64 {' '.join(args)}\n{'-' * 72}\n")
        self.entry.delete(0, "end")
        self.update_button_states()
        self.app.run_exclusive_cmd(
            args, self.on_done, "命令控制台", timeout=DEFAULT_TIMEOUT,
            ctrl=self.app.controller_from_args(args))

    def on_done(self, res):
        if res.get("ok"):
            self.append(res["stdout"])
            if res["stderr"].strip():
                self.append("\n--- stderr ---\n" + res["stderr"])
        else:
            self.append(f"[错误] {res.get('error', '')}")
        self.append(f"\n({res.get('elapsed', 0):.1f}s)\n")
        self.update_button_states()

    def hist_prev(self, _e):
        if not self.history or self.hist_idx <= 0:
            return "break"
        self.hist_idx -= 1
        self.entry.delete(0, "end")
        self.entry.insert(0, self.history[self.hist_idx])
        return "break"

    def hist_next(self, _e):
        if not self.history or self.hist_idx >= len(self.history):
            return "break"
        self.hist_idx += 1
        self.entry.delete(0, "end")
        if self.hist_idx < len(self.history):
            self.entry.insert(0, self.history[self.hist_idx])
        return "break"



class OverviewTab:
    """概览页: MSM 主界面风格的仪表盘 + 物理盘/背板表, 可切换原始输出."""

    STATE_COLORS_HEX = {"green": "#0a7d32", "red": "#c62828", "orange": "#b26a00"}

    def __init__(self, parent, app):
        self.app = app
        self.raw_text = ""
        self.tree_mode = True
        self.fw_build_time = ""
        self.fw_raw_checked = False
        self.fw_termlog_checked = False
        self._rd = None
        self._rd_ctrl = None
        self._rd_seq = 0
        self.loaded_ctrl = None
        self._load_seq = 0
        self._bg_vd_rows = []
        self._bg_pd_rows = []
        self._bg_snapshot = []
        self._bg_updated = ""
        self._bg_load_seq = 0
        self._bg_inflight = False
        self._bg_progress_pending = 0
        self._bg_progress_requested = set()
        self._bg_animation = {"vd": False, "pd": False}
        self._bg_refresh_job = None
        self.bg_details_window = None
        self.frame = ttk.Frame(parent)
        bar = ttk.Frame(self.frame)
        bar.pack(fill="x", padx=6, pady=6)
        self.refresh_btn = ttk.Button(
            bar, text="刷新", command=lambda: self.load(force=True))
        self.refresh_btn.pack(side="left")
        self.info = ttk.Label(bar, text="", font=UI_FONT)
        self.info.pack(side="left", padx=10)
        self.mode_btn = ttk.Button(
            bar, text="原始输出", command=self.toggle_mode,
            width=10, state="disabled")
        self.mode_btn.pack(side="right")

        self.dash = ttk.Frame(self.frame)
        self.dash.pack(fill="x", padx=6)
        for col in range(3):
            self.dash.columnconfigure(col, weight=1, uniform="dash")

        pf = ttk.LabelFrame(self.dash, text="属性")
        pf.grid(row=0, column=0, sticky="nsew", padx=(0, 3), pady=(0, 6))
        self.prop_labels = {}
        for i, (key, text) in enumerate([
                ("status", "状态:"), ("encl", "背板:"), ("pd", "物理盘:"),
                ("dg", "磁盘组:"), ("vd", "虚拟盘:"),
                ("model", "型号:"), ("sn", "序列号:")]):
            ttk.Label(pf, text=text, font=UI_FONT).grid(row=i, column=0, sticky="w", padx=8, pady=1)
            lbl = ttk.Label(pf, text="-", font=UI_FONT)
            lbl.grid(row=i, column=1, sticky="w", padx=8, pady=1)
            self.prop_labels[key] = lbl
        pf.columnconfigure(1, weight=1)

        uf = ttk.LabelFrame(self.dash, text="容量使用")
        uf.grid(row=0, column=1, sticky="nsew", padx=3, pady=(0, 6))
        self.pie_canvas = tk.Canvas(
            uf, width=140, height=140, highlightthickness=0,
            background=WINDOW_BG)
        self.pie_canvas.pack(side="left", padx=6, pady=6)
        leg = ttk.Frame(uf)
        leg.pack(side="left", fill="y", padx=4, pady=6)
        self.cap_total_lbl = ttk.Label(leg, text="总容量: -", font=UI_FONT)
        self.cap_total_lbl.pack(anchor="w", pady=2)
        self.cap_cfg_lbl = ttk.Label(leg, text="已配置: -", font=UI_FONT, foreground="#1565c0")
        self.cap_cfg_lbl.pack(anchor="w", pady=2)
        self.cap_unc_lbl = ttk.Label(leg, text="未配置: -", font=UI_FONT, foreground="#607d8b")
        self.cap_unc_lbl.pack(anchor="w", pady=2)

        bf = ttk.LabelFrame(self.dash, text="后台操作")
        bf.grid(row=0, column=2, sticky="nsew", padx=(3, 0), pady=(0, 6))
        self.bg_vd_lbl = ttk.Label(bf, text="虚拟盘进行中操作: -", font=UI_FONT)
        self.bg_vd_lbl.pack(anchor="w", padx=10, pady=(8, 2))
        self.bg_vd_bar = ttk.Progressbar(
            bf, orient="horizontal", mode="determinate",
            maximum=100, value=0)
        self.bg_vd_note = ttk.Label(
            bf, text="暂无后台操作", foreground="#666",
            font=(UI_FONT[0], UI_FONT[1] - 1))
        self.bg_vd_note.pack(anchor="w", padx=12, pady=(0, 6))
        self.bg_pd_lbl = ttk.Label(bf, text="物理盘进行中操作: -", font=UI_FONT)
        self.bg_pd_lbl.pack(anchor="w", padx=10, pady=(2, 2))
        self.bg_pd_bar = ttk.Progressbar(
            bf, orient="horizontal", mode="determinate",
            maximum=100, value=0)
        self.bg_pd_note = ttk.Label(
            bf, text="暂无后台操作", foreground="#666",
            font=(UI_FONT[0], UI_FONT[1] - 1))
        self.bg_pd_note.pack(anchor="w", padx=12, pady=(0, 4))
        self.bg_more_btn = tk.Button(
            bf, text="更多详情", command=self.show_bg_details,
            relief="flat", borderwidth=0, background=WINDOW_BG,
            foreground="#1565c0", activebackground=HOVER_BG,
            activeforeground="#1565c0", cursor="hand2",
            font=(UI_FONT[0], UI_FONT[1], "underline"),
            state="disabled")
        self.bg_more_btn.pack(anchor="w", padx=10, pady=(2, 8))

        af = ttk.LabelFrame(self.dash, text="高级软件选项")
        af.grid(row=1, column=0, sticky="nsew", padx=(0, 3), pady=(0, 6))
        self.aso_text = tk.Text(
            af, height=5, font=MONO_FONT, wrap="word",
            borderwidth=0, highlightthickness=0, state="disabled",
            background=CONTENT_BG, foreground=TEXT_FG,
            selectbackground=SELECT_BG, selectforeground=SELECT_FG)
        self.aso_text.pack(fill="both", expand=True, padx=6, pady=4)

        xf = ttk.LabelFrame(self.dash, text="快捷操作")
        xf.grid(row=1, column=1, sticky="nsew", padx=3, pady=(0, 6))
        self.quick_buttons = []
        for i, (text, cmd) in enumerate([
                ("创建虚拟驱动器", self.app.create_vd),
                ("控制器固件更新...", self.app.ctrl_fw),
                ("物理盘固件更新...", self.app.pd_fw),
                ("关闭报警", self.app.op_alarm_off),
                ("重新检测控制器", self.app.op_rescan)]):
            button = ttk.Button(
                xf, text=text, command=cmd, state="disabled")
            button.grid(
                row=i, column=0, sticky="w", padx=8, pady=1)
            self.quick_buttons.append(button)

        vf = ttk.LabelFrame(self.dash, text="固件版本信息")
        vf.grid(row=1, column=2, sticky="nsew", padx=(3, 0), pady=(0, 6))
        self.kv_tree = ttk.Treeview(vf, show="headings", columns=("item", "value"), height=6)
        kv_vsb = ttk.Scrollbar(vf, orient="vertical", command=self.kv_tree.yview)
        self.kv_tree.configure(yscrollcommand=kv_vsb.set)
        self.kv_tree.pack(side="left", fill="both", expand=True)
        kv_vsb.pack(side="right", fill="y")
        self.kv_tree.heading("item", text="项目")
        self.kv_tree.heading("value", text="值")
        self.kv_tree.column("item", width=140, anchor="w", stretch=False)
        self.kv_tree.column("value", width=260, anchor="w")

        self.tbl_wrap = ttk.LabelFrame(self.frame, text="物理盘 / 背板")
        self.tbl_wrap.pack(fill="both", expand=True, padx=6, pady=(0, 6))
        self.tbl_tree = ttk.Treeview(self.tbl_wrap, show="headings")
        tbl_vsb = ttk.Scrollbar(self.tbl_wrap, orient="vertical", command=self.tbl_tree.yview)
        self.tbl_tree.configure(yscrollcommand=tbl_vsb.set)
        self.tbl_tree.pack(side="left", fill="both", expand=True)
        tbl_vsb.pack(side="right", fill="y")

        self.text_frame, self.text = build_text(self.frame)
        self.text_frame.pack_forget()
        self._bg_refresh_job = self.app.root.after(10000, self._background_tick)
        self.update_button_states()

    def load(self, force=False):
        if self.app.current_ctrl is None:
            self.info.config(text="未选择控制器")
            self.update_button_states()
            return
        ctrl = self.app.current_ctrl
        self.fw_build_time = ""
        self.fw_raw_checked = False
        self.fw_termlog_checked = False
        self.clear_fw_build_time_display()
        if self.loaded_ctrl != ctrl:
            try:
                if (self.bg_details_window is not None
                        and self.bg_details_window.ctrl != ctrl):
                    self.bg_details_window.close()
            except tk.TclError:
                self.bg_details_window = None
            self.loaded_ctrl = ctrl
            self._rd = None
            self._rd_ctrl = None
            self._rd_seq = 0
            self.raw_text = ""
            self.fw_build_time = ""
            self.fw_raw_checked = False
            self.fw_termlog_checked = False
            self.tbl_tree.delete(*self.tbl_tree.get_children())
            self.tbl_tree.configure(columns=())
            self.kv_tree.delete(*self.kv_tree.get_children())
            for lbl in self.prop_labels.values():
                lbl.config(text="-", foreground="")
            self.cap_total_lbl.config(text="总容量: -")
            self.cap_cfg_lbl.config(text="已配置: -")
            self.cap_unc_lbl.config(text="未配置: -")
            self._bg_vd_rows = []
            self._bg_pd_rows = []
            self._bg_snapshot = []
            self._bg_updated = ""
            self._bg_progress_requested = set()
            self.refresh_background_ui()
            self.update_bg_details()
            self.aso_text.config(state="normal")
            self.aso_text.delete("1.0", "end")
            self.aso_text.config(state="disabled")
            self.draw_pie(0, 0)
            if not self.tree_mode:
                self.show_text("正在加载所选控制器的数据...")
        else:
            self.raw_text = ""
        self._load_seq += 1
        seq = self._load_seq
        self.info.config(text="加载中...")
        self.update_button_states()
        self.app.fetch_controller_all(
            ctrl, lambda res: self._main_done(res, ctrl, seq),
            force=force,
            is_stale=lambda: not self._request_is_current(ctrl, seq))

    def _request_is_current(self, ctrl, seq):
        return ctrl == self.app.current_ctrl and seq == self._load_seq

    def update_button_states(self):
        available = (
            self.app.current_ctrl is not None
            and self.loaded_ctrl == self.app.current_ctrl)
        busy = self.app.operation_active
        set_widget_enabled(
            self.refresh_btn,
            self.app.current_ctrl is not None and not busy)
        set_widget_enabled(
            self.mode_btn, self._rd is not None)
        for button in self.quick_buttons:
            set_widget_enabled(button, available and not busy)
        set_widget_enabled(
            self.bg_more_btn, available and bool(self._bg_snapshot))

    def _main_done(self, res, ctrl, seq):
        if ctrl != self.app.current_ctrl or seq != self._load_seq:
            return
        self.on_done(res, ctrl, seq)

    def _run_aux(self, args, ctrl, seq, callback, silent=False):
        def done(res):
            if not self._request_is_current(ctrl, seq):
                return
            callback(res)
        self.app.run_cmd(
            args, done, timeout=DEFAULT_TIMEOUT, ctrl=ctrl,
            is_stale=lambda: not self._request_is_current(ctrl, seq),
            silent=silent)

    def on_done(self, res, ctrl, seq):
        if not res.get("ok"):
            self.raw_text = f"[错误] {res.get('error', '')}"
            self.show_text(self.raw_text)
            self.show_mode(False)
            self.info.config(text="失败")
            self.update_button_states()
            return
        rd = {}
        status_text = ""
        try:
            payload = parse_json_output(res["stdout"])
            status_text, _d = command_status(payload)
            rd = payload["Controllers"][0].get("Response Data", {}) or {}
        except Exception:
            rd = {}
        if not isinstance(rd, dict) or not rd:
            self.raw_text = res["stdout"]
            self.show_text(self.raw_text)
            self.show_mode(False)
            self.info.config(text=f"{res['elapsed']:.1f}s")
            self.update_button_states()
            return
        self._rd = rd
        self._rd_ctrl = ctrl
        self._rd_seq = seq
        json_build_time = firmware_build_time_from_json(rd)
        if json_build_time:
            self.fw_build_time = json_build_time
            self.fw_raw_checked = True
            self.fw_termlog_checked = True
        self.update_props(rd)
        self.update_usage(rd)
        self.apply_background_rd(rd, request_progress=True, force_progress=True)
        self.update_aso(rd)
        self.render_kv(rd)
        tables = []
        for key in ("PD LIST", "Enclosure LIST"):
            rows = rd.get(key)
            if isinstance(rows, list) and rows:
                headers = []
                for row in rows:
                    for hkey in row:
                        if hkey not in headers:
                            headers.append(hkey)
                tables.append((key, headers, rows))
        render_tables(self.tbl_tree, tables)
        if self.tree_mode:
            self.show_mode(True)
        self.info.config(
            text=f"{tr_status(status_text) or '成功'} · {res['elapsed']:.1f}s · "
                 f"{time.strftime('%H:%M:%S')}")
        self.update_button_states()

        # Use VD count from show all J if already present; only query /vall if missing
        vds = rd.get("VD LIST")
        if not isinstance(vds, list):
            vds = rd.get("Virtual Drives")
        if isinstance(vds, list):
            self.prop_labels["vd"].config(text=str(len(vds)))
        elif isinstance(rd.get("Virtual Drives"), int):
            self.prop_labels["vd"].config(text=str(rd["Virtual Drives"]))
        else:
            self._run_aux(
                [f"/c{ctrl}/vall", "show", "J"], ctrl, seq, self.on_vd,
                silent=True)

        # Fetch plain-text show all only if firmware build time is missing or raw view is active
        if not self.fw_build_time or not self.tree_mode:
            self._run_aux(
                [f"/c{ctrl}", "show", "all"], ctrl, seq,
                lambda aux_res: self.on_raw(aux_res, ctrl, seq),
                silent=self.tree_mode)

    def update_props(self, rd):
        basics = rd.get("Basics")
        basics = basics if isinstance(basics, dict) else {}
        pds = rd.get("PD LIST")
        pds = pds if isinstance(pds, list) else []
        encls = rd.get("Enclosure LIST")
        encls = encls if isinstance(encls, list) else []
        dgs = set()
        for row in pds:
            dg = str(row.get("DG", "")).strip()
            if dg and dg not in ("-", "255"):
                dgs.add(dg)
        st = ""
        stsec = rd.get("Status")
        if isinstance(stsec, dict):
            st = str(stsec.get("Controller Status", ""))
        lbl = self.prop_labels["status"]
        lbl.config(text=tr_state(st) or "-")
        lbl.config(foreground=self.STATE_COLORS_HEX.get(tag_for_state(st), ""))
        self.prop_labels["encl"].config(text=str(len(encls)))
        self.prop_labels["pd"].config(text=str(len(pds)))
        self.prop_labels["dg"].config(text=str(len(dgs)))
        self.prop_labels["model"].config(text=str(basics.get("Model", "-")))
        self.prop_labels["sn"].config(text=str(basics.get("Serial Number", "-")))

    def update_usage(self, rd):
        pds = rd.get("PD LIST")
        pds = pds if isinstance(pds, list) else []
        total = cfg = 0
        for row in pds:
            size = parse_size_bytes(row.get("Size"))
            total += size
            low = str(row.get("State", "")).lower()
            if not (low.startswith("ugood") or low.startswith("ubad") or "jbod" in low):
                cfg += size
        unc = total - cfg
        self.cap_total_lbl.config(text=f"总容量: {fmt_size(total)}")
        self.cap_cfg_lbl.config(text=f"已配置: {fmt_size(cfg)}")
        self.cap_unc_lbl.config(text=f"未配置: {fmt_size(unc)}")
        self.draw_pie(cfg, unc)

    def draw_pie(self, cfg, unc):
        c = self.pie_canvas
        c.delete("all")
        total = cfg + unc
        x0, y0, x1, y1 = 8, 4, 132, 128
        if total <= 0:
            c.create_oval(x0, y0, x1, y1, fill="#cfd8dc", outline="")
            c.create_text(70, 134, text="无容量", font=UI_FONT)
            return
        c.create_oval(x0, y0, x1, y1, fill="#90a4ae", outline="")
        ext = 360.0 * cfg / total
        if ext > 0:
            c.create_arc(x0, y0, x1, y1, start=90, extent=-ext, fill="#1565c0", outline="")
        c.create_text(70, 134, text=f"已配置 {int(round(100.0 * cfg / total))}%", font=UI_FONT)

    def on_vd(self, res):
        if not res.get("ok"):
            self.prop_labels["vd"].config(text="-")
            self._bg_vd_rows = []
            self.rebuild_background_snapshot()
            self.refresh_background_ui()
            self.update_bg_details()
            return
        try:
            payload = parse_json_output(res["stdout"])
            rd = payload["Controllers"][0].get("Response Data", {}) or {}
        except Exception:
            rd = {}
        vds = rd.get("VD LIST")
        if not isinstance(vds, list):
            vds = rd.get("Virtual Drives")
        vds = vds if isinstance(vds, list) else []
        self.prop_labels["vd"].config(text=str(len(vds)))
        self._bg_vd_rows = vds
        self.rebuild_background_snapshot()
        self.refresh_background_ui()
        self.update_bg_details()

    def apply_background_rd(self, rd, request_progress=False,
                            force_progress=False, silent=False):
        vds = rd.get("VD LIST")
        if not isinstance(vds, list):
            vds = rd.get("Virtual Drives")
        if isinstance(vds, list):
            self._bg_vd_rows = vds
        pds = rd.get("PD LIST")
        if not isinstance(pds, list):
            pds = rd.get("Physical Drives")
        if isinstance(pds, list):
            self._bg_pd_rows = pds
        self.rebuild_background_snapshot()
        self._bg_updated = time.strftime("%H:%M:%S")
        self.refresh_background_ui()
        self.update_bg_details()
        if request_progress:
            self._bg_progress_requested = set()
            self.request_background_progress(
                force=force_progress, silent=silent)

    def rebuild_background_snapshot(self):
        previous = {item["key"]: item for item in self._bg_snapshot}
        entries = build_background_operations(
            self._bg_vd_rows, self._bg_pd_rows)
        for entry in entries:
            old = previous.get(entry["key"])
            if entry.get("progress") is None and old and old.get("progress") is not None:
                entry["progress"] = old["progress"]
                entry["status"] = old.get("status", entry["status"])
                entry["eta"] = old.get("eta", entry["eta"])
                entry["_needs_progress_refresh"] = True
        self._bg_snapshot = entries

    def refresh_background_ui(self):
        vd_entries = [item for item in self._bg_snapshot if item["kind"] == "vd"]
        pd_entries = [item for item in self._bg_snapshot if item["kind"] == "pd"]
        self._update_background_group("vd", self.bg_vd_lbl, self.bg_vd_bar,
                                      self.bg_vd_note, vd_entries)
        self._update_background_group("pd", self.bg_pd_lbl, self.bg_pd_bar,
                                      self.bg_pd_note, pd_entries)
        self.update_button_states()

    def _update_background_group(self, kind, label, bar, note, entries):
        caption = "虚拟盘进行中操作" if kind == "vd" else "物理盘进行中操作"
        count = len(entries)
        label.config(text=f"{caption}: {count}")
        known = [item["progress"] for item in entries
                 if item.get("progress") is not None]
        if not entries:
            bar.stop()
            self._bg_animation[kind] = False
            bar.configure(mode="determinate", value=0)
            bar.pack_forget()
            note.config(
                text=("当前无后台操作" if self._bg_updated else "暂无后台操作"),
                foreground=MUTED_COLOR)
            return
        stamp = self._bg_updated or "--"
        if not bar.winfo_manager():
            bar.pack(fill="x", padx=12, pady=(0, 2), before=note)
        if known:
            bar.stop()
            self._bg_animation[kind] = False
            average = round(sum(known) / len(known), 1)
            bar.configure(mode="determinate", value=average)
            prefix = "平均进度" if count > 1 else "进度"
            suffix = f" · 已获取 {len(known)}/{count}" if len(known) < count else ""
            note.config(
                text=f"{prefix} {average:g}%{suffix} · 更新 {stamp}",
                foreground=LINK_COLOR)
        else:
            bar.configure(mode="indeterminate")
            if not self._bg_animation[kind]:
                bar.start(24)
                self._bg_animation[kind] = True
            note.config(
                text=f"正在读取 StorCLI 进度 · 更新 {stamp}",
                foreground=WARNING_COLOR)

    def request_background_progress(self, force=False, silent=False):
        ctrl = self.app.current_ctrl
        if ctrl is None:
            return
        seq = self._bg_load_seq
        for entry in self._bg_snapshot:
            needs_refresh = (
                force
                or entry.get("progress") is None
                or entry.get("_needs_progress_refresh"))
            if not needs_refresh:
                continue
            args = self.progress_query_args(ctrl, entry)
            if not args or entry["key"] in self._bg_progress_requested:
                continue
            self._bg_progress_requested.add(entry["key"])
            self._bg_progress_pending += 1

            def done(res, target=dict(entry), request_ctrl=ctrl, request_seq=seq):
                self._bg_progress_pending = max(0, self._bg_progress_pending - 1)
                if (request_ctrl != self.app.current_ctrl
                        or request_seq != self._bg_load_seq):
                    return
                self.on_background_progress(res, target)

            self.app.run_cmd(
                args, done, timeout=30, ctrl=ctrl, silent=silent)

    @staticmethod
    def progress_query_args(ctrl, entry):
        code = entry.get("code", "")
        kind = entry.get("kind")
        if kind == "vd" and code in ("init", "migrate", "bgi", "cc"):
            try:
                index = entry["key"].split(":", 1)[1]
            except (KeyError, IndexError):
                return None
            return [f"/c{ctrl}/v{index}", "show", code, "J"]
        if kind == "pd" and code in ("rebuild", "copyback", "init",
                                     "patrolread", "erase"):
            parts = entry.get("key", "").split(":")
            if len(parts) != 3:
                return None
            return [f"/c{ctrl}/e{parts[1]}/s{parts[2]}",
                    "show", code, "J"]
        return None

    def on_background_progress(self, res, target):
        if not res.get("ok"):
            self.background_progress_error(
                f"进度读取失败: {res.get('error', '未知错误')}")
            return
        try:
            payload = parse_json_output(res.get("stdout", ""))
        except Exception:
            self.background_progress_error("StorCLI 未返回可解析的进度数据")
            return
        rows = operation_rows_from_payload(payload)
        selected = None
        for row in rows:
            candidate = background_operation_entry(
                row, target["kind"], target.get("code", ""))
            if candidate:
                selected = candidate
                break
        if selected is None:
            return
        selected["key"] = target["key"]
        selected["target"] = target["target"]
        if not selected.get("detail"):
            selected["detail"] = target.get("detail", "")
        replaced = False
        for index, current in enumerate(self._bg_snapshot):
            if current["key"] == target["key"]:
                self._bg_snapshot[index] = selected
                replaced = True
                break
        if not replaced:
            self._bg_snapshot.append(selected)
            self._bg_snapshot.sort(
                key=lambda item: (0 if item["kind"] == "vd" else 1,
                                  item["target"].casefold()))
        self._bg_updated = time.strftime("%H:%M:%S")
        self.refresh_background_ui()
        self.update_bg_details()

    def background_progress_error(self, message):
        self._bg_updated = time.strftime("%H:%M:%S")
        if self.bg_details_window is not None:
            self.bg_details_window.update_snapshot(
                self._bg_snapshot, self._bg_updated, error=message)

    def update_bg_details(self):
        window = self.bg_details_window
        if window is None:
            return
        try:
            if window.winfo_exists():
                window.update_snapshot(self._bg_snapshot, self._bg_updated)
        except tk.TclError:
            self.bg_details_window = None

    def show_bg_details(self):
        window = self.bg_details_window
        try:
            if window is not None and window.winfo_exists():
                window.lift()
                window.focus_force()
                return
        except tk.TclError:
            self.bg_details_window = None
        ctrl = self.app.current_ctrl
        if ctrl is None:
            messagebox.showinfo(
                "后台操作", "请先选择控制器。", parent=self.app.root)
            return
        window = BackgroundOperationsDialog(self, ctrl)
        self.bg_details_window = window
        window.update_snapshot(self._bg_snapshot, self._bg_updated)
        window.lift()

    def refresh_background(self, manual=False, details=None):
        if details is not None:
            self.bg_details_window = details
        ctrl = self.app.current_ctrl
        if ctrl is None:
            if details is not None:
                details.update_snapshot([], "", error="未选择控制器")
            return False
        if (self._bg_inflight or self._bg_progress_pending
                or self.app.operation_active or self.app.pending):
            if manual and details is not None:
                details.set_busy("后台数据刷新中，完成后会自动更新...")
            return False
        self._bg_inflight = True
        self._bg_load_seq += 1
        seq = self._bg_load_seq
        self._bg_progress_requested = set()
        if details is not None:
            details.set_busy(f"正在刷新控制器 {ctrl} 的后台操作...")

        def done(res):
            self._bg_inflight = False
            if ctrl != self.app.current_ctrl or seq != self._bg_load_seq:
                return
            if not res.get("ok"):
                self._bg_updated = time.strftime("%H:%M:%S")
                if details is not None:
                    details.update_snapshot(
                        self._bg_snapshot, self._bg_updated,
                        error=f"刷新失败: {res.get('error', '未知错误')}")
                return
            try:
                payload = parse_json_output(res.get("stdout", ""))
                rd = payload["Controllers"][0].get("Response Data", {}) or {}
            except Exception:
                self._bg_updated = time.strftime("%H:%M:%S")
                if details is not None:
                    details.update_snapshot(
                        self._bg_snapshot, self._bg_updated,
                        error="StorCLI 未返回可解析的后台操作数据")
                return
            self.apply_background_rd(
                rd, request_progress=True, force_progress=True,
                silent=not manual)

        self.app.fetch_controller_all(
            ctrl, done, force=True, silent=not manual,
            is_stale=lambda c=ctrl, s=seq:
                c != self.app.current_ctrl or s != self._bg_load_seq)
        return True

    def _background_tick(self):
        self._bg_refresh_job = None
        try:
            details_open = False
            if self.bg_details_window is not None:
                try:
                    details_open = bool(self.bg_details_window.winfo_exists())
                except tk.TclError:
                    self.bg_details_window = None
            overview_visible = self.app.nb.select() == str(self.frame)
            if details_open or (overview_visible and bool(self._bg_snapshot)):
                self.refresh_background()
        finally:
            try:
                if self.frame.winfo_exists():
                    self._bg_refresh_job = self.app.root.after(
                        10000, self._background_tick)
            except tk.TclError:
                pass

    def update_aso(self, rd):
        aso = rd.get("Advanced Software Option")
        lines = []
        if isinstance(aso, dict):
            aso = [aso]
        if isinstance(aso, list):
            for item in aso:
                if not isinstance(item, dict):
                    continue
                name = str(item.get("Adv S/W Opt", "")).strip()
                rest = [str(v).strip() for k, v in item.items()
                        if k.strip() != "Adv S/W Opt" and str(v).strip()
                        and str(v).strip() != "-"]
                lines.append(f"{name}: {' '.join(rest)}" if rest else name)
        self.aso_text.config(state="normal")
        self.aso_text.delete("1.0", "end")
        self.aso_text.insert("end", "\n".join(lines) if lines else "(无)")
        self.aso_text.config(state="disabled")

    def clear_fw_build_time_display(self):
        for iid in self.kv_tree.get_children():
            values = self.kv_tree.item(iid, "values")
            if values and str(values[0]) == "固件构建时间":
                self.kv_tree.delete(iid)

    def render_kv(self, rd):
        self.kv_tree.delete(*self.kv_tree.get_children())
        data = rd.get("Version")
        build_time_rendered = False
        if isinstance(data, dict):
            for key, value in data.items():
                if isinstance(value, (list, dict)):
                    continue
                key_norm = normalized_field(key)
                if key_norm in ("firmwarebuildtime", "firmwarebuilddate",
                                "fwbuildtime", "builddatetime"):
                    shown = normalize_fw_build_time(value)
                    build_time_rendered = build_time_rendered or bool(shown)
                else:
                    shown = tr_state(fmt_cell(value))
                self.kv_tree.insert("", "end", values=(tr_prop(key), shown))
            if self.fw_build_time and not build_time_rendered:
                self.kv_tree.insert("", "end", values=("固件构建时间", self.fw_build_time))
            elif not build_time_rendered:
                status = ("StorCLI 未提供"
                          if self.fw_raw_checked and self.fw_termlog_checked
                          else "正在读取...")
                self.kv_tree.insert("", "end", values=("固件构建时间", status))

    def on_raw(self, res, ctrl, seq):
        if (not self._request_is_current(ctrl, seq)
                or self._rd is None or self._rd_ctrl != ctrl
                or self._rd_seq != seq):
            return
        self.fw_raw_checked = True
        if res.get("ok"):
            build_time = parse_fw_build_time(res.get("stdout", "") or "")
            if build_time and build_time != self.fw_build_time:
                self.fw_build_time = build_time
            self.raw_text = res["stdout"]
            if res["stderr"].strip():
                self.raw_text += "\n--- stderr ---\n" + res["stderr"]
            if not self.tree_mode:
                self.show_text(self.raw_text)
        if self.fw_build_time:
            self.fw_termlog_checked = True
            self.render_kv(self._rd)
        elif not self.fw_termlog_checked:
            self.render_kv(self._rd)
            self._run_aux(
                [f"/c{ctrl}", "show", "termlog"], ctrl, seq,
                lambda aux_res: self.on_termlog(aux_res, ctrl, seq),
                silent=True)
        else:
            self.render_kv(self._rd)
        self.update_button_states()

    def on_termlog(self, res, ctrl, seq):
        if (not self._request_is_current(ctrl, seq)
                or self._rd is None or self._rd_ctrl != ctrl
                or self._rd_seq != seq):
            return
        self.fw_termlog_checked = True
        if not res.get("ok"):
            self.render_kv(self._rd)
            return
        termlog = filter_termlog_for_controller(
            res.get("stdout", "") or "", ctrl)
        versions = firmware_version_candidates_from_json(self._rd or {})
        build_time = ""
        for version in versions:
            build_time = parse_fw_build_time_for_version(
                termlog, version)
            if build_time:
                break
        if not build_time:
            build_time = parse_fw_build_time(
                termlog, prefer_last=True, allow_head_fallback=False)
        if build_time and build_time != self.fw_build_time:
            self.fw_build_time = build_time
        self.render_kv(self._rd)

    def show_mode(self, tree):
        self.tree_mode = tree
        if tree:
            self.text_frame.pack_forget()
            self.dash.pack(fill="x", padx=6)
            self.tbl_wrap.pack(fill="both", expand=True, padx=6, pady=(0, 6))
            self.mode_btn.config(text="原始输出")
        else:
            self.dash.pack_forget()
            self.tbl_wrap.pack_forget()
            self.text_frame.pack(fill="both", expand=True, padx=6, pady=(0, 6))
            self.mode_btn.config(text="表格视图")

    def show_text(self, content):
        self.text.delete("1.0", "end")
        self.text.insert("end", content)

    def toggle_mode(self):
        if self.tree_mode:
            if self.raw_text:
                self.show_text(self.raw_text)
            else:
                self.show_text("正在读取原始输出...")
                ctrl = self.app.current_ctrl
                if ctrl is not None and self._rd is not None:
                    seq = self._load_seq
                    self._run_aux(
                        [f"/c{ctrl}", "show", "all"], ctrl, seq,
                        lambda aux_res: self.on_raw(aux_res, ctrl, seq))
            self.show_mode(False)
        else:
            self.show_mode(True)



class ControllerTab:
    """控制器详情页: 关键摘要、分层属性、搜索与原始 JSON."""

    SUMMARY_FIELDS = (
        ("model", "型号"),
        ("status", "控制器状态"),
        ("serial", "序列号"),
        ("firmware", "固件版本"),
        ("driver", "驱动版本"),
        ("resources", "连接资源"),
    )
    SUMMARY_LAYOUT = (
        (0, 0, 2),  # 型号跨两列
        (0, 2, 1),
        (0, 3, 1),
        (1, 0, 1),
        (1, 1, 1),
        (1, 2, 2),  # 连接资源跨两列
    )
    OVERVIEW_GROUPS = (
        ("基本信息", (
            ("controller_no", "控制器编号"),
            ("overview_model", "型号"),
            ("overview_serial", "序列号"),
            ("personality", "当前模式"),
            ("controller_time", "控制器时间"),
        )),
        ("固件与驱动", (
            ("fw_package", "固件包版本"),
            ("fw_version", "固件版本"),
            ("bios_version", "BIOS 版本"),
            ("driver_name", "驱动名称"),
            ("driver_version", "驱动版本"),
        )),
        ("硬件与缓存", (
            ("chip_revision", "芯片修订版"),
            ("onboard_memory", "板载内存"),
            ("flash_size", "Flash 容量"),
            ("nvram_size", "NVRAM 容量"),
            ("roc_temp", "ROC 温度"),
            ("controller_temp", "控制器温度"),
        )),
        ("资源与健康", (
            ("overview_status", "控制器状态"),
            ("overview_resources", "存储资源"),
            ("memory_correctable", "可纠正内存错误"),
            ("memory_uncorrectable", "不可纠正内存错误"),
            ("bbu_status", "BBU 状态"),
            ("cachevault_state", "CacheVault 状态"),
        )),
    )

    def __init__(self, parent, app):
        self.app = app
        self.loaded_ctrl = None
        self._load_seq = 0
        self.raw_text = ""
        self.records = []
        self._raw_synced = False
        self._filter_job = None
        self.frame = ttk.Frame(parent)

        bar = ttk.Frame(self.frame)
        bar.pack(fill="x", padx=6, pady=6)
        self.refresh_btn = ttk.Button(
            bar, text="刷新", command=lambda: self.load(force=True))
        self.refresh_btn.pack(side="left")
        self.filter_label = ttk.Label(bar, text="筛选:")
        self.filter_label.pack(side="left", padx=(10, 4))
        self.filter_var = tk.StringVar()
        self.filter_entry = ttk.Entry(bar, textvariable=self.filter_var, width=24)
        self.filter_entry.pack(side="left")
        self.info = ttk.Label(bar, text="", font=UI_FONT)
        self.info.pack(side="left", padx=10)

        self.view_nb = ttk.Notebook(self.frame)
        self.view_nb.pack(fill="both", expand=True, padx=6, pady=(0, 6))
        self.overview_page = ttk.Frame(self.view_nb)
        self.detail_page = ttk.Frame(self.view_nb)
        self.raw_page = ttk.Frame(self.view_nb)
        self.view_nb.add(self.overview_page, text="概览")
        self.view_nb.add(self.detail_page, text="详细属性")
        self.view_nb.add(self.raw_page, text="原始 JSON")
        self.view_nb.bind("<<NotebookTabChanged>>", self.on_view_changed)

        self.summary = ttk.Frame(self.overview_page)
        self.summary.pack(fill="x", padx=6, pady=6)
        self.summary_values = {}
        for col in range(4):
            self.summary.columnconfigure(col, weight=1, uniform="summary")
        for row in range(2):
            self.summary.rowconfigure(row, weight=1)
        for (key, label), (row, col, span) in zip(self.SUMMARY_FIELDS, self.SUMMARY_LAYOUT):
            card = ttk.LabelFrame(self.summary, text=label)
            card.grid(
                row=row, column=col, columnspan=span, sticky="nsew",
                padx=(0 if col == 0 else 3, 0), pady=(0 if row == 0 else 3, 0))
            value = ttk.Label(card, text="-",
                              font=(UI_FONT[0], UI_FONT[1] + 1, "bold"),
                              wraplength=300 if span == 2 else 140,
                              justify="left", anchor="w")
            value.pack(fill="x", padx=8, pady=(6, 8))
            self.summary_values[key] = value

        self.overview_wrap = ttk.LabelFrame(self.overview_page, text="系统概览")
        self.overview_wrap.pack(fill="x", padx=6, pady=(0, 6))
        self.overview_grid = ttk.Frame(self.overview_wrap)
        self.overview_grid.pack(fill="x", padx=4, pady=4)
        self.overview_grid.columnconfigure(0, weight=1, uniform="overview")
        self.overview_grid.columnconfigure(1, weight=1, uniform="overview")
        self.overview_values = {}
        for index, (title, fields) in enumerate(self.OVERVIEW_GROUPS):
            group = ttk.LabelFrame(self.overview_grid, text=title, padding=(6, 4))
            group.grid(row=index // 2, column=index % 2, sticky="nsew",
                       padx=(0 if index % 2 == 0 else 3, 0), pady=(0, 3))
            group.columnconfigure(1, weight=1)
            for row, (key, label_text) in enumerate(fields):
                ttk.Label(group, text=f"{label_text}:").grid(
                    row=row, column=0, sticky="nw", padx=(0, 8), pady=1)
                value = ttk.Label(group, text="-", wraplength=330, justify="left")
                value.grid(row=row, column=1, sticky="nw", pady=1)
                self.overview_values[key] = value

        self.detail_wrap = ttk.LabelFrame(self.detail_page, text="控制器详细属性")
        self.detail_wrap.pack(fill="both", expand=True, padx=6, pady=6)
        self.tree_frame = ttk.Frame(self.detail_wrap)
        self.tree = ttk.Treeview(
            self.tree_frame, show="tree headings", columns=("value",),
            selectmode="browse")
        vsb = ttk.Scrollbar(self.tree_frame, orient="vertical", command=self.tree.yview)
        hsb = ttk.Scrollbar(self.tree_frame, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        self.tree_frame.rowconfigure(0, weight=1)
        self.tree_frame.columnconfigure(0, weight=1)
        self.tree_frame.pack(fill="both", expand=True)
        self.tree.heading("#0", text="项目")
        self.tree.heading("value", text="值")
        self.tree.column("#0", width=380, minwidth=220, anchor="w")
        self.tree.column("value", width=700, minwidth=260, anchor="w", stretch=True)
        self.tree.tag_configure("section", font=(UI_FONT[0], UI_FONT[1], "bold"),
                                foreground="#1565c0")
        self.tree.tag_configure("green", foreground="#0a7d32")
        self.tree.tag_configure("red", foreground="#c62828")
        self.tree.tag_configure("orange", foreground="#b26a00")

        raw_bar = ttk.Frame(self.raw_page)
        raw_bar.pack(fill="x", padx=6, pady=(6, 0))
        self.save_raw_btn = ttk.Button(
            raw_bar, text="另存为...", command=self.save_raw, state="disabled")
        self.save_raw_btn.pack(side="left")
        self.text_frame, self.text = build_text(self.raw_page)

        bind_context_menu(self.tree, lambda: [
            ("复制值", self.copy_selected),
            ("复制项目与值", self.copy_selected_pair),
            "-",
            ("全部展开", lambda: self.set_all_open(True)),
            ("全部折叠", lambda: self.set_all_open(False)),
        ])
        self.filter_var.trace_add("write", lambda *_: self.schedule_filter_details())
        self.on_view_changed()
        self.update_button_states()

    def schedule_filter_details(self):
        if self._filter_job is not None:
            try:
                self.frame.after_cancel(self._filter_job)
            except tk.TclError:
                pass
        self._filter_job = self.frame.after(150, self._run_debounced_details)

    def _run_debounced_details(self):
        self._filter_job = None
        self.render_details()

    def load(self, force=False):
        if self.app.current_ctrl is None:
            self.info.config(text="未选择控制器")
            self.update_button_states()
            return
        ctrl = self.app.current_ctrl
        if self.loaded_ctrl != ctrl:
            self.loaded_ctrl = ctrl
            self.raw_text = ""
            self._raw_synced = False
            self.records = []
            self.tree.delete(*self.tree.get_children())
            self.view_nb.select(self.overview_page)
            for label in self.summary_values.values():
                label.config(text="-", foreground="")
            for label in self.overview_values.values():
                label.config(text="-", foreground="")
        self._load_seq += 1
        seq = self._load_seq
        self.info.config(text="加载中...")
        self.update_button_states()
        self.app.fetch_controller_all(
            ctrl, lambda res: self._on_result(res, ctrl, seq),
            force=force,
            is_stale=lambda c=ctrl, s=seq:
                c != self.app.current_ctrl or s != self._load_seq)

    def on_view_changed(self, _event=None):
        try:
            current_index = self.view_nb.index(self.view_nb.select())
        except Exception:
            current_index = 0
        if current_index == 2 and not self._raw_synced:
            self.show_text(self.raw_text or "(尚未获取原始输出)")
            self._raw_synced = True
        self.update_button_states()

    def update_button_states(self):
        available = (
            self.app.current_ctrl is not None
            and self.loaded_ctrl == self.app.current_ctrl)
        try:
            detail_active = self.view_nb.index(self.view_nb.select()) == 1
        except Exception:
            detail_active = False
        detail_available = (
            detail_active and available and bool(self.records))
        set_widget_enabled(
            self.refresh_btn, available and not self.app.operation_active)
        set_widget_enabled(self.save_raw_btn, bool(self.raw_text))
        self.filter_entry.configure(
            state="normal" if detail_available else "disabled")
        self.filter_label.configure(
            foreground="" if detail_available else "#999")

    def _on_result(self, res, ctrl, seq):
        if ctrl != self.app.current_ctrl or seq != self._load_seq:
            return
        if not res.get("ok"):
            self.raw_text = f"[错误] {res.get('error', '')}"
            self.show_text(self.raw_text)
            self.view_nb.select(self.raw_page)
            self.info.config(text="读取失败")
            self.update_button_states()
            return
        self.raw_text = res.get("stdout", "") or ""
        if (res.get("stderr") or "").strip():
            self.raw_text += "\n--- stderr ---\n" + res["stderr"]
        self._raw_synced = False
        payload = None
        status_text = ""
        rd = {}
        try:
            payload = parse_json_output(res["stdout"])
            status_text, _desc = command_status(payload)
            rd = payload["Controllers"][0].get("Response Data", {}) or {}
        except Exception:
            pass
        if not isinstance(rd, dict) or not rd:
            self.show_text(self.raw_text or "(无输出)")
            self._raw_synced = True
            self.view_nb.select(self.raw_page)
            self.info.config(text=f"{tr_status(status_text) or '解析失败'} · {res['elapsed']:.1f}s")
            self.update_button_states()
            return
        self.records = self.collect_records(rd)
        self.update_summary(rd)
        self.update_overview(rd)
        self.render_details()
        if self.view_nb.index(self.view_nb.select()) == 2:
            self.show_text(self.raw_text)
            self._raw_synced = True
        self.info.config(
            text=f"{tr_status(status_text) or '成功'} · {res['elapsed']:.1f}s · "
                 f"{len(self.records)} 项 · {time.strftime('%H:%M:%S')}")
        self.update_button_states()

    @staticmethod
    def find_first(node, names):
        wanted = {str(name).lower() for name in names}
        if isinstance(node, dict):
            for key, value in node.items():
                if str(key).strip().lower() in wanted and not isinstance(value, (dict, list)):
                    return value
            for value in node.values():
                found = ControllerTab.find_first(value, names)
                if found not in (None, ""):
                    return found
        elif isinstance(node, list):
            for value in node:
                found = ControllerTab.find_first(value, names)
                if found not in (None, ""):
                    return found
        return None

    def collect_records(self, rd):
        records = []

        def add_record(path, key_text, raw_value):
            key_cn = tr_controller_prop(key_text)
            val_cn = tr_state(fmt_cell(raw_value))
            tag = tag_for_state(str(raw_value))
            search_blob = " ".join((" > ".join(path), key_cn, key_text, val_cn)).lower()
            records.append((path, key_cn, val_cn, tag, search_blob))

        def walk(node, path):
            if not isinstance(node, dict):
                return
            for key, value in node.items():
                key_text = str(key)
                next_path = path + (self.section_label(key_text),)
                if isinstance(value, dict):
                    if value:
                        walk(value, next_path)
                    else:
                        add_record(next_path, "(空)", "")
                elif isinstance(value, list):
                    if value and all(not isinstance(item, (dict, list)) for item in value):
                        shown = ", ".join(fmt_cell(item) for item in value)
                    else:
                        shown = f"共 {len(value)} 项"
                    add_record(path, key_text, shown)
                else:
                    add_record(path, key_text, fmt_cell(value))

        walk(rd, ())
        return records

    @staticmethod
    def section_label(key):
        cleaned = clean_section_name(key)
        return CONTROLLER_SECTION_CN.get(
            cleaned, SECTION_CN.get(cleaned, TITLE_CN.get(cleaned, tr_controller_prop(cleaned))))

    def update_summary(self, rd):
        basics = rd.get("Basics")
        basics = basics if isinstance(basics, dict) else {}
        status = rd.get("Status")
        status = status if isinstance(status, dict) else {}
        version = rd.get("Version")
        version = version if isinstance(version, dict) else rd
        values = {
            "model": basics.get("Model") or rd.get("Product Name"),
            "status": status.get("Controller Status"),
            "serial": basics.get("Serial Number"),
            "firmware": self.find_first(version, (
                "Firmware Package Build", "Firmware Version", "Firmware Revision")),
            "driver": self.find_first(version, ("Driver Version",)),
        }
        counts = self.resource_counts(rd)
        values["resources"] = " · ".join(f"{short} {count}" for short, count in counts) if counts else "-"
        for key, value in values.items():
            shown = tr_state(fmt_cell(value)) if value not in (None, "") else "-"
            label = self.summary_values[key]
            label.config(text=shown)
            if key == "status":
                label.config(foreground={
                    "green": "#0a7d32", "red": "#c62828", "orange": "#b26a00",
                }.get(tag_for_state(str(value)), ""))

    @staticmethod
    def resource_counts(rd):
        specs = (
            ("PD", "PD LIST", "Physical Drives"),
            ("VD", "VD LIST", "Virtual Drives"),
            ("DG", "DG LIST", "Drive Groups"),
            ("背板", "Enclosure LIST", "Enclosures"),
            ("JBOD", "JBOD LIST", "JBOD Drives"),
        )
        counts = []
        for short, list_key, count_key in specs:
            value = rd.get(list_key)
            if isinstance(value, list):
                counts.append((short, len(value)))
                continue
            value = rd.get(count_key)
            if isinstance(value, int) or (isinstance(value, str) and value.isdigit()):
                counts.append((short, int(value)))
        return counts

    def update_overview(self, rd):
        basics = rd.get("Basics")
        basics = basics if isinstance(basics, dict) else {}
        version = rd.get("Version")
        version = version if isinstance(version, dict) else {}
        status = rd.get("Status")
        status = status if isinstance(status, dict) else {}
        hwcfg = rd.get("HwCfg")
        hwcfg = hwcfg if isinstance(hwcfg, dict) else {}
        cachevault = rd.get("Cachevault_Info")
        if isinstance(cachevault, list) and cachevault and isinstance(cachevault[0], dict):
            cachevault = cachevault[0]
        cachevault = cachevault if isinstance(cachevault, dict) else {}
        counts = self.resource_counts(rd)
        values = {
            "controller_no": basics.get("Controller"),
            "overview_model": basics.get("Model") or rd.get("Product Name"),
            "overview_serial": basics.get("Serial Number"),
            "personality": status.get("Current Personality"),
            "controller_time": basics.get("Current Controller Date/Time"),
            "fw_package": version.get("Firmware Package Build") or version.get("FW Package Build"),
            "fw_version": version.get("Firmware Version") or version.get("FW Version"),
            "bios_version": version.get("Bios Version") or version.get("BIOS Version"),
            "driver_name": version.get("Driver Name"),
            "driver_version": version.get("Driver Version"),
            "chip_revision": hwcfg.get("ChipRevision"),
            "onboard_memory": hwcfg.get("On Board Memory Size"),
            "flash_size": hwcfg.get("Flash Size"),
            "nvram_size": hwcfg.get("NVRAM Size"),
            "roc_temp": hwcfg.get("ROC temperature(Degree Celsius)"),
            "controller_temp": hwcfg.get("Ctrl temperature(Degree Celsius)"),
            "overview_status": status.get("Controller Status"),
            "overview_resources": " · ".join(f"{short} {count}" for short, count in counts),
            "memory_correctable": status.get("Memory Correctable Errors"),
            "memory_uncorrectable": status.get("Memory Uncorrectable Errors"),
            "bbu_status": status.get("BBU Status") or hwcfg.get("BBU"),
            "cachevault_state": cachevault.get("State"),
        }
        colors = {"green": "#0a7d32", "red": "#c62828", "orange": "#b26a00"}
        for key, value in values.items():
            shown = tr_state(fmt_cell(value)) if value not in (None, "") else "-"
            label = self.overview_values[key]
            label.config(text=shown, foreground="")
            if key in ("overview_status", "bbu_status", "cachevault_state"):
                label.config(foreground=colors.get(tag_for_state(str(value)), ""))
            elif key.startswith("memory_"):
                try:
                    if int(value) > 0:
                        label.config(foreground=colors["red"])
                except (TypeError, ValueError):
                    pass

    def render_details(self):
        self.tree.delete(*self.tree.get_children())
        query = self.filter_var.get().strip().lower()
        displayed = 0
        section_nodes = {}
        for path, key_text, value_text, tag, search_blob in self.records:
            if query and query not in search_blob:
                continue
            display_path = path or ("控制器属性",)
            parent = ""
            for depth in range(len(display_path)):
                partial = display_path[:depth + 1]
                node_id = section_nodes.get(partial)
                if node_id is None:
                    parent_path = partial[:-1]
                    parent = section_nodes.get(parent_path, "")
                    node_id = self.tree.insert(
                        parent, "end", text=partial[-1], values=("",),
                        tags=("section",), open=True)
                    section_nodes[partial] = node_id
                parent = node_id
            self.tree.insert(parent, "end", text=key_text, values=(value_text,),
                             tags=(tag,) if tag else ())
            displayed += 1
        if not displayed:
            self.tree.insert("", "end", text="(没有匹配的详细信息)" if query
                             else "(尚未获取详细信息)", values=("",))

    def copy_selected(self):
        selection = self.tree.selection()
        if not selection:
            return
        values = self.tree.item(selection[0], "values")
        self.frame.clipboard_clear()
        self.frame.clipboard_append(str(values[0]) if values else "")

    def copy_selected_pair(self):
        selection = self.tree.selection()
        if not selection:
            return
        item = self.tree.item(selection[0])
        values = item.get("values", ())
        text = f"{item.get('text', '')}: {values[0] if values else ''}"
        self.frame.clipboard_clear()
        self.frame.clipboard_append(text)

    def set_all_open(self, opened):
        def toggle_branch(parent=""):
            for item in self.tree.get_children(parent):
                children = self.tree.get_children(item)
                if children:
                    self.tree.item(item, open=opened)
                    toggle_branch(item)

        toggle_branch()

    def show_text(self, content):
        self.text.delete("1.0", "end")
        self.text.insert("end", content)

    def save_raw(self):
        if not self.raw_text:
            messagebox.showinfo(APP_TITLE, "当前没有可保存的原始输出。", parent=self.frame)
            return
        path = filedialog.asksaveasfilename(
            parent=self.frame, title="保存控制器原始输出", defaultextension=".json",
            filetypes=[("JSON 文件", "*.json"), ("文本文件", "*.txt"), ("所有文件", "*.*")])
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(self.raw_text)
            self.info.config(text=f"已保存: {os.path.basename(path)}")
        except OSError as exc:
            messagebox.showerror(APP_TITLE, f"保存失败: {exc}", parent=self.frame)
