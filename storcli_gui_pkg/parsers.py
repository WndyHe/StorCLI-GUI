# -*- coding: utf-8 -*-
"""StorCLI output parsers, RAID math, sorting, and command argument helpers."""

import json
import os
import re

from .constants import STATE_COLORS
from .i18n import BACKGROUND_OPERATION_CN, tr_state

def fmt_cell(value):
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)



def parse_json_output(text):
    i = text.find("{")
    if i < 0:
        raise ValueError("输出中未找到 JSON")
    return json.loads(text[i:])



def command_status(payload):
    try:
        status = payload["Controllers"][0]["Command Status"]
        return status.get("Status", ""), status.get("Description", "")
    except Exception:
        return "", ""



def extract_text_status(out):
    m = re.search(r"^\s*Status\s*=\s*(\w+)", out or "", re.M)
    return m.group(1) if m else ""



def iter_tables(node, path=""):
    """递归遍历 storcli JSON, 找出所有 "对象数组" 形式的表格."""
    if isinstance(node, dict):
        for key, value in node.items():
            sub = f"{path} > {key}" if path else str(key)
            yield from iter_tables(value, sub)
    elif isinstance(node, list) and node and all(isinstance(x, dict) for x in node):
        headers = []
        for row in node:
            for key in row:
                if key not in headers:
                    headers.append(key)
        yield path, headers, node



_FW_DATE_PATTERNS = (
    r"([A-Z][a-z]{2}\s+\d{1,2},?\s+\d{4})\s+(?:at\s+)?(\d{2}:\d{2}:\d{2})",
    r"(\d{1,2}\s+[A-Z][a-z]{2},?\s+\d{4})\s+(?:at\s+)?(\d{2}:\d{2}:\d{2})",
    r"(\d{1,2}/\d{1,2}/\d{4})\s+(?:at\s+)?(\d{2}:\d{2}:\d{2})",
    r"(\d{4}[-/]\d{1,2}[-/]\d{1,2})[ T]+(?:at\s+)?(\d{2}:\d{2}:\d{2})",
)


def _join_date_time(date_part, time_part):
    return re.sub(r"\s+", " ", f"{date_part} {time_part}").strip()


def parse_fw_build_time(text, prefer_last=False, allow_head_fallback=True):
    text = str(text or "")
    candidates = []
    for dt_pat in _FW_DATE_PATTERNS:
        pattern = rf"[Ff]irmware\s+version\s+[^\r\n]{{1,80}}?\bbuilt\s+on\s*:?\s*{dt_pat}"
        for match in re.finditer(pattern, text, re.I):
            candidates.append(_join_date_time(match.group(1), match.group(2)))
    if not candidates:
        for dt_pat in _FW_DATE_PATTERNS:
            pattern = rf"(?:\b(?:FW|Firmware)\s+)?\bbuilt\s+on\s*:?\s*{dt_pat}"
            for match in re.finditer(pattern, text, re.I):
                candidates.append(_join_date_time(match.group(1), match.group(2)))
    for dt_pat in _FW_DATE_PATTERNS:
        for match in re.finditer(rf"Build\s+date/time\s*:\s*{dt_pat}", text, re.I):
            candidates.append(_join_date_time(match.group(1), match.group(2)))
    for match in re.finditer(
            r"(?:FW|Firmware)\s+Build\s+(?:Time|Date)\s*[:=]\s*([^\r\n]+)", text, re.I):
        normalized = normalize_fw_build_time(match.group(1))
        if normalized:
            candidates.append(normalized)
    if candidates:
        return candidates[-1] if prefer_last else candidates[0]
    if not allow_head_fallback:
        return ""
    head = "\n".join(text.splitlines()[:200])
    matches = list(re.finditer(
        r"([A-Z][a-z]{2}\s+\d{1,2},?\s+\d{4}\s+\d{2}:\d{2}:\d{2})",
        head))
    if matches:
        selected = matches[-1] if prefer_last else matches[0]
        return re.sub(r"\s+", " ", selected.group(1)).strip()
    return ""



def normalize_fw_build_time(value):
    text = str(value or "").strip()
    if not text or text in ("-", "N/A", "NA"):
        return ""
    patterns = (
        r"([A-Z][a-z]{2}\s+\d{1,2},?\s+\d{4}\s+(?:at\s+)?\d{2}:\d{2}:\d{2})",
        r"(\d{1,2}/\d{1,2}/\d{4}\s+(?:at\s+)?\d{2}:\d{2}:\d{2})",
        r"(\d{4}[-/]\d{1,2}[-/]\d{1,2}[ T]\d{2}:\d{2}:\d{2})",
    )
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return match.group(1)
    return text



def firmware_build_time_from_json(node):
    wanted = {
        "firmwarebuildtime", "firmwarebuilddate", "fwbuildtime",
        "builddatetime", "builddate",
    }
    if isinstance(node, dict):
        for key, value in node.items():
            key_norm = re.sub(r"[^a-z0-9]+", "", str(key).casefold())
            if key_norm in wanted and not isinstance(value, (dict, list)):
                normalized = normalize_fw_build_time(value)
                if normalized:
                    return normalized
        for value in node.values():
            result = firmware_build_time_from_json(value)
            if result:
                return result
    elif isinstance(node, list):
        for value in node:
            result = firmware_build_time_from_json(value)
            if result:
                return result
    return ""



def firmware_version_candidates_from_json(node):
    wanted = {
        "firmwareversion", "firmwarerevision", "fwversion",
        "firmwarepackagebuild", "firmwarepackageversion",
    }
    found = []

    def visit(value):
        if isinstance(value, dict):
            for key, item in value.items():
                key_norm = re.sub(r"[^a-z0-9]+", "", str(key).casefold())
                if (key_norm in wanted and not isinstance(item, (dict, list))
                        and str(item).strip() not in ("", "-")):
                    text = str(item).strip()
                    if text not in found:
                        found.append(text)
                else:
                    visit(item)
        elif isinstance(value, list):
            for item in value:
                visit(item)

    visit(node)
    return found



def parse_fw_build_time_for_version(text, version):
    version = str(version or "").strip()
    if not version:
        return ""
    escaped = re.escape(version)
    candidates = []
    for dt_pat in _FW_DATE_PATTERNS:
        pattern = rf"[Ff]irmware\s+version\s+{escaped}(?:[^\r\n]{{0,40}}?)\bbuilt\s+on\s*:?\s*{dt_pat}"
        for match in re.finditer(pattern, text, re.I):
            candidates.append(_join_date_time(match.group(1), match.group(2)))
    if candidates:
        return candidates[-1]

    # Firmware versions can include vendor suffixes not present in the
    # controller property. Match the version anywhere on a firmware line.
    relaxed = ""
    for line in str(text or "").splitlines():
        low = line.casefold()
        if "firmware version" in low and version.casefold() in low:
            build_time = parse_fw_build_time(
                line, prefer_last=True, allow_head_fallback=False)
            if build_time:
                relaxed = build_time
    return relaxed



def filter_termlog_for_controller(text, controller_id):
    """Keep only records that belong to the requested controller.

    Note: Broadcom MegaRAID firmware almost always writes `C0:` as its own
    internal ROC prefix inside every controller's TTY log—even for `/c1`,
    `/c2`, etc. Therefore, controller separation must trust StorCLI's own
    section headers (`Controller = N` / `Firmware Term Log Information on
    controller N:`) rather than stripping `C0:` lines on non-zero controllers.
    """
    target_id = int(controller_id)
    target = str(target_id)
    ctrl_header = re.compile(r"^\s*Controller\s*=\s*(\d+)\s*$", re.I)
    section_header = re.compile(
        r"Firmware Term Log Information on controller\s+(\d+)\s*:", re.I)
    lines = str(text or "").splitlines()

    kept = []
    section_id = None
    saw_section = False
    for line in lines:
        header = section_header.search(line) or ctrl_header.match(line)
        if header:
            saw_section = True
            section_id = int(header.group(1))
            continue
        if saw_section and section_id == target_id:
            kept.append(line)

    if saw_section:
        return "\n".join(kept) if any(line.strip() for line in kept) else ""

    # No StorCLI header was present: only filter by `C<n>:` if the log
    # actually mixes multiple controller prefixes including `C{target}:`.
    current = re.compile(rf"\bC{re.escape(target)}:", re.I)
    any_controller = re.compile(r"\bC\d+:", re.I)
    if any(current.search(line) for line in lines):
        filtered = [
            line for line in lines
            if not any_controller.search(line) or current.search(line)
        ]
        return "\n".join(filtered)
    return "\n".join(lines)



def tag_for_state(text):
    low = text.lower()
    for tag, words in STATE_COLORS.items():
        for word in words:
            if word in low:
                return tag
    return ""



def controller_health_tag(text):
    low = str(text or "").strip().lower()
    if any(word in low for word in
           ("failed", "failure", "critical", "error", "offline", "missing",
            "unrecoverable", "dead")):
        return "error"
    if any(word in low for word in
           ("needs attention", "attention", "warning", "degraded", "dgd",
            "safe-mode", "rebuild", "rbld", "initializing", "copyback")):
        return "attention"
    if any(word in low for word in
           ("optimal", "ok", "normal", "healthy", "online")):
        return "good"
    return ""



def normalized_field(value):
    return re.sub(r"[^a-z0-9]+", "", str(value or "").casefold())



def row_value(row, *names):
    wanted = {normalized_field(name) for name in names}
    for key, value in (row or {}).items():
        if normalized_field(key) in wanted:
            return value
    return None



def parse_percentage(value):
    """Return a 0-100 percentage from StorCLI's numeric/string progress fields."""
    if value is None or isinstance(value, bool):
        return None
    text = str(value).strip()
    if not text or text.casefold() in ("-", "n/a", "na", "none"):
        return None
    match = re.search(r"(-?\d+(?:\.\d+)?)\s*%", text)
    if match:
        number = float(match.group(1))
    elif re.fullmatch(r"-?\d+(?:\.\d+)?", text):
        number = float(text)
    else:
        return None
    if not 0 <= number <= 100:
        return None
    return round(number, 1)



def row_percentage(row):
    for key, value in (row or {}).items():
        field = normalized_field(key)
        if any(word in field for word in
               ("progress", "percent", "completion", "activeoperation")):
            percentage = parse_percentage(value)
            if percentage is not None:
                return percentage
    for key in ("State", "Status", "Active Operations"):
        value = row_value(row, key)
        if value is not None and "%" in str(value):
            percentage = parse_percentage(value)
            if percentage is not None:
                return percentage
    return None



def background_operation_from_state(value):
    low = str(value or "").strip().casefold()
    if not low:
        return "", ""
    if any(word in low for word in
           ("cpybck", "copyback", "copy back", "copy-b")):
        code = "copyback"
    elif any(word in low for word in ("rbld", "rebuild", "reconstruct")):
        code = "rebuild"
    elif "init" in low:
        code = "init"
    elif any(word in low for word in ("recfg", "migrat")):
        code = "migrate"
    elif re.search(r"(?:^|[^a-z])cc(?:[^a-z]|$)", low) or "consistency" in low:
        code = "cc"
    elif re.search(r"(?:^|[^a-z])bgi(?:[^a-z]|$)", low) or "background init" in low:
        code = "bgi"
    elif "patrol" in low:
        code = "patrolread"
    elif any(word in low for word in ("erase", "sntze", "sanitiz")):
        code = "erase"
    elif tag_for_state(low) == "orange":
        code = "busy"
    else:
        return "", ""
    return code, BACKGROUND_OPERATION_CN.get(code, tr_state(value) or "后台操作")



def _vd_index_from_row(row):
    direct = row_value(row, "VD")
    if direct is not None:
        match = re.search(r"\d+", str(direct))
        if match:
            return int(match.group(0))
    dg_vd = str(row_value(row, "DG/VD", "DG") or "")
    if "/" in dg_vd:
        dg_vd = dg_vd.rsplit("/", 1)[-1]
    match = re.search(r"\d+", dg_vd)
    return int(match.group(0)) if match else None



def extract_drive_address(row):
    """Extract (EID, Slot) string tuple from a physical-drive row dict."""
    if not isinstance(row, dict):
        return None
    for combined in (row_value(row, "Drive-ID", "DID"),
                     row_value(row, "EID:Slt", "EID:Slot")):
        if combined is not None:
            match = re.search(r"(\d+)\s*:\s*(\d+)", str(combined))
            if match:
                return match.group(1), match.group(2)
    eid = row_value(row, "EID", "Enclosure", "Encl")
    slot = row_value(row, "Slt", "Slot", "SLOT")
    if eid is not None and slot is not None:
        eid_match = re.search(r"\d+", str(eid))
        slot_match = re.search(r"\d+", str(slot))
        if eid_match and slot_match:
            return eid_match.group(0), slot_match.group(0)
    return None



def _drive_address_from_row(row):
    return extract_drive_address(row)



def background_operation_entry(row, kind, default_code=""):
    state = str(row_value(row, "State", "Operation State") or "").strip()
    explicit_operation = str(row_value(row, "Operation") or "").strip()
    state_code, state_label = background_operation_from_state(state)
    explicit_code, explicit_label = background_operation_from_state(explicit_operation)
    code = explicit_code or state_code or default_code
    status = str(row_value(row, "Status", "Operation Status") or "").strip()
    progress = row_percentage(row)
    status_low = status.casefold()
    if status_low in ("not in progress", "completed", "complete"):
        return None
    inactive = status_low in ("", "-", "not in progress", "completed", "complete")
    active = bool(explicit_code or state_code)
    if status_low in ("in progress", "paused", "running", "rebuilding",
                      "copying back", "initializing"):
        active = True
    if progress is not None and not inactive:
        active = True
    if not active:
        return None

    if kind == "vd":
        index = _vd_index_from_row(row)
        key = f"vd:{index}" if index is not None else "vd:unknown"
        dg_vd = str(row_value(row, "DG/VD") or "").strip()
        target = f"DG {dg_vd}" if "/" in dg_vd else (
            f"VD {index}" if index is not None else "虚拟盘")
        if dg_vd and "/" in dg_vd:
            dg, vd = dg_vd.split("/", 1)
            target = f"DG {dg.strip()} / VD {vd.strip()}"
        elif index is not None and not target.startswith("VD"):
            target = f"VD {index}"
    else:
        address = _drive_address_from_row(row)
        if address:
            eid, slot = address
            key = f"pd:{eid}:{slot}"
            target = f"背板 {eid} / 槽位 {slot}"
        else:
            drive_id = row_value(row, "Drive-ID")
            key = f"pd:{drive_id or 'unknown'}"
            target = f"物理盘 {drive_id}" if drive_id else "物理盘"

    label = explicit_label or state_label
    if not label:
        label = BACKGROUND_OPERATION_CN.get(code, tr_state(state) or "后台操作")
    details = []
    for field, caption in (
            ("TYPE", "RAID"), ("DG", "DG"), ("Size", "容量"),
            ("Model", "型号"), ("SN", "序列号"), ("State", "状态")):
        value = row_value(row, field)
        if value is not None and str(value).strip() not in ("", "-"):
            details.append(f"{caption}: {tr_state(fmt_cell(value))}")
    eta = str(row_value(row, "Estimated Time Left", "Time Left", "ETA") or "").strip()
    if status and status.casefold() not in ("in progress", "not in progress"):
        details.append(f"状态: {tr_state(status)}")
    return {
        "kind": kind,
        "key": key,
        "target": target,
        "code": code,
        "operation": label,
        "progress": progress,
        "status": tr_state(status or "In progress"),
        "eta": eta if eta != "-" else "",
        "state": tr_state(state) if state else "",
        "detail": " · ".join(details),
    }



def build_background_operations(vd_rows, pd_rows):
    entries = {}
    for kind, rows in (("vd", vd_rows or []), ("pd", pd_rows or [])):
        for row in rows:
            if not isinstance(row, dict):
                continue
            entry = background_operation_entry(row, kind)
            if entry:
                entries[entry["key"]] = entry
    return sorted(
        entries.values(),
        key=lambda item: (0 if item["kind"] == "vd" else 1,
                          item["target"].casefold()))



def operation_rows_from_payload(payload):
    rows = []
    try:
        response = payload["Controllers"][0].get("Response Data", {}) or {}
    except (KeyError, IndexError, TypeError):
        return rows
    for _title, _headers, table in iter_tables(response):
        for row in table:
            if not isinstance(row, dict):
                continue
            fields = {normalized_field(key) for key in row}
            if fields & {"progress", "progresspercent", "status", "operation",
                         "driveid", "vd", "estimatedtimeleft"}:
                rows.append(row)
    return rows



def battery_property_map(value):
    result = {}
    if isinstance(value, list):
        for row in value:
            if not isinstance(row, dict):
                continue
            prop = row_value(row, "Property", "Name", "Ctrl_Prop")
            prop_value = row_value(row, "Value", "Current Value")
            if prop is None or prop_value is None:
                continue
            result[str(prop).strip()] = prop_value
    elif isinstance(value, dict):
        if row_value(value, "Property") is not None:
            prop = row_value(value, "Property")
            prop_value = row_value(value, "Value")
            if prop is not None and prop_value is not None:
                result[str(prop).strip()] = prop_value
        else:
            for key, prop_value in value.items():
                if isinstance(prop_value, (dict, list)):
                    continue
                result[str(key).strip()] = prop_value
    return result



def battery_property_value(value):
    return tr_state(fmt_cell(value))



def parse_battery_payload(payload):
    """Normalize BBU and CacheVault JSON into summary and grouped properties."""
    try:
        response = payload["Controllers"][0].get("Response Data", {}) or {}
    except (KeyError, IndexError, TypeError):
        return None
    is_cachevault = "Cachevault_Info" in response
    if is_cachevault:
        info = battery_property_map(response.get("Cachevault_Info"))
        firmware = battery_property_map(response.get("Firmware_Status"))
        gas_gauge = battery_property_map(response.get("GasGaugeStatus"))
        design = battery_property_map(response.get("Design_Info"))
        settings = battery_property_map(response.get("Properties"))
    else:
        info = battery_property_map(response.get("BBU_Info"))
        firmware = battery_property_map(response.get("BBU_Firmware_Status"))
        gas_gauge = battery_property_map(response.get("GasGaugeStatus"))
        capacity = battery_property_map(response.get("BBU_Capacity_Info"))
        design = battery_property_map(response.get("BBU_Design_Info"))
        settings = battery_property_map(response.get("BBU_Properties"))
        gas_gauge = {**capacity, **gas_gauge}
    if not any((info, firmware, gas_gauge, design, settings)):
        return None

    all_props = {}
    for source in (info, design, gas_gauge, firmware, settings):
        for prop, prop_value in source.items():
            if prop not in all_props or all_props[prop] in ("", "-", None):
                all_props[prop] = prop_value

    def first(*names):
        for name in names:
            for source in (info, firmware, gas_gauge, design, settings):
                value = source.get(name)
                if value is not None and str(value).strip() not in ("", "-"):
                    return value
        return ""

    kind = "CacheVault" if is_cachevault else "BBU"
    status = first("Battery State", "State", "Status")
    capacity = first("Capacitance", "Relative State of Charge",
                     "Absolute state of charge", "Pack Energy",
                     "Remaining Capacity", "Full Charge Capacity",
                     "Design Capacity")
    charging = first("Charging Status", "Charger System State", "NVCache State")
    summary = [
        ("类型", first("Type") or kind),
        ("状态", status or "-"),
        ("温度", first("Temperature") or "-"),
        ("电容 / 电量", capacity or "-"),
        ("充电状态", charging or "-"),
    ]

    basic_order = (
        "Type", "Manufacture Name", "Manufacturer", "Serial Number",
        "Date of Manufacture", "Module Version", "Device Name",
        "Device Chemistry", "Voltage")
    runtime_order = (
        "Temperature", "Current", "Capacitance", "Relative State of Charge",
        "Absolute state of charge", "Remaining Capacity", "Full Charge Capacity",
        "Design Capacity", "Pack Energy", "Remaining Reserve Space",
        "Charging Status")
    settings_order = (
        "Auto Learn Period", "Next Learn time", "Learn Delay Interval",
        "Auto-Learn Mode", "Last Successful Learn Time", "BBU Mode",
        "Transparent Learn")

    def ordered(order):
        pairs = []
        for prop in order:
            value = first(prop)
            if value not in ("", "-", None):
                pairs.append((prop, value))
        return pairs

    basic = ordered(basic_order)
    runtime = ordered(runtime_order)
    learning = ordered(settings_order)
    used = {prop for prop, _value in basic + runtime + learning}
    health_source = {**firmware, **gas_gauge}
    health = [(prop, value) for prop, value in health_source.items()
              if prop not in used and str(value).strip() not in ("", "-")]
    for prop, value in all_props.items():
        if prop not in used and all(item[0] != prop for item in health):
            if str(value).strip() not in ("", "-"):
                health.append((prop, value))
    sections = [
        ("基本信息", basic),
        ("当前容量与状态", runtime),
        ("学习设置", learning),
        ("健康状态与固件", health),
    ]
    sections = [(title, pairs) for title, pairs in sections if pairs]
    return {
        "kind": kind,
        "status": str(status or ""),
        "status_tag": tag_for_state(str(status)),
        "summary": summary,
        "sections": sections,
        "all_properties": all_props,
    }



def parse_pd_rows(payload):
    """从 /cX/eall/sall show J 的解析结果里提取物理盘列表."""
    drives = []
    for _title, _headers, rows in iter_tables(payload["Controllers"][0].get("Response Data", {})):
        for row in rows:
            addr = extract_drive_address(row)
            if not addr:
                continue
            eid, slt = addr
            state = str(row_value(row, "State") or "")
            size = str(row_value(row, "Size") or "")
            model = str(row_value(row, "Model", "Model Number") or "")
            drives.append((eid, slt, size, model, state))
    return drives



def parse_pd_records(payload):
    """Return physical-drive JSON rows keyed by a valid Enclosure:Slot address."""
    records = []
    seen = set()
    for _title, _headers, rows in iter_tables(
            payload["Controllers"][0].get("Response Data", {})):
        for row in rows:
            addr = extract_drive_address(row)
            if not addr:
                continue
            if addr in seen:
                continue
            seen.add(addr)
            records.append(dict(row))
    return records



def is_ugood(state):
    low = str(state).lower()
    return (("ugood" in low or "unconfigured good" in low
             or ("unconfigured" in low and "good" in low)) and "foreign" not in low)



def row_state_tag(row):
    for key, value in row.items():
        low = key.lower()
        if "state" in low or "status" in low:
            return tag_for_state(str(value))
    return ""



def parse_console_args(line):
    """Parse a Windows-style StorCLI console command line into argv tokens."""
    tokens = []
    current = []
    quote = None
    in_token = False
    for ch in str(line or ""):
        if quote:
            if ch == quote:
                quote = None
            else:
                current.append(ch)
        elif ch in ('"', "'"):
            quote = ch
            in_token = True
        elif ch.isspace():
            if in_token:
                tokens.append("".join(current))
                current = []
                in_token = False
        else:
            current.append(ch)
            in_token = True
    if quote is not None:
        raise ValueError(f"引号未闭合: {quote}")
    if in_token:
        tokens.append("".join(current))
    if tokens and os.path.basename(tokens[0]).lower() in (
            "storcli", "storcli.exe", "storcli64", "storcli64.exe"):
        tokens = tokens[1:]
    return tokens



def natural_sort_key(value):
    """Sort key that compares byte sizes numerically and splits embedded integers."""
    text = str(value or "").strip()
    size_bytes = parse_size_bytes(text)
    if size_bytes > 0:
        return (0, float(size_bytes), ())
    if re.fullmatch(r"-?\d+(?:\.\d+)?", text):
        return (0, float(text), ())
    parts = tuple(
        (0, int(part)) if part.isdigit() else (1, part.casefold())
        for part in re.split(r"(\d+)", text) if part
    )
    return (1, 0.0, parts)



def parse_size_bytes(text):
    m = re.match(r"^\s*([\d.]+)\s*(KiB|MiB|GiB|TiB|PiB|KB|MB|GB|TB|PB)\b", str(text), re.I)
    if not m:
        return 0
    val = float(m.group(1))
    unit = m.group(2).lower()
    mult = {
        "kb": 10 ** 3, "mb": 10 ** 6, "gb": 10 ** 9,
        "tb": 10 ** 12, "pb": 10 ** 15,
        "kib": 1024, "mib": 1024 ** 2, "gib": 1024 ** 3,
        "tib": 1024 ** 4, "pib": 1024 ** 5,
    }[unit]
    return int(val * mult)



def fmt_size(num):
    num = float(num)
    for unit in ("B", "KB", "MB", "GB", "TB", "PB"):
        if num < 1000 or unit == "PB":
            return f"{int(num)} B" if unit == "B" else f"{num:.1f} {unit}"
        num /= 1000.0
    return f"{num:.1f} PB"



def valid_pdperarray_options(raid, count):
    """Return valid pdperarray values for spanned RAID levels (RAID10/50/60)."""
    if count <= 0:
        return []
    if raid == "RAID10":
        return [2] if count >= 4 and count % 2 == 0 else []
    if raid == "RAID50":
        return [
            per_span for per_span in range(3, count // 2 + 1)
            if count % per_span == 0 and count // per_span >= 2
        ]
    if raid == "RAID60":
        return [
            per_span for per_span in range(4, count // 2 + 1)
            if count % per_span == 0 and count // per_span >= 2
        ]
    return []



def allowed_raids_for_count(count):
    allowed = []
    if count >= 1:
        allowed.append("RAID0")
    if count == 2:
        allowed.append("RAID1")
    if count >= 3:
        allowed.append("RAID5")
    if count >= 4:
        allowed.append("RAID6")
    if valid_pdperarray_options("RAID10", count):
        allowed.append("RAID10")
    if valid_pdperarray_options("RAID50", count):
        allowed.append("RAID50")
    if valid_pdperarray_options("RAID60", count):
        allowed.append("RAID60")
    return allowed



def estimate_raid_usable_bytes(raid, sizes, pdperarray=None):
    sizes = [size for size in sizes if size > 0]
    if not sizes:
        return 0
    minimum = min(sizes)
    count = len(sizes)
    if raid == "RAID0":
        return minimum * count
    if raid == "RAID1":
        return minimum
    if raid == "RAID5":
        return minimum * max(0, count - 1)
    if raid == "RAID6":
        return minimum * max(0, count - 2)
    if raid == "RAID10":
        return minimum * (count // 2)
    if raid in ("RAID50", "RAID60"):
        parity = 1 if raid == "RAID50" else 2
        options = valid_pdperarray_options(raid, count)
        per_span = pdperarray if pdperarray in options else (options[0] if options else None)
        if not per_span:
            return 0
        spans = count // per_span
        return minimum * max(0, count - spans * parity)
    return minimum * count



def parse_vd_expansion_result(res, vd_index):
    if not res.get("ok"):
        return {}
    try:
        payload = parse_json_output(res.get("stdout", ""))
        data = payload["Controllers"][0].get("Response Data", {}) or {}
        for _title, _headers, rows in iter_tables(data):
            for row in rows:
                normalized = {
                    str(key).strip().casefold(): value for key, value in row.items()
                }
                try:
                    row_vd = int(normalized.get("vd", -1))
                except (TypeError, ValueError):
                    continue
                if row_vd == vd_index:
                    return {
                        "Size": normalized.get("size", ""),
                        "OCE": normalized.get("oce", ""),
                        "NoArrExp": normalized.get("noarrexp", ""),
                        "WithArrExp": normalized.get("witharrexp", ""),
                        "Status": normalized.get("status", ""),
                    }
    except Exception:
        pass
    return {}



def firmware_path_warning(path):
    """Warn if firmware path contains spaces or non-ASCII chars that StorCLI may mishandle."""
    path = str(path or "").strip()
    if not path:
        return ""
    reasons = []
    if any(ch.isspace() for ch in path):
        reasons.append("空格")
    if any(ord(ch) > 127 for ch in path):
        reasons.append("中文或非 ASCII 字符")
    if not reasons:
        return ""
    return f"提示: 路径包含{'和'.join(reasons)}，部分版本 StorCLI 可能无法识别，建议移至纯英文无空格目录。"
