# -*- coding: utf-8 -*-
"""Interactive modal and modeless dialogs for VD, DG, BBU, and firmware operations."""

import os
import re
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .constants import (
    CONTENT_BG, DANGER_COLOR, DEFAULT_TIMEOUT, GOOD_COLOR, HOVER_BG,
    LINK_COLOR, MONO_FONT, TEXT_FG, UI_FONT, WARNING_COLOR, WINDOW_BG,
)
from .i18n import battery_property_label, tr_state
from .parsers import (
    allowed_raids_for_count, battery_property_value,
    estimate_raid_usable_bytes, extract_drive_address, firmware_path_warning,
    fmt_cell, fmt_size, is_ugood, parse_size_bytes, tag_for_state,
    valid_pdperarray_options,
)
from .ui_utils import set_widget_enabled, show_result_window

class CreateVdDialog(tk.Toplevel):
    RAID_TYPES = ["RAID0", "RAID1", "RAID5", "RAID6", "RAID10", "RAID50", "RAID60"]
    MIN_DRIVES = {
        "RAID0": 1, "RAID1": 2, "RAID5": 3, "RAID6": 4,
        "RAID10": 4, "RAID50": 6, "RAID60": 8,
    }
    STRIP_SIZES = ["", "8", "16", "32", "64", "128", "256", "512", "1024"]
    WRITE_POLS = ["默认", "WB 回写", "WT 直写"]
    READ_POLS = ["默认", "RA 预读", "NORA 不预读"]
    IO_POLS = ["默认", "Direct 直读直写", "Cached 缓存"]
    PD_CACHE_POLS = ["默认", "启用", "禁用"]

    def __init__(self, app, drives, ctrl):
        super().__init__(app.root)
        self.app = app
        self.drives = drives
        self.ctrl = ctrl
        self.title(f"创建虚拟驱动器 - 控制器 {ctrl}")
        self.geometry("680x760")
        self.transient(app.root)
        form = ttk.Frame(self)
        form.pack(fill="x", padx=10, pady=8)
        ttk.Label(form, text="RAID 级别:").grid(row=0, column=0, sticky="e", pady=3)
        self.raid_var = tk.StringVar(value="RAID1")
        ttk.Combobox(form, textvariable=self.raid_var, values=self.RAID_TYPES,
                     state="readonly", width=10).grid(row=0, column=1, sticky="w", padx=6, pady=3)
        ttk.Label(form, text="每组盘数 (pdperarray):").grid(row=0, column=2, sticky="e", pady=3)
        self.pdperarray_var = tk.StringVar(value="")
        self.pdperarray_combo = ttk.Combobox(
            form, textvariable=self.pdperarray_var, state="disabled", width=12)
        self.pdperarray_combo.grid(row=0, column=3, sticky="w", padx=6, pady=3)
        ttk.Label(form, text="名称:").grid(row=1, column=0, sticky="e", pady=3)
        self.name_var = tk.StringVar()
        ttk.Entry(form, textvariable=self.name_var, width=14).grid(row=1, column=1, sticky="w", padx=6, pady=3)
        ttk.Label(form, text="容量 (MB):").grid(row=2, column=0, sticky="e", pady=3)
        self.size_var = tk.StringVar()
        ttk.Entry(form, textvariable=self.size_var, width=14).grid(row=2, column=1, sticky="w", padx=6, pady=3)
        ttk.Label(form, text="留空 = 使用全部容量").grid(row=2, column=2, sticky="w", padx=4)
        ttk.Label(form, text="条带大小 (KB):").grid(row=3, column=0, sticky="e", pady=3)
        self.strip_var = tk.StringVar()
        ttk.Combobox(form, textvariable=self.strip_var, values=self.STRIP_SIZES,
                     width=10).grid(row=3, column=1, sticky="w", padx=6, pady=3)
        ttk.Label(form, text="写策略:").grid(row=3, column=2, sticky="e", pady=3)
        self.wp_var = tk.StringVar(value="默认")
        ttk.Combobox(form, textvariable=self.wp_var, values=self.WRITE_POLS,
                     state="readonly", width=12).grid(row=3, column=3, sticky="w", padx=6, pady=3)
        ttk.Label(form, text="读策略:").grid(row=4, column=0, sticky="e", pady=3)
        self.rp_var = tk.StringVar(value="默认")
        ttk.Combobox(form, textvariable=self.rp_var, values=self.READ_POLS,
                     state="readonly", width=12).grid(row=4, column=1, sticky="w", padx=6, pady=3)
        ttk.Label(form, text="IO 策略:").grid(row=4, column=2, sticky="e", pady=3)
        self.io_var = tk.StringVar(value="默认")
        ttk.Combobox(form, textvariable=self.io_var, values=self.IO_POLS,
                     state="readonly", width=12).grid(row=4, column=3, sticky="w", padx=6, pady=3)
        ttk.Label(form, text="盘缓存:").grid(row=5, column=0, sticky="e", pady=3)
        self.pdc_var = tk.StringVar(value="默认")
        ttk.Combobox(form, textvariable=self.pdc_var, values=self.PD_CACHE_POLS,
                     state="readonly", width=12).grid(row=5, column=1, sticky="w", padx=6, pady=3)
        self.cbb_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(form, text="BBU 缺失时仍回写",
                        variable=self.cbb_var).grid(row=5, column=2, columnspan=2, sticky="w", padx=6, pady=3)
        self.noinit_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(form, text="跳过初始化 (noinit)",
                        variable=self.noinit_var).grid(row=6, column=2, columnspan=2, sticky="w", padx=6, pady=3)
        sel_hdr = ttk.Frame(form)
        sel_hdr.grid(row=7, column=0, columnspan=4, sticky="w", pady=(12, 2))
        ttk.Label(sel_hdr, text="可选物理盘(未配置-好), 勾选要使用的盘:").pack(side="left")
        ttk.Button(sel_hdr, text="全选", command=self.select_all, width=6).pack(side="left", padx=(8, 2))
        ttk.Button(sel_hdr, text="清空", command=self.select_none, width=6).pack(side="left")
        box_frame = ttk.Frame(form)
        box_frame.grid(row=8, column=0, columnspan=4, sticky="nsew", pady=2)
        self.canvas = tk.Canvas(
            box_frame, height=170, highlightthickness=0, background=CONTENT_BG)
        box_vsb = ttk.Scrollbar(box_frame, orient="vertical", command=self.canvas.yview)
        self.inner = ttk.Frame(self.canvas)
        self._win_id = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>",
                        lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>",
                         lambda e: self.canvas.itemconfig(self._win_id, width=e.width))
        self.canvas.configure(yscrollcommand=box_vsb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        box_vsb.pack(side="right", fill="y")
        self.vars = []
        if drives:
            for eid, slt, size, model, state in drives:
                var = tk.BooleanVar(value=False)
                self.vars.append(var)
                cb = tk.Checkbutton(self.inner,
                                    text=f"{eid}:{slt}    {size}    {tr_state(state)}    {model}",
                                    variable=var, command=self.update_preview, font=MONO_FONT,
                                    anchor="w")
                cb.pack(anchor="w", padx=4, pady=1)
                cb.bind("<MouseWheel>", self._on_wheel)
        else:
            ttk.Label(self.inner, text="(没有处于未配置(好)状态的物理盘)").pack(anchor="w", padx=4)
        self.canvas.bind("<MouseWheel>", self._on_wheel)
        self.inner.bind("<MouseWheel>", self._on_wheel)
        self.preview_var = tk.StringVar(value="")
        ttk.Label(form, textvariable=self.preview_var, font=MONO_FONT, foreground="#1565c0",
                  wraplength=600, justify="left").grid(row=9, column=0, columnspan=4, sticky="w", pady=(10, 0))
        self.validation_var = tk.StringVar(value="")
        self.validation_lbl = ttk.Label(
            form, textvariable=self.validation_var, wraplength=620, justify="left")
        self.validation_lbl.grid(row=10, column=0, columnspan=4, sticky="w", pady=(5, 0))
        self.capacity_var = tk.StringVar(value="")
        ttk.Label(form, textvariable=self.capacity_var, foreground="#555",
                  wraplength=620, justify="left").grid(
                      row=11, column=0, columnspan=4, sticky="w", pady=(3, 0))
        self.raid_var.trace_add("write", lambda *_: self.update_preview())
        self.pdperarray_var.trace_add("write", lambda *_: self.update_preview())
        self.name_var.trace_add("write", lambda *_: self.update_preview())
        self.size_var.trace_add("write", lambda *_: self.update_preview())
        self.strip_var.trace_add("write", lambda *_: self.update_preview())
        self.wp_var.trace_add("write", lambda *_: self.update_preview())
        self.rp_var.trace_add("write", lambda *_: self.update_preview())
        self.io_var.trace_add("write", lambda *_: self.update_preview())
        self.pdc_var.trace_add("write", lambda *_: self.update_preview())
        self.cbb_var.trace_add("write", lambda *_: self.update_preview())
        self.noinit_var.trace_add("write", lambda *_: self.update_preview())
        bar = ttk.Frame(self)
        bar.pack(fill="x", padx=10, pady=8)
        self.submit_btn = ttk.Button(bar, text="创建", command=self.submit)
        self.submit_btn.pack(side="right")
        ttk.Button(bar, text="取消", command=self.destroy).pack(side="right", padx=8)
        self.update_preview()

    def _on_wheel(self, event):
        self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    def select_all(self):
        for var in self.vars:
            var.set(True)
        self.update_preview()

    def select_none(self):
        for var in self.vars:
            var.set(False)
        self.update_preview()

    def selected_drives(self):
        return [d for d, var in zip(self.drives, self.vars) if var.get()]

    def sync_pdperarray(self, raid, count):
        options = valid_pdperarray_options(raid, count)
        if raid in ("RAID10", "RAID50", "RAID60"):
            str_opts = [str(v) for v in options]
            self.pdperarray_combo.configure(
                values=str_opts, state="readonly" if str_opts else "disabled")
            if str_opts:
                if self.pdperarray_var.get() not in str_opts:
                    self.pdperarray_var.set(str_opts[0])
                return int(self.pdperarray_var.get())
            if self.pdperarray_var.get():
                self.pdperarray_var.set("")
            return None
        self.pdperarray_combo.configure(values=(), state="disabled")
        if self.pdperarray_var.get():
            self.pdperarray_var.set("")
        return None

    def estimate_capacity(self, raid, selected, pdperarray=None):
        sizes = [parse_size_bytes(drive[2]) for drive in selected]
        sizes = [size for size in sizes if size > 0]
        if not sizes:
            return 0, 0, 0
        minimum = min(sizes)
        maximum = max(sizes)
        usable = estimate_raid_usable_bytes(raid, sizes, pdperarray=pdperarray)
        return usable, minimum, maximum

    def validate_selection(self, selected):
        raid = self.raid_var.get()
        errors = []
        warnings = []
        minimum_drives = self.MIN_DRIVES.get(raid, 1)
        pdperarray = self.sync_pdperarray(raid, len(selected))
        if len(selected) < minimum_drives:
            errors.append(f"{raid} 至少需要 {minimum_drives} 块物理盘。")
        elif raid in ("RAID10", "RAID50", "RAID60") and pdperarray is None:
            if raid == "RAID10":
                errors.append("RAID10 需要偶数块物理盘。")
            else:
                errors.append(
                    f"{raid} 所选盘数 ({len(selected)}) 无法平均划分为至少 2 个有效子阵列。")
        usable, minimum, maximum = self.estimate_capacity(
            raid, selected, pdperarray=pdperarray)
        if minimum and maximum > minimum * 1.01:
            warnings.append(
                f"所选磁盘容量不一致：最小 {fmt_size(minimum)}，最大 {fmt_size(maximum)}。")
        size_text = self.size_var.get().strip()
        if size_text:
            try:
                requested_mb = float(size_text)
                if requested_mb <= 0:
                    errors.append("VD 容量必须大于 0 MB。")
                elif usable and requested_mb * 1000 * 1000 > usable:
                    errors.append(
                        f"请求容量 {requested_mb:g} MB 超过预计可用容量 {fmt_size(usable)}。")
            except ValueError:
                errors.append("VD 容量必须是数字，单位为 MB。")
        name = self.name_var.get().strip()
        if name and re.search(r"[\s\"']", name):
            errors.append("VD 名称不能包含空格或引号。")
        elif len(name) > 15:
            warnings.append("VD 名称超过 15 个字符，部分控制器可能拒绝或截断。")
        self.capacity_var.set(
            f"已选 {len(selected)} 块 · 原始总容量 "
            f"{fmt_size(sum(parse_size_bytes(drive[2]) for drive in selected))}"
            f" · 预计可用约 {fmt_size(usable) if usable else '-'}")
        return errors, warnings

    def build_args(self):
        if not self.drives:
            return None, "没有可用物理盘。"
        sel = self.selected_drives()
        if not sel:
            return None, "请至少勾选一块物理盘。"
        errors, _warnings = self.validate_selection(sel)
        if errors:
            return None, " ".join(errors)
        drives = ",".join(f"{d[0]}:{d[1]}" for d in sel)
        raid_name = self.raid_var.get()
        raid = raid_name.lower().replace("raid", "r")
        args = [f"/c{self.ctrl}", "add", "vd", raid, f"drives={drives}"]
        pdperarray = self.pdperarray_var.get().strip()
        if raid_name in ("RAID10", "RAID50", "RAID60") and pdperarray:
            args.append(f"pdperarray={pdperarray}")
        name = self.name_var.get().strip()
        size = self.size_var.get().strip()
        strip = self.strip_var.get().strip()
        if name:
            args.append(f"name={name}")
        if size:
            args.append(f"size={size}")
        if strip:
            args.append(f"strip={strip}")
        wp = self.wp_var.get()
        if wp.startswith("WB"):
            args.append("wb")
        elif wp.startswith("WT"):
            args.append("wt")
        rp = self.rp_var.get()
        if rp.startswith("RA"):
            args.append("ra")
        elif rp.startswith("NORA"):
            args.append("nora")
        iop = self.io_var.get()
        if iop.startswith("Direct"):
            args.append("direct")
        elif iop.startswith("Cached"):
            args.append("cached")
        pdc = self.pdc_var.get()
        if pdc == "启用":
            args.append("pdcache=on")
        elif pdc == "禁用":
            args.append("pdcache=off")
        if self.cbb_var.get():
            args.append("cachedbadbbu")
        if self.noinit_var.get():
            args.append("noinit")
        return args, None

    def update_preview(self):
        selected = self.selected_drives()
        errors, warnings = self.validate_selection(selected)
        args, err = self.build_args()
        self.preview_var.set(("storcli64 " + " ".join(args)) if args else "")
        messages = errors or ([err] if err and err not in errors else [])
        if messages:
            self.validation_var.set("无法创建: " + " ".join(messages))
            self.validation_lbl.config(foreground=DANGER_COLOR)
        elif warnings:
            self.validation_var.set("注意: " + " ".join(warnings))
            self.validation_lbl.config(foreground=WARNING_COLOR)
        else:
            self.validation_var.set("配置检查通过")
            self.validation_lbl.config(foreground=GOOD_COLOR)

    def submit(self):
        args, err = self.build_args()
        if err:
            messagebox.showinfo("创建虚拟驱动器", err, parent=self)
            return
        cmd = "storcli64 " + " ".join(args)
        if not messagebox.askyesno("创建虚拟驱动器",
                                   f"将执行:\n\n{cmd}\n\n确认创建虚拟驱动器?", parent=self):
            return
        set_widget_enabled(self.submit_btn, False)
        started = self.app.run_exclusive_cmd(
            args, self.on_done, "创建虚拟驱动器",
            timeout=DEFAULT_TIMEOUT, ctrl=self.ctrl)
        if not started and self.winfo_exists():
            set_widget_enabled(self.submit_btn, True)

    def on_done(self, res):
        ok = self.app.report_action("创建虚拟驱动器", res)
        if ok:
            self.app.refresh_after_mutation(self.ctrl)
            if self.winfo_exists():
                self.destroy()
        elif self.winfo_exists():
            set_widget_enabled(self.submit_btn, True)



class ModifyDriveGroupDialog(tk.Toplevel):
    """MSM-style Modify Drive Group: RAID migration, adding drives and capacity expansion."""

    RAID_ORDER = ("RAID0", "RAID1", "RAID5", "RAID6", "RAID10", "RAID50", "RAID60")

    def __init__(self, app, ctrl, vd_index, row, drives, current_dg, expansion=None):
        super().__init__(app.root)
        self.app = app
        self.ctrl = ctrl
        self.vd_index = vd_index
        self.row = row
        self.drives = drives
        self.current_dg = str(current_dg).strip()
        self.expansion = expansion or {}
        self.title(f"修改磁盘组 - 控制器 {ctrl} / VD {vd_index}")
        self.geometry("780x760")
        self.minsize(700, 620)
        self.transient(app.root)

        self.current_raid = self.normalize_raid(row.get("TYPE", ""))
        self.current_members = [
            drive for drive in drives
            if str(self.drive_value(drive, "DG", "")).strip() == self.current_dg
            and not is_ugood(self.drive_value(drive, "State", ""))
        ]
        self.addable_drives = [
            drive for drive in drives
            if is_ugood(self.drive_value(drive, "State", ""))
        ]
        current_text = fmt_cell(row.get("Size")) or "-"
        current_bytes = parse_size_bytes(current_text)
        self.current_mb = current_bytes / 1_000_000 if current_bytes else 0
        self.no_array_max = parse_size_bytes(self.expansion.get("NoArrExp", ""))
        self.with_array_max = parse_size_bytes(self.expansion.get("WithArrExp", ""))

        top = ttk.Frame(self)
        top.pack(fill="x", padx=12, pady=(12, 6))
        ttk.Label(
            top,
            text=f"控制器 {ctrl} · 磁盘组 {self.current_dg or '-'} · "
                 f"VD {vd_index} · {self.current_raid or '-'}",
            font=(UI_FONT[0], UI_FONT[1] + 2, "bold")).pack(anchor="w")
        ttk.Label(
            top, text=f"当前容量: {current_text} · 当前成员盘: "
                      f"{len(self.current_members)} 块",
            font=UI_FONT).pack(anchor="w", pady=(4, 0))

        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill="both", expand=True, padx=10, pady=6)
        self.migration_page = ttk.Frame(self.tabs)
        self.capacity_page = ttk.Frame(self.tabs)
        self.tabs.add(self.migration_page, text="  RAID / 添加磁盘  ")
        self.tabs.add(self.capacity_page, text="  仅扩容容量  ")

        self.build_migration_page()
        self.build_capacity_page()

        bar = ttk.Frame(self)
        bar.pack(fill="x", padx=12, pady=(0, 12))
        ttk.Button(bar, text="关闭", command=self.destroy).pack(side="right")
        self.update_migration()
        self.update_expansion()

    @staticmethod
    def normalize_raid(value):
        text = str(value).strip().upper().replace(" ", "")
        return text if text.startswith("RAID") else f"RAID{text}"

    @staticmethod
    def drive_value(drive, key, default=""):
        for source, value in drive.items():
            if str(source).strip().casefold() == str(key).casefold():
                return value
        return default

    @classmethod
    def drive_address(cls, drive):
        addr = extract_drive_address(drive)
        if addr:
            return addr
        eid = str(cls.drive_value(drive, "EID", "")).strip()
        slot = str(cls.drive_value(drive, "SLT", cls.drive_value(drive, "Slot", ""))).strip()
        return eid, slot

    @classmethod
    def drive_label(cls, drive):
        eid, slot = cls.drive_address(drive)
        return (
            f"{eid}:{slot}  {cls.drive_value(drive, 'Size', '-')}  "
            f"{cls.drive_value(drive, 'Model', '-')}"
        )

    @staticmethod
    def allowed_raids(count):
        return allowed_raids_for_count(count)

    @staticmethod
    def recommended_raid(allowed):
        for raid in ("RAID6", "RAID10", "RAID5", "RAID1", "RAID50", "RAID60", "RAID0"):
            if raid in allowed:
                return raid
        return allowed[0] if allowed else ""

    @staticmethod
    def estimate_usable(raid, sizes):
        return estimate_raid_usable_bytes(raid, sizes)

    def build_migration_page(self):
        page = self.migration_page
        current = ttk.LabelFrame(page, text="当前磁盘组成员")
        current.pack(fill="x", padx=6, pady=(6, 3))
        member_text = (
            "  ".join(self.drive_label(drive) for drive in self.current_members)
            if self.current_members else "(无法读取当前磁盘组成员)"
        )
        ttk.Label(
            current, text=member_text, wraplength=700,
            justify="left").pack(fill="x", padx=8, pady=6)

        form = ttk.LabelFrame(page, text="修改目标")
        form.pack(fill="both", expand=True, padx=6, pady=3)
        row_frame = ttk.Frame(form)
        row_frame.pack(fill="x", padx=8, pady=(8, 3))
        ttk.Label(row_frame, text="目标 RAID:").pack(side="left")
        self.raid_var = tk.StringVar(value=self.current_raid)
        self.raid_combo = ttk.Combobox(
            row_frame, textvariable=self.raid_var, state="readonly", width=12)
        self.raid_combo.pack(side="left", padx=8)
        self.migration_summary_var = tk.StringVar()
        ttk.Label(row_frame, textvariable=self.migration_summary_var).pack(
            side="left", padx=8)

        ttk.Label(
            form, text="添加未配置(Good)物理盘:",
            font=UI_FONT).pack(anchor="w", padx=8, pady=(7, 2))
        list_frame = ttk.Frame(form)
        list_frame.pack(fill="both", expand=True, padx=8, pady=2)
        self.add_canvas = tk.Canvas(
            list_frame, height=125, highlightthickness=0, background=CONTENT_BG)
        add_vsb = ttk.Scrollbar(
            list_frame, orient="vertical", command=self.add_canvas.yview)
        self.add_inner = ttk.Frame(self.add_canvas)
        add_window = self.add_canvas.create_window(
            (0, 0), window=self.add_inner, anchor="nw")
        self.add_inner.bind(
            "<Configure>",
            lambda _event: self.add_canvas.configure(
                scrollregion=self.add_canvas.bbox("all")))
        self.add_canvas.bind(
            "<Configure>",
            lambda event: self.add_canvas.itemconfig(add_window, width=event.width))
        self.add_canvas.configure(yscrollcommand=add_vsb.set)
        self.add_canvas.pack(side="left", fill="both", expand=True)
        add_vsb.pack(side="right", fill="y")
        self.add_vars = []
        if self.addable_drives:
            for drive in self.addable_drives:
                var = tk.BooleanVar(value=False)
                self.add_vars.append(var)
                ttk.Checkbutton(
                    self.add_inner, text=self.drive_label(drive),
                    variable=var, command=self.update_migration).pack(
                        anchor="w", padx=4, pady=1)
        else:
            ttk.Label(
                self.add_inner, text="(没有可添加的未配置 Good 磁盘)"
            ).pack(anchor="w", padx=4, pady=6)
        self.add_canvas.bind(
            "<MouseWheel>",
            lambda event: self.add_canvas.yview_scroll(
                int(-event.delta / 120), "units"))
        self.add_inner.bind(
            "<MouseWheel>",
            lambda event: self.add_canvas.yview_scroll(
                int(-event.delta / 120), "units"))

        self.migration_preview_var = tk.StringVar()
        ttk.Label(
            form, textvariable=self.migration_preview_var, font=MONO_FONT,
            foreground="#1565c0", wraplength=700, justify="left").pack(
                fill="x", padx=8, pady=(6, 3))
        self.migration_validation_var = tk.StringVar()
        self.migration_validation_lbl = ttk.Label(
            form, textvariable=self.migration_validation_var,
            wraplength=700, justify="left")
        self.migration_validation_lbl.pack(fill="x", padx=8)
        ttk.Label(
            form,
            text=("RAID 迁移和添加磁盘会触发长时间后台迁移，期间不要断电或拔盘。"
                  "请先完成备份，并在维护窗口执行。"),
            foreground=DANGER_COLOR, wraplength=700, justify="left").pack(
                fill="x", padx=8, pady=(6, 3))
        ttk.Button(
            form, text="执行 RAID / 添加磁盘",
            command=self.submit_migration).pack(anchor="e", padx=8, pady=(4, 8))
        self.raid_var.trace_add("write", lambda *_: self.update_migration())

    def build_capacity_page(self):
        page = self.capacity_page
        info = ttk.LabelFrame(page, text="可扩容信息")
        info.pack(fill="x", padx=6, pady=(6, 3))
        no_text = fmt_size(self.no_array_max) if self.no_array_max else "未知/不可用"
        with_text = fmt_size(self.with_array_max) if self.with_array_max else "未知/不可用"
        ttk.Label(info, text=f"不扩展阵列最大容量: {no_text}").pack(
            anchor="w", padx=8, pady=(5, 1))
        ttk.Label(info, text=f"允许扩展阵列时最大容量: {with_text}").pack(
            anchor="w", padx=8, pady=(1, 5))

        form = ttk.LabelFrame(page, text="扩容参数")
        form.pack(fill="x", padx=6, pady=3)
        row_frame = ttk.Frame(form)
        row_frame.pack(fill="x", padx=8, pady=(8, 4))
        ttk.Label(row_frame, text="目标总容量 (MB):").pack(side="left")
        self.size_var = tk.StringVar()
        ttk.Entry(row_frame, textvariable=self.size_var, width=18).pack(
            side="left", padx=8)
        ttk.Label(row_frame, text="输入扩容后的 VD 总容量").pack(side="left")
        self.expand_array_var = tk.BooleanVar(
            value=bool(self.with_array_max > self.no_array_max))
        ttk.Checkbutton(
            form, text="允许扩展阵列 (expandarray)",
            variable=self.expand_array_var).pack(anchor="w", padx=8, pady=(2, 8))
        self.expansion_preview_var = tk.StringVar()
        ttk.Label(
            page, textvariable=self.expansion_preview_var, font=MONO_FONT,
            foreground="#1565c0", wraplength=700, justify="left").pack(
                fill="x", padx=12, pady=(8, 4))
        self.expansion_validation_var = tk.StringVar()
        self.expansion_validation_lbl = ttk.Label(
            page, textvariable=self.expansion_validation_var,
            wraplength=700, justify="left")
        self.expansion_validation_lbl.pack(fill="x", padx=12)
        ttk.Button(
            page, text="仅扩容容量",
            command=self.submit_expansion).pack(anchor="e", padx=12, pady=12)
        self.size_var.trace_add("write", lambda *_: self.update_expansion())
        self.expand_array_var.trace_add("write", lambda *_: self.update_expansion())

    def selected_additions(self):
        return [
            drive for drive, var in zip(self.addable_drives, self.add_vars)
            if var.get()
        ]

    def update_migration(self):
        additions = self.selected_additions()
        total_count = len(self.current_members) + len(additions)
        allowed = self.allowed_raids(total_count)
        current_value = self.raid_var.get()
        if current_value not in allowed:
            if self.current_raid in allowed:
                current_value = self.current_raid
            else:
                current_value = self.recommended_raid(allowed)
            self.raid_var.set(current_value)
        self.raid_combo.configure(values=allowed)
        sizes = [
            parse_size_bytes(self.drive_value(drive, "Size", ""))
            for drive in self.current_members + additions
        ]
        usable = self.estimate_usable(current_value, sizes)
        self.migration_summary_var.set(
            f"迁移后成员盘 {total_count} 块 · 预计可用 {fmt_size(usable) if usable else '-'}")
        args, error = self.migration_args()
        self.migration_preview_var.set(
            "storcli64 " + " ".join(args) if args else "")
        if error:
            self.migration_validation_var.set("无法开始: " + error)
            self.migration_validation_lbl.config(foreground=DANGER_COLOR)
        else:
            self.migration_validation_var.set("参数检查通过")
            self.migration_validation_lbl.config(foreground="#0a7d32")

    def migration_args(self):
        if not self.current_members:
            return None, "无法读取当前磁盘组成员，不能执行 RAID 迁移。"
        state = str(self.row.get("State", "")).lower()
        if state and not any(word in state for word in ("optl", "optimal", "opt")):
            return None, "仅建议对 Optimal/Optl 状态的虚拟盘执行迁移。"
        additions = self.selected_additions()
        total_count = len(self.current_members) + len(additions)
        allowed = self.allowed_raids(total_count)
        desired = self.raid_var.get()
        if desired not in allowed:
            return None, f"{desired or '当前 RAID'} 不适用于 {total_count} 块成员盘。"
        if desired == self.current_raid and not additions:
            return None, "RAID 级别和成员盘数量均未改变。"
        args = [
            f"/c{self.ctrl}/v{self.vd_index}", "start", "migrate",
            f"type={desired.lower()}",
        ]
        if additions:
            drives = ",".join(
                f"{eid}:{slot}" for eid, slot in
                (self.drive_address(drive) for drive in additions))
            args.extend(["option=add", f"drives={drives}"])
        return args, None

    def submit_migration(self):
        args, error = self.migration_args()
        if error:
            messagebox.showinfo("修改磁盘组", error, parent=self)
            return
        command = "storcli64 " + " ".join(args)
        if not messagebox.askyesno(
                "修改磁盘组",
                "该操作会启动 RAID 迁移/成员盘变更，可能持续数小时。\n"
                "操作期间不要断电、重启或拔盘。\n\n"
                f"将执行:\n{command}\n\n确认开始?",
                icon="warning", parent=self):
            return
        if not messagebox.askyesno(
                "修改磁盘组", "最后确认: 启动磁盘组迁移?", icon="warning",
                parent=self):
            return
        if self.app.run_vd_migration(args, self.ctrl):
            self.destroy()

    def expansion_args(self):
        try:
            target_mb = float(self.size_var.get().strip())
        except ValueError:
            return None, "请输入数字形式的目标总容量，单位为 MB。"
        if target_mb <= 0:
            return None, "目标容量必须大于 0 MB。"
        target_bytes = int(target_mb * 1_000_000)
        if self.current_mb and target_mb <= self.current_mb:
            return None, "目标容量必须大于当前 VD 容量。"
        limit = self.with_array_max if self.expand_array_var.get() else self.no_array_max
        if limit and target_bytes > limit:
            mode = "允许扩展阵列" if self.expand_array_var.get() else "不扩展阵列"
            return None, f"目标容量超过{mode}时报告的最大容量 {fmt_size(limit)}。"
        state = str(self.row.get("State", "")).lower()
        if state and not any(word in state for word in ("optl", "optimal", "opt")):
            return None, "仅建议对 Optimal/Optl 状态的虚拟盘执行扩容。"
        size_arg = f"{target_mb:.6f}".rstrip("0").rstrip(".")
        args = [f"/c{self.ctrl}/v{self.vd_index}", "expand", f"size={size_arg}"]
        if self.expand_array_var.get():
            args.append("expandarray")
        return args, None

    def update_expansion(self):
        args, error = self.expansion_args()
        self.expansion_preview_var.set(
            "storcli64 " + " ".join(args) if args else "")
        if error:
            self.expansion_validation_var.set("无法开始: " + error)
            self.expansion_validation_lbl.config(foreground=DANGER_COLOR)
        else:
            self.expansion_validation_var.set("参数检查通过")
            self.expansion_validation_lbl.config(foreground="#0a7d32")

    def submit_expansion(self):
        args, error = self.expansion_args()
        if error:
            messagebox.showinfo("扩容容量", error, parent=self)
            return
        command = "storcli64 " + " ".join(args)
        if not messagebox.askyesno(
                "扩容容量",
                "扩容可能触发长时间 OCE，操作期间不要断电或拔盘。\n\n"
                f"将执行:\n{command}\n\n确认开始?",
                icon="warning", parent=self):
            return
        if not messagebox.askyesno(
                "扩容容量",
                f"最后确认: 将 VD {self.vd_index} 扩容到 "
                f"{self.size_var.get().strip()} MB?",
                icon="warning", parent=self):
            return
        if self.app.run_vd_expand(args, self.ctrl):
            self.destroy()



class BackgroundOperationsDialog(tk.Toplevel):
    """Detailed MSM-style view of current virtual-drive and physical-drive work."""

    def __init__(self, owner, ctrl):
        super().__init__(owner.app.root)
        self.owner = owner
        self.ctrl = ctrl
        self.title(f"后台操作详情 - 控制器 {ctrl}")
        self.geometry("900x500")
        self.minsize(720, 380)
        self.transient(owner.app.root)
        self.protocol("WM_DELETE_WINDOW", self.close)

        top = ttk.Frame(self)
        top.pack(fill="x", padx=12, pady=(12, 6))
        self.summary_var = tk.StringVar(value="正在读取后台操作...")
        ttk.Label(
            top, textvariable=self.summary_var,
            font=(UI_FONT[0], UI_FONT[1] + 1, "bold")).pack(side="left")
        ttk.Button(
            top, text="立即刷新",
            command=lambda: owner.refresh_background(
                manual=True, details=self)).pack(side="right")

        table = ttk.Frame(self)
        table.pack(fill="both", expand=True, padx=12, pady=6)
        columns = ("kind", "target", "operation", "progress", "status", "eta")
        self.tree = ttk.Treeview(
            table, columns=columns, show="headings", selectmode="browse")
        vsb = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        hsb = ttk.Scrollbar(table, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        table.rowconfigure(0, weight=1)
        table.columnconfigure(0, weight=1)
        headings = {
            "kind": ("类别", 90),
            "target": ("目标", 180),
            "operation": ("操作", 170),
            "progress": ("进度", 80),
            "status": ("状态", 110),
            "eta": ("预计剩余", 140),
        }
        for column, (text, width) in headings.items():
            self.tree.heading(column, text=text)
            self.tree.column(column, width=width, minwidth=70, anchor="w")
        self.tree.bind("<<TreeviewSelect>>", self.on_select)

        self.detail_var = tk.StringVar(
            value="选择一项操作可查看 RAID、容量、型号和原始状态等详细信息。")
        ttk.Label(
            self, textvariable=self.detail_var, foreground="#555",
            wraplength=850, justify="left").pack(
                fill="x", padx=12, pady=(2, 4))
        self.note_var = tk.StringVar(value="进度每 10 秒自动刷新。")
        ttk.Label(
            self, textvariable=self.note_var,
            foreground="#666").pack(anchor="w", padx=12)

        bottom = ttk.Frame(self)
        bottom.pack(fill="x", padx=12, pady=12)
        ttk.Label(
            bottom, text="数据来源: storcli64 /cx show all J",
            foreground="#777").pack(side="left")
        ttk.Button(
            bottom, text="关闭", command=self.close).pack(side="right")
        self.entries = []

    def update_snapshot(self, entries, updated="", error=""):
        if not self.winfo_exists():
            return
        selected = self.tree.selection()
        selected_key = selected[0] if selected else ""
        self.entries = list(entries or [])
        self.tree.delete(*self.tree.get_children())
        vd_count = 0
        pd_count = 0
        for entry in self.entries:
            kind_text = "虚拟盘" if entry["kind"] == "vd" else "物理盘"
            if entry["kind"] == "vd":
                vd_count += 1
            else:
                pd_count += 1
            progress = (
                f"{entry['progress']:g}%"
                if entry.get("progress") is not None else "--")
            self.tree.insert(
                "", "end", iid=entry["key"],
                values=(kind_text, entry["target"], entry["operation"],
                        progress, entry["status"], entry.get("eta") or "--"))
        self.summary_var.set(
            f"控制器 {self.ctrl} · 虚拟盘 {vd_count} 项 · 物理盘 {pd_count} 项")
        if error:
            self.note_var.set(f"{error} · 上次更新: {updated or '--'}")
        elif updated:
            self.note_var.set(
                f"上次更新: {updated} · 每 10 秒自动刷新 · 共 {len(self.entries)} 项")
        else:
            self.note_var.set("进度每 10 秒自动刷新。")
        if selected_key and self.tree.exists(selected_key):
            self.tree.selection_set(selected_key)
            self.tree.focus(selected_key)
        elif self.entries:
            first = self.entries[0]["key"]
            self.tree.selection_set(first)
            self.tree.focus(first)
        else:
            self.detail_var.set("当前没有正在进行的虚拟盘或物理盘后台操作。")

    def on_select(self, _event=None):
        selected = self.tree.selection()
        if not selected:
            return
        key = selected[0]
        entry = next((item for item in self.entries if item["key"] == key), None)
        if not entry:
            return
        parts = [
            f"{entry['target']} · {entry['operation']}",
            f"进度: {entry['progress']:g}%" if entry.get("progress") is not None
            else "进度: 暂未提供",
            f"状态: {entry['status']}",
        ]
        if entry.get("eta"):
            parts.append(f"预计剩余: {entry['eta']}")
        if entry.get("detail"):
            parts.append(entry["detail"])
        self.detail_var.set(" · ".join(parts))

    def set_busy(self, text):
        if self.winfo_exists():
            self.note_var.set(text)

    def close(self):
        if self.owner.bg_details_window is self:
            self.owner.bg_details_window = None
        self.destroy()



class BatterySummaryWindow(tk.Toplevel):
    """MSM-style summary card for BBU or CacheVault information."""

    def __init__(self, app, ctrl, data, res, command):
        super().__init__(app.root)
        self.app = app
        self.ctrl = ctrl
        self.data = data
        self.res = res
        self.command = command
        self.advanced_window = None
        self.title(f"{data['kind']} 简略信息 - 控制器 {ctrl}")
        self.geometry("700x390")
        self.minsize(620, 360)
        self.transient(app.root)
        self.protocol("WM_DELETE_WINDOW", self.close)

        top = ttk.Frame(self)
        top.pack(fill="x", padx=14, pady=(12, 6))
        ttk.Label(
            top, text=f"{data['kind']} 简略信息",
            font=(UI_FONT[0], UI_FONT[1] + 4, "bold")).pack(anchor="w")
        ttk.Label(
            top, text=f"控制器 {ctrl} · 只读摘要",
            foreground="#666").pack(anchor="w", pady=(3, 0))

        card = tk.Frame(
            self, background=CONTENT_BG, highlightthickness=1,
            highlightbackground="#c8c8c8")
        card.pack(fill="both", expand=True, padx=14, pady=6)
        card.columnconfigure(1, weight=1)
        self.summary_labels = {}
        for row, (label, value) in enumerate(data["summary"]):
            tk.Label(
                card, text=label, background=CONTENT_BG,
                foreground="#555", anchor="w", width=16,
                font=UI_FONT).grid(
                    row=row, column=0, sticky="nw", padx=(14, 8), pady=7)
            shown = battery_property_value(value)
            value_label = tk.Label(
                card, text=shown, background=CONTENT_BG,
                foreground=TEXT_FG, anchor="w", justify="left",
                wraplength=470, font=UI_FONT)
            value_label.grid(
                row=row, column=1, sticky="ew", padx=(0, 14), pady=7)
            if label == "状态":
                tag = tag_for_state(str(value))
                value_label.configure(
                    foreground={"green": "#0a7d32", "orange": "#b26a00",
                                "red": DANGER_COLOR}.get(tag, TEXT_FG))
            self.summary_labels[label] = value_label

        actions = ttk.Frame(self)
        actions.pack(fill="x", padx=14, pady=(4, 12))
        self.advanced_btn = tk.Button(
            actions, text="高级属性...", command=self.open_advanced,
            relief="flat", borderwidth=0, background=WINDOW_BG,
            foreground="#1565c0", activebackground=HOVER_BG,
            activeforeground="#1565c0", cursor="hand2",
            font=(UI_FONT[0], UI_FONT[1], "underline"))
        self.advanced_btn.pack(side="left")
        ttk.Button(
            actions, text="原始输出...", command=self.show_raw
        ).pack(side="right")
        ttk.Button(
            actions, text="关闭", command=self.close
        ).pack(side="right", padx=(0, 6))
        ttk.Button(
            actions, text="刷新", command=self.refresh
        ).pack(side="right", padx=(0, 12))

    def open_advanced(self):
        window = self.advanced_window
        try:
            if window is not None and window.winfo_exists():
                window.lift()
                window.focus_force()
                return
        except tk.TclError:
            self.advanced_window = None
        window = BatteryAdvancedWindow(
            self.app, self.ctrl, self.data, self.res, self.command, self)
        self.advanced_window = window
        window.lift()

    def show_raw(self):
        show_result_window(
            self.app, f"{self.data['kind']} 原始输出",
            self.res, self.command)

    def refresh(self):
        self.app.op_bbu()

    def close(self):
        if self.advanced_window is not None:
            try:
                self.advanced_window.close()
            except tk.TclError:
                pass
            self.advanced_window = None
        if self.app.bbu_summary_window is self:
            self.app.bbu_summary_window = None
        self.destroy()



class BatteryAdvancedWindow(tk.Toplevel):
    """Grouped read-only BBU/CacheVault properties inspired by MSM."""

    def __init__(self, app, ctrl, data, res, command, summary=None):
        super().__init__(app.root)
        self.app = app
        self.ctrl = ctrl
        self.data = data
        self.res = res
        self.command = command
        self.summary = summary
        self.trees = []
        self.title(f"{data['kind']} 高级属性 - 控制器 {ctrl}")
        self.geometry("900x620")
        self.minsize(720, 480)
        self.transient(app.root)
        self.protocol("WM_DELETE_WINDOW", self.close)

        top = ttk.Frame(self)
        top.pack(fill="x", padx=14, pady=(12, 4))
        ttk.Label(
            top, text="高级属性",
            font=(UI_FONT[0], UI_FONT[1] + 4, "bold")).pack(anchor="w")
        ttk.Label(
            top, text=f"{data['kind']} · 控制器 {ctrl} · 属性仅供查看",
            foreground="#666").pack(anchor="w", pady=(3, 0))

        notebook = ttk.Notebook(self)
        notebook.pack(fill="both", expand=True, padx=14, pady=6)
        for title, pairs in data["sections"]:
            page = ttk.Frame(notebook)
            notebook.add(page, text=f"  {title}  ")
            wrap = ttk.Frame(page)
            wrap.pack(fill="both", expand=True, padx=6, pady=6)
            tree = ttk.Treeview(
                wrap, show="headings",
                columns=("property", "value"), selectmode="browse")
            vsb = ttk.Scrollbar(wrap, orient="vertical", command=tree.yview)
            hsb = ttk.Scrollbar(wrap, orient="horizontal", command=tree.xview)
            tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
            tree.grid(row=0, column=0, sticky="nsew")
            vsb.grid(row=0, column=1, sticky="ns")
            hsb.grid(row=1, column=0, sticky="ew")
            wrap.rowconfigure(0, weight=1)
            wrap.columnconfigure(0, weight=1)
            tree.heading("property", text="属性")
            tree.heading("value", text="值")
            tree.column("property", width=280, anchor="w", stretch=False)
            tree.column("value", width=540, anchor="w")
            tree.tag_configure("green", foreground=GOOD_COLOR)
            tree.tag_configure("orange", foreground=WARNING_COLOR)
            tree.tag_configure("red", foreground=DANGER_COLOR)
            self.trees.append(tree)
            for prop, value in pairs:
                tag = tag_for_state(str(value))
                tree.insert(
                    "", "end",
                    values=(battery_property_label(prop),
                            battery_property_value(value)),
                    tags=(tag,) if tag else ())

        ttk.Label(
            self,
            text=("学习设置由控制器固件管理，本窗口为只读。"
                  "如需修改学习周期或模式，请使用支持写入的 MSM 或 StorCLI 命令。"),
            foreground="#666", wraplength=850, justify="left").pack(
                fill="x", padx=14, pady=(2, 4))

        actions = ttk.Frame(self)
        actions.pack(fill="x", padx=14, pady=(4, 12))
        ttk.Button(
            actions, text="原始输出...", command=self.show_raw
        ).pack(side="left")
        ttk.Button(
            actions, text="关闭", command=self.close
        ).pack(side="right")

    def show_raw(self):
        show_result_window(
            self.app, f"{self.data['kind']} 原始输出",
            self.res, self.command)

    def close(self):
        if self.summary is not None and self.summary.advanced_window is self:
            self.summary.advanced_window = None
        self.destroy()



class CtrlFwDialog(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app.root)
        self.app = app
        self.ctrl = app.current_ctrl
        self.title(f"控制器固件更新 - 控制器 {self.ctrl}")
        self.geometry("640x360")
        self.transient(app.root)
        model = ""
        for cid, m in app.controllers:
            if cid == self.ctrl:
                model = m
        ttk.Label(self, text=f"目标控制器: 控制器 {self.ctrl}    {model}\n"
                             "请务必确认固件文件与该型号匹配, 刷错固件可能变砖!",
                  foreground=DANGER_COLOR, font=UI_FONT, justify="left").pack(fill="x", padx=10, pady=(10, 4))
        row1 = ttk.Frame(self)
        row1.pack(fill="x", padx=10, pady=4)
        ttk.Label(row1, text="固件文件:").pack(side="left")
        self.file_var = tk.StringVar()
        ttk.Entry(row1, textvariable=self.file_var, font=MONO_FONT).pack(side="left", fill="x", expand=True, padx=6)
        ttk.Button(row1, text="浏览...", command=self.browse).pack(side="left")
        opts = ttk.Frame(self)
        opts.pack(fill="x", padx=10, pady=4)
        self.nosig_var = tk.BooleanVar(value=False)
        self.reset_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(opts, text="跳过签名校验 (nosigchk)", variable=self.nosig_var).pack(anchor="w")
        ttk.Checkbutton(opts, text="刷完立即重启控制器 (ResetNow)", variable=self.reset_var).pack(anchor="w")
        self.preview_var = tk.StringVar(value="")
        ttk.Label(self, textvariable=self.preview_var, font=MONO_FONT, foreground=LINK_COLOR,
                  wraplength=600, justify="left").pack(fill="x", padx=10, pady=(6, 2))
        self.path_warn_var = tk.StringVar(value="")
        ttk.Label(self, textvariable=self.path_warn_var, font=UI_FONT, foreground=WARNING_COLOR,
                  wraplength=600, justify="left").pack(fill="x", padx=10, pady=(0, 4))
        for var in (self.file_var, self.nosig_var, self.reset_var):
            var.trace_add("write", lambda *_: self.update_preview())
        bar = ttk.Frame(self)
        bar.pack(fill="x", padx=10, pady=8)
        self.submit_btn = ttk.Button(bar, text="开始更新", command=self.submit)
        self.submit_btn.pack(side="right")
        ttk.Button(bar, text="取消", command=self.destroy).pack(side="right", padx=8)

    def browse(self):
        path = filedialog.askopenfilename(
            parent=self, title="选择控制器固件文件",
            filetypes=[("固件文件", "*.rom *.bin *.zip *.fw *.img"), ("所有文件", "*.*")])
        if path:
            self.file_var.set(path)

    def build_args(self):
        path = self.file_var.get().strip()
        if not path or not os.path.isfile(path):
            return None, "请先选择有效的固件文件。"
        args = [f"/c{self.ctrl}", "download", f"file={path}"]
        if self.nosig_var.get():
            args.append("nosigchk")
        if self.reset_var.get():
            args.append("ResetNow")
        return args, None

    def update_preview(self):
        args, _err = self.build_args()
        self.preview_var.set(("storcli64 " + " ".join(args)) if args else "")
        self.path_warn_var.set(firmware_path_warning(self.file_var.get()))

    def submit(self):
        args, err = self.build_args()
        if err:
            messagebox.showinfo("控制器固件更新", err, parent=self)
            return
        if not messagebox.askyesno(
                "控制器固件更新",
                "警告: 刷固件是高风险操作, 刷写过程中断电或使用错误固件可能使卡变砖!\n\n"
                f"将执行:\nstorcli64 {' '.join(args)}\n\n确认继续?",
                icon="warning", parent=self):
            return
        if not messagebox.askyesno("控制器固件更新", "最后确认: 开始刷写控制器固件?",
                                   icon="warning", parent=self):
            return
        reset_now = self.reset_var.get()
        set_widget_enabled(self.submit_btn, False)
        started = self.app.run_exclusive_cmd(
            args, lambda res: self.on_done(res, reset_now), "控制器固件更新",
            timeout=900, ctrl=self.ctrl)
        if not started and self.winfo_exists():
            set_widget_enabled(self.submit_btn, True)

    def on_done(self, res, reset_now):
        ok = self.app.report_action("控制器固件更新", res)
        parent = self if self.winfo_exists() else self.app.root
        if ok and not reset_now:
            messagebox.showinfo("控制器固件更新",
                                "固件刷写成功。新固件将在控制器重启后生效(重启主机即可)。",
                                parent=parent)
        if ok:
            self.app.refresh_after_mutation(self.ctrl)
            if self.winfo_exists():
                self.destroy()
        elif self.winfo_exists():
            set_widget_enabled(self.submit_btn, True)



class PdFwDialog(tk.Toplevel):
    MODES = ["", "5", "7"]

    def __init__(self, app, drives, ctrl):
        super().__init__(app.root)
        self.app = app
        self.drives = drives
        self.ctrl = ctrl
        self.title(f"物理盘固件更新 - 控制器 {ctrl}")
        self.geometry("660x560")
        self.transient(app.root)
        ttk.Label(self, text="请确认固件文件与目标盘型号匹配; 更新期间不要断电或拔盘, 多块盘将逐块顺序更新。",
                  foreground="#c62828", font=UI_FONT, justify="left",
                  wraplength=620).pack(fill="x", padx=10, pady=(10, 4))
        row1 = ttk.Frame(self)
        row1.pack(fill="x", padx=10, pady=4)
        ttk.Label(row1, text="固件文件:").pack(side="left")
        self.file_var = tk.StringVar()
        ttk.Entry(row1, textvariable=self.file_var, font=MONO_FONT).pack(side="left", fill="x", expand=True, padx=6)
        ttk.Button(row1, text="浏览...", command=self.browse).pack(side="left")
        row2 = ttk.Frame(self)
        row2.pack(fill="x", padx=10, pady=2)
        ttk.Label(row2, text="模式:").pack(side="left")
        self.mode_var = tk.StringVar(value="")
        ttk.Combobox(row2, textvariable=self.mode_var, values=self.MODES, width=6).pack(side="left", padx=4)
        ttk.Label(row2, text="留空为默认, 5/7 为指定下载模式", font=UI_FONT).pack(side="left")
        sel_hdr = ttk.Frame(self)
        sel_hdr.pack(fill="x", padx=10, pady=(8, 2))
        ttk.Label(sel_hdr, text="目标物理盘, 勾选要更新的盘:").pack(side="left")
        ttk.Button(sel_hdr, text="全选", command=self.select_all, width=6).pack(side="left", padx=(8, 2))
        ttk.Button(sel_hdr, text="清空", command=self.select_none, width=6).pack(side="left")
        box_frame = ttk.Frame(self)
        box_frame.pack(fill="both", expand=True, padx=10)
        self.canvas = tk.Canvas(
            box_frame, highlightthickness=0, background=CONTENT_BG)
        vsb = ttk.Scrollbar(box_frame, orient="vertical", command=self.canvas.yview)
        self.inner = ttk.Frame(self.canvas)
        self._win_id = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>",
                        lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>",
                         lambda e: self.canvas.itemconfig(self._win_id, width=e.width))
        self.canvas.configure(yscrollcommand=vsb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        self.vars = []
        if drives:
            for eid, slt, size, model, state in drives:
                var = tk.BooleanVar(value=False)
                self.vars.append(var)
                cb = tk.Checkbutton(self.inner,
                                    text=f"{eid}:{slt}    {size}    {tr_state(state)}    {model}",
                                    variable=var, command=self.update_preview, font=MONO_FONT,
                                    anchor="w")
                cb.pack(anchor="w", padx=4, pady=1)
                cb.bind("<MouseWheel>", self._on_wheel)
        else:
            ttk.Label(self.inner, text="(没有物理盘)").pack(anchor="w", padx=4)
        self.canvas.bind("<MouseWheel>", self._on_wheel)
        self.inner.bind("<MouseWheel>", self._on_wheel)
        self.preview_var = tk.StringVar(value="")
        ttk.Label(self, textvariable=self.preview_var, font=MONO_FONT, foreground=LINK_COLOR,
                  wraplength=620, justify="left").pack(fill="x", padx=10, pady=(6, 2))
        self.path_warn_var = tk.StringVar(value="")
        ttk.Label(self, textvariable=self.path_warn_var, font=UI_FONT, foreground=WARNING_COLOR,
                  wraplength=620, justify="left").pack(fill="x", padx=10, pady=(0, 4))
        self.file_var.trace_add("write", lambda *_: self.update_preview())
        self.mode_var.trace_add("write", lambda *_: self.update_preview())
        bar = ttk.Frame(self)
        bar.pack(fill="x", padx=10, pady=8)
        ttk.Button(bar, text="开始更新", command=self.submit).pack(side="right")
        ttk.Button(bar, text="取消", command=self.destroy).pack(side="right", padx=8)
        self.update_preview()

    def browse(self):
        path = filedialog.askopenfilename(
            parent=self, title="选择物理盘固件文件",
            filetypes=[("固件文件", "*.bin *.rom *.fw *.img *.zip"), ("所有文件", "*.*")])
        if path:
            self.file_var.set(path)

    def _on_wheel(self, event):
        self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    def select_all(self):
        for var in self.vars:
            var.set(True)
        self.update_preview()

    def select_none(self):
        for var in self.vars:
            var.set(False)
        self.update_preview()

    def selected_drives(self):
        return [d for d, var in zip(self.drives, self.vars) if var.get()]

    def update_preview(self):
        path = self.file_var.get().strip()
        self.path_warn_var.set(firmware_path_warning(path))
        sel = self.selected_drives()
        if not path or not sel:
            self.preview_var.set("")
            return
        mode = f" mode={self.mode_var.get()}" if self.mode_var.get() else ""
        first = f"/c{self.ctrl}/e{sel[0][0]}/s{sel[0][1]} download src={path}{mode}"
        self.preview_var.set(f"storcli64 {first}" + (f"   …共 {len(sel)} 块盘, 顺序执行" if len(sel) > 1 else ""))

    def submit(self):
        path = self.file_var.get().strip()
        if not path or not os.path.isfile(path):
            messagebox.showinfo("物理盘固件更新", "请先选择有效的固件文件。", parent=self)
            return
        sel = self.selected_drives()
        if not sel:
            messagebox.showinfo("物理盘固件更新", "请至少选择一块物理盘。", parent=self)
            return
        if not messagebox.askyesno(
                "物理盘固件更新",
                "警告: 更新盘固件期间不要断电或拔盘!\n\n"
                f"目标盘: {', '.join(f'{e}:{s}' for e, s, _z, _m, _st in sel)}\n"
                f"固件文件: {path}\n\n确认开始?",
                icon="warning", parent=self):
            return
        if self.app.run_pd_fw(sel, path, self.mode_var.get().strip(), self.ctrl):
            self.destroy()
