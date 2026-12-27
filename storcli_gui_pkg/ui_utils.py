# -*- coding: utf-8 -*-
"""Shared Tkinter/ttk UI helpers and reusable result/progress windows."""

import base64
import os
import re
import tempfile
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .constants import (
    APP_ICON_B64, APP_TITLE, CONTENT_BG, DANGER_COLOR, HOVER_BG,
    MONO_FONT, SELECT_BG, SELECT_FG, TEXT_FG, UI_FONT,
)
from .i18n import (
    SECTION_CN, clean_section_name, tr_desc, tr_header, tr_prop, tr_state,
    tr_status, tr_title,
)
from .parsers import (
    command_status, extract_text_status, fmt_cell, iter_tables,
    parse_json_output, row_state_tag,
)

def render_tables(tree, tables, row_data=None, heading_cmd=None):
    """把 iter_tables 的结果渲染进 Treeview, 返回列名列表."""
    tree.delete(*tree.get_children())
    if row_data is not None:
        row_data.clear()
    all_headers = []
    for _title, headers, _rows in tables:
        for h in headers:
            if h not in all_headers:
                all_headers.append(h)
    tree["columns"] = all_headers
    for h in all_headers:
        opts = {"text": tr_header(h)}
        if heading_cmd:
            opts["command"] = heading_cmd(h)
        tree.heading(h, **opts)
        width = max(56, min(240, 10 * len(str(h)) + 24))
        tree.column(h, width=width, anchor="w", stretch=(h == all_headers[-1]))
    multi = len(tables) > 1
    for title, _headers, rows in tables:
        if multi:
            tree.insert("", "end", values=[f"— {tr_title(title)} —"] + [""] * (len(all_headers) - 1),
                        tags=("section",))
        for row in rows:
            values = [tr_state(fmt_cell(row.get(h))) for h in all_headers]
            tag = row_state_tag(row)
            iid = tree.insert("", "end", values=values, tags=(tag,) if tag else ())
            if row_data is not None:
                row_data[iid] = row
    tree.tag_configure("section", font=(UI_FONT[0], UI_FONT[1], "bold"), foreground="#1565c0")
    tree.tag_configure("green", foreground="#0a7d32")
    tree.tag_configure("red", foreground="#c62828")
    tree.tag_configure("orange", foreground="#b26a00")
    return all_headers



def apply_menu_item_colors(menu):
    """Preserve custom entry colors while applying the pale-blue hover background."""
    menu.configure(activebackground=HOVER_BG, activeforeground=TEXT_FG)
    end = menu.index("end")
    if end is None:
        return
    for index in range(end + 1):
        try:
            if menu.type(index) == "cascade":
                submenu = menu.entrycget(index, "menu")
                if submenu:
                    apply_menu_item_colors(menu.nametowidget(submenu))
            foreground = str(menu.entrycget(index, "foreground"))
            if foreground:
                menu.entryconfigure(
                    index, activebackground=HOVER_BG,
                    activeforeground=foreground)
        except tk.TclError:
            continue



def set_widget_enabled(widget, enabled):
    if widget is None:
        return
    try:
        widget.configure(state="normal" if enabled else "disabled")
    except tk.TclError:
        pass



def bind_context_menu(widget, build_entries):
    """绑定右键菜单; build_entries() 返回 [(label, cmd[, style[, enabled]])], "-" 表示分隔线."""
    menu = tk.Menu(
        widget, tearoff=0, background=CONTENT_BG, foreground=TEXT_FG,
        activebackground=HOVER_BG, activeforeground=TEXT_FG)

    def popup(event):
        try:
            if isinstance(widget, ttk.Treeview):
                iid = widget.identify_row(event.y)
                if iid:
                    widget.selection_set(iid)
                    widget.focus(iid)
            entries = build_entries()
            if not entries:
                return "break"
            menu.delete(0, "end")
            for item in entries:
                if item == "-":
                    menu.add_separator()
                else:
                    style_flag = item[2] if len(item) > 2 else None
                    enabled = item[3] if len(item) > 3 else True
                    opts = {
                        "label": item[0],
                        "command": item[1],
                        "state": "normal" if enabled else "disabled",
                    }
                    if style_flag == "danger":
                        opts["foreground"] = DANGER_COLOR
                    menu.add_command(**opts)
            apply_menu_item_colors(menu)
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()
        return "break"

    widget.bind("<Button-3>", popup)
    return menu



def text_menu_entries(text):
    def copy_sel():
        try:
            sel = text.get("sel.first", "sel.last")
        except tk.TclError:
            return
        text.clipboard_clear()
        text.clipboard_append(sel)

    def copy_all():
        text.clipboard_clear()
        text.clipboard_append(text.get("1.0", "end-1c"))

    def select_all():
        text.tag_add("sel", "1.0", "end")

    return [("复制选中", copy_sel), ("复制全部", copy_all), ("全选", select_all)]



def build_text(parent):
    """带双向滚动条的文本区, 返回 (frame, text)."""
    frame = ttk.Frame(parent)
    text = tk.Text(
        frame, font=MONO_FONT, wrap="none", background=CONTENT_BG,
        foreground=TEXT_FG, insertbackground=TEXT_FG,
        selectbackground=SELECT_BG, selectforeground=SELECT_FG)
    vsb = ttk.Scrollbar(frame, orient="vertical", command=text.yview)
    hsb = ttk.Scrollbar(frame, orient="horizontal", command=text.xview)
    text.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
    bind_context_menu(text, lambda: text_menu_entries(text))
    text.grid(row=0, column=0, sticky="nsew")
    vsb.grid(row=0, column=1, sticky="ns")
    hsb.grid(row=1, column=0, sticky="ew")
    frame.rowconfigure(0, weight=1)
    frame.columnconfigure(0, weight=1)
    frame.pack(fill="both", expand=True, padx=6, pady=(0, 6))
    return frame, text



def show_result_window(app, title, res, command=""):
    win = tk.Toplevel(app.root)
    win.title(f"{title} - {APP_TITLE}")
    win.geometry("880x560")
    win.transient(app.root)
    top = ttk.Frame(win)
    top.pack(fill="x", padx=10, pady=(8, 4))
    ttk.Label(top, text=f"storcli64 {command}", font=MONO_FONT).pack(anchor="w")
    if res.get("ok"):
        status = tr_status(extract_text_status(res.get("stdout", "")) or (
            "Success" if res.get("code") == 0 else f"ExitCode {res.get('code')}"))
        try:
            st, desc = command_status(parse_json_output(res["stdout"]))
            if st:
                status = tr_status(st) + (f" ({tr_desc(desc)})" if desc and desc != "None" else "")
        except Exception:
            pass
        m = re.search(r"^\s*Description\s*=\s*(.+)$", res.get("stdout", "") or "", re.M)
        if m and "(" not in status:
            status += f" ({tr_desc(m.group(1).strip())})"
        line = f"状态: {status}    耗时: {res.get('elapsed', 0):.1f}s"
    else:
        line = f"执行失败: {res.get('error', '')}"
    ttk.Label(top, text=line, font=UI_FONT).pack(anchor="w", pady=(2, 0))
    _frame, text = build_text(win)
    content = res.get("stdout", "") or ""
    if (res.get("stderr") or "").strip():
        content += "\n--- stderr ---\n" + res["stderr"]
    text.insert("end", content or "(无输出)")
    bar = ttk.Frame(win)
    bar.pack(fill="x", padx=10, pady=(0, 8))

    def copy_all():
        win.clipboard_clear()
        win.clipboard_append(content)

    def save_as():
        path = filedialog.asksaveasfilename(parent=win, defaultextension=".txt",
                                            filetypes=[("文本文件", "*.txt")])
        if path:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(content)

    ttk.Button(bar, text="复制全部", command=copy_all).pack(side="left")
    ttk.Button(bar, text="另存为...", command=save_as).pack(side="left", padx=6)
    ttk.Button(bar, text="关闭", command=win.destroy).pack(side="right")



class StructuredWindow(tk.Toplevel):
    """结构化详情窗口: 关键信息表 + 明细表格, 可切换原始输出; 无结构化数据时回退纯文本."""

    def __init__(self, app, title, res, command=""):
        super().__init__(app.root)
        self.app = app
        self.title(f"{title} - {APP_TITLE}")
        self.geometry("980x680")
        self.tree_mode = True
        self.raw_text = res.get("stdout", "") or ""
        if (res.get("stderr") or "").strip():
            self.raw_text += "\n--- stderr ---\n" + res["stderr"]
        top = ttk.Frame(self)
        top.pack(fill="x", padx=10, pady=(8, 2))
        ttk.Label(top, text=f"storcli64 {command}", font=MONO_FONT).pack(anchor="w")
        self.mode_btn = ttk.Button(top, text="原始输出", command=self.toggle_mode, width=10)
        self.mode_btn.pack(side="right")
        rd = {}
        status_text = ""
        try:
            payload = parse_json_output(res.get("stdout", ""))
            status_text, _d = command_status(payload)
            rd = payload["Controllers"][0].get("Response Data", {}) or {}
        except Exception:
            rd = {}
        if not isinstance(rd, dict) or not rd:
            line = f"状态: {tr_status(status_text) or ('成功' if res.get('code') == 0 else '失败')}"
            ttk.Label(self, text=line, font=UI_FONT).pack(anchor="w", padx=10)
            self.text_frame, self.text = build_text(self)
            self.text.insert("end", self.raw_text or "(无输出)")
            return
        line = f"状态: {tr_status(status_text) or '成功'}"
        ttk.Label(self, text=line, font=UI_FONT).pack(anchor="w", padx=10, pady=(0, 2))
        self.trees_frame = ttk.Frame(self)
        kv_wrap = ttk.LabelFrame(self.trees_frame, text="关键信息")
        kv_wrap.pack(fill="both", expand=True, pady=(0, 4))
        self.kv_tree = ttk.Treeview(kv_wrap, show="headings", columns=("item", "value"), height=14)
        kv_vsb = ttk.Scrollbar(kv_wrap, orient="vertical", command=self.kv_tree.yview)
        self.kv_tree.configure(yscrollcommand=kv_vsb.set)
        self.kv_tree.pack(side="left", fill="both", expand=True)
        kv_vsb.pack(side="right", fill="y")
        self.kv_tree.heading("item", text="项目")
        self.kv_tree.heading("value", text="值")
        self.kv_tree.column("item", width=260, anchor="w", stretch=False)
        self.kv_tree.column("value", width=640, anchor="w")
        tbl_wrap = ttk.LabelFrame(self.trees_frame, text="明细表格")
        tbl_wrap.pack(fill="both", expand=True)
        self.tbl_tree = ttk.Treeview(tbl_wrap, show="headings")
        tbl_vsb = ttk.Scrollbar(tbl_wrap, orient="vertical", command=self.tbl_tree.yview)
        self.tbl_tree.configure(yscrollcommand=tbl_vsb.set)
        self.tbl_tree.pack(side="left", fill="both", expand=True)
        tbl_vsb.pack(side="right", fill="y")
        self.trees_frame.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self.text_frame, self.text = build_text(self)
        self.text_frame.pack_forget()
        self.kv_tree.delete(*self.kv_tree.get_children())

        def add_scalar(k, v):
            if isinstance(v, (list, dict)):
                return
            if isinstance(v, str) and len(v) > 120:
                return
            self.kv_tree.insert("", "end", values=(tr_prop(k), tr_state(fmt_cell(v))))

        def add_section(name):
            pretty = clean_section_name(name)
            self.kv_tree.insert("", "end",
                                values=(f"— {SECTION_CN.get(pretty, pretty)} —", ""),
                                tags=("section",))

        for key, value in rd.items():
            if isinstance(value, dict):
                add_section(key)
                for k2, v2 in value.items():
                    if isinstance(v2, dict):
                        add_section(k2)
                        for k3, v3 in v2.items():
                            add_scalar(k3, v3)
                    else:
                        add_scalar(k2, v2)
            elif isinstance(value, list):
                continue
            else:
                add_scalar(key, value)
        self.kv_tree.tag_configure("section", font=(UI_FONT[0], UI_FONT[1], "bold"),
                                   foreground="#1565c0")
        render_tables(self.tbl_tree, list(iter_tables(rd)))
        bind_context_menu(self.kv_tree, lambda: [
            ("复制值", self._copy_kv),
            ("复制行", lambda: self._copy_row(self.kv_tree))])
        bind_context_menu(self.tbl_tree, lambda: [("复制行", lambda: self._copy_row(self.tbl_tree))])

    def _copy_kv(self):
        sel = self.kv_tree.selection()
        if sel:
            self.clipboard_clear()
            self.clipboard_append(str(self.kv_tree.item(sel[0], "values")[1]))

    def _copy_row(self, tree):
        sel = tree.selection()
        if sel:
            self.clipboard_clear()
            self.clipboard_append("\t".join(str(v) for v in tree.item(sel[0], "values")))

    def show_mode(self, tree):
        self.tree_mode = tree
        if tree:
            self.text_frame.pack_forget()
            self.trees_frame.pack(fill="both", expand=True, padx=8, pady=(0, 8))
            self.mode_btn.config(text="原始输出")
        else:
            self.trees_frame.pack_forget()
            self.text_frame.pack(fill="both", expand=True, padx=8, pady=(0, 8))
            self.mode_btn.config(text="表格视图")

    def toggle_mode(self):
        if self.tree_mode:
            self.text.delete("1.0", "end")
            self.text.insert("end", self.raw_text)
            self.show_mode(False)
        else:
            self.show_mode(True)



def show_structured(app, title, res, command=""):
    StructuredWindow(app, title, res, command)



class TaskProgressDialog(tk.Toplevel):
    """长时间后台任务进度与逐项结果."""

    def __init__(self, app, title, total):
        super().__init__(app.root)
        self.app = app
        self.title(f"{title} - {APP_TITLE}")
        self.geometry("820x520")
        self.minsize(680, 420)
        self.transient(app.root)
        self.total = max(1, int(total))
        self.completed = 0
        self.running = True
        self.results = []
        self.command_title = title
        self.protocol("WM_DELETE_WINDOW", self.close)

        top = ttk.Frame(self)
        top.pack(fill="x", padx=10, pady=(10, 4))
        self.title_var = tk.StringVar(value=title)
        self.title_lbl = ttk.Label(
            top, textvariable=self.title_var,
            font=(UI_FONT[0], UI_FONT[1] + 2, "bold"))
        self.title_lbl.pack(anchor="w")
        self.step_var = tk.StringVar(value="准备执行...")
        ttk.Label(top, textvariable=self.step_var, font=UI_FONT).pack(
            anchor="w", pady=(4, 0))
        self.progress = ttk.Progressbar(
            self, mode="determinate", maximum=self.total, value=0)
        self.progress.pack(fill="x", padx=10, pady=(4, 8))

        wrap = ttk.LabelFrame(self, text="任务明细")
        wrap.pack(fill="both", expand=True, padx=10, pady=(0, 8))
        self.tree = ttk.Treeview(
            wrap, show="headings",
            columns=("step", "target", "result", "elapsed", "description"))
        vsb = ttk.Scrollbar(wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        for key, label, width in (
                ("step", "步骤", 60), ("target", "目标", 120),
                ("result", "结果", 80), ("elapsed", "耗时", 80),
                ("description", "说明", 420)):
            self.tree.heading(key, text=label)
            self.tree.column(key, width=width, anchor="w",
                             stretch=(key == "description"))
        self.tree.tag_configure("success", foreground="#0a7d32")
        self.tree.tag_configure("failure", foreground="#c62828")

        bar = ttk.Frame(self)
        bar.pack(fill="x", padx=10, pady=(0, 10))
        self.output_btn = ttk.Button(
            bar, text="查看完整输出", command=self.show_output, state="disabled")
        self.output_btn.pack(side="left")
        self.close_btn = ttk.Button(
            bar, text="关闭", command=self.close, state="disabled")
        self.close_btn.pack(side="right")

    def update_step(self, index, label):
        self.step_var.set(f"正在处理 {index}/{self.total}: {label}")
        self.progress.configure(value=max(0, index - 1))

    def add_result(self, label, ok, desc, elapsed, res):
        self.completed += 1
        self.results.append((label, ok, desc, res))
        self.tree.insert(
            "", "end",
            values=(self.completed, label, "成功" if ok else "失败",
                    f"{elapsed:.1f}s", desc or "-"),
            tags=("success" if ok else "failure",))
        self.progress.configure(value=self.completed)

    def finish(self, all_ok):
        self.running = False
        self.progress.configure(value=self.total)
        self.step_var.set("任务完成" if all_ok else "任务完成，但存在失败项")
        self.title_var.set(
            self.command_title + (" - 成功" if all_ok else " - 有失败项"))
        self.title_lbl.config(
            foreground="#0a7d32" if all_ok else DANGER_COLOR)
        self.output_btn.config(state="normal")
        self.close_btn.config(state="normal")

    def close(self):
        if self.running:
            messagebox.showwarning(
                APP_TITLE, "任务仍在执行，请等待完成后再关闭进度窗口。", parent=self)
            return
        self.destroy()

    def show_output(self):
        if not self.results:
            return
        combined = "\n\n".join(
            (res.get("stdout", "") or "") for _label, _ok, _desc, res in self.results)
        all_ok = all(ok for _label, ok, _desc, _res in self.results)
        show_result_window(
            self.app, self.command_title,
            {"ok": all_ok, "stdout": combined, "stderr": "",
             "code": 0 if all_ok else 1, "elapsed": 0.0},
            "批量操作完整输出")



def apply_app_icon(root):
    """为标题栏设置应用图标 (替换 Tk 默认羽毛图标)."""
    try:
        icon_bytes = base64.b64decode(APP_ICON_B64)
        temp_dir = tempfile.gettempdir()
        path = os.path.join(temp_dir, "storcli_gui_app.ico")
        if not (os.path.isfile(path) and os.path.getsize(path) == len(icon_bytes)):
            try:
                with open(path, "wb") as fh:
                    fh.write(icon_bytes)
            except OSError:
                path = os.path.join(temp_dir, f"storcli_gui_app_{os.getpid()}.ico")
                with open(path, "wb") as fh:
                    fh.write(icon_bytes)
        root.iconbitmap(default=path)
    except Exception:
        pass
