# -*- coding: utf-8 -*-
"""Chinese localization dictionaries and translation helpers for StorCLI output."""

import functools
import re

BACKGROUND_OPERATION_CN = {
    "rebuild": "重建",
    "copyback": "回拷",
    "init": "初始化",
    "migrate": "RAID 迁移",
    "bgi": "后台初始化 (BGI)",
    "cc": "一致性检查 (CC)",
    "patrolread": "巡检读取",
    "erase": "擦除",
    "busy": "后台操作进行中",
}



STATUS_CN = {"Success": "成功", "Failure": "失败", "Warning": "警告"}



HEADER_CN = {
    "EID:Slt": "背板:槽位", "EID": "背板号", "Slt": "槽位", "DID": "设备ID",
    "State": "状态", "DG": "磁盘组", "Size": "容量", "Intf": "接口", "Med": "介质",
    "SED": "自加密", "PI": "PI", "SeSz": "扇区大小", "Model": "型号", "Sp": "转速类",
    "Type": "类型", "VC": "VD号", "Name": "名称", "Access": "访问", "Consist": "一致性",
    "Slots": "槽位数",
    "PD": "物理盘数", "PS": "电源", "Fans": "风扇", "TSs": "温度传感器", "Alms": "告警",
    "SIM": "SIM", "Port#": "端口", "ProdID": "产品ID", "Status": "状态",
    "VendorSpecific": "厂商自定义", "Port": "端口", "Linkspeed": "链路速度",
    "SAS address": "SAS 地址",
    "DG/VD": "磁盘组/VD号", "TYPE": "RAID 类型",
    "Cache": "缓存策略", "Cac": "缓存", "sCC": "后台CC",
    "Ctrl_Prop": "控制器属性", "Value": "值", "RetentionTime": "保持时间",
    "Temp": "温度", "Mode": "模式", "MfgDate": "制造日期", "Next Learn": "下次学习",
}



STATE_CN = {
    "UGood": "未配置(好)", "UBad": "未配置(坏)", "Onln": "在线", "Offln": "离线",
    "GHS": "全局热备", "DHS": "专用热备", "JBOD": "直通", "Opt": "最优",
    "Dgd": "降级", "Dgrd": "降级", "Pdgd": "部分降级", "Rbld": "重建中", "Init": "初始化中",
    "Failed": "失败", "Missing": "丢失", "OK": "正常", "Recfg": "重配置中",
    "Cpybck": "回拷中", "CpyBck": "回拷中", "Sntze": "擦除中", "Up": "正常",
    "Optl": "最优", "RW": "读写", "RO": "只读", "RWTD": "回写直读",
    "Optimal": "良好", "Yes": "是", "No": "否", "NA": "不适用", "N/A": "不适用",
    "Not supported": "不支持", "Active": "活动", "Unavailable": "不可用",
    "Backplane": "背板", "None": "无", "No PI": "无 PI",
    "WriteThrough": "直写", "WriteBack": "回写", "Disk's Default": "盘默认",
    "Disabled": "已禁用", "Enabled": "已启用", "default": "默认",
    "ON": "开", "OFF": "关", "SILENCE": "静音", "Alarm": "告警器状态",
    "Disable": "禁用", "Supported": "支持", "Not Supported": "不支持",
    "Available": "可用", "Not Available": "不可用",
    "Present": "存在", "Absent": "不存在",
    "Allowed": "允许", "Not Allowed": "不允许",
    "Adaptive": "自适应", "Automatic": "自动", "Maximum": "最大",
    "Maximum with caching": "最大（启用缓存）",
    "Maximum without caching": "最大（禁用缓存）",
    "Controller Defined": "控制器定义", "Continuous": "持续", "Unknown": "未知",
    "Block": "阻止", "Allow": "允许", "Warn & Allow": "警告并允许",
    "Server Storage Cluster": "服务器存储集群",
    "Internal Only": "仅内部", "external only": "仅外部", "all": "全部",
    "Silent": "静音", "No Read Ahead": "不预读",
    "WT": "直写 (WT)", "WB": "回写 (WB)", "RA": "预读 (RA)",
    "Safe-Mode": "安全模式", "Needs Attention": "需要关注",
    "Certificate provision Mode": "证书配置模式",
    "Undefined": "未定义", "RAID-Mode": "RAID 模式", "HBA-Mode": "HBA 模式",
    "JBOD-Mode": "JBOD 模式", "SDS-Mode": "SDS 模式", "eHBA-MODE": "eHBA 模式",
    "HSP": "热备盘", "UGUnsp": "未配置(未指定)", "UGShld": "未配置(Shield)",
    "HSPShld": "热备(Shield)", "CFShld": "配置(Shield)", "CBShld": "回拷(Shield)",
    "UBUnsp": "未配置(坏/未指定)",
    "Inactive": "未激活", "Configured": "已配置", "Not Configured": "未配置",
    "Unsupported": "不支持", "Not Applicable": "不适用",
    "Degraded": "降级", "Attention": "需要关注", "Warning": "警告",
    "Successful": "成功", "Completed": "已完成", "In Progress": "进行中",
    "Unsecured": "未加密", "Unlocked": "未锁定",
    "Learning": "学习中", "Charging": "充电中",
    "Not Charging": "未充电", "Fully Charged": "完全充满",
    "Discharging": "放电中", "Missng": "丢失",
    "Dgd (Needs Attention)": "降级（需要关注）",
    "Dgrd-NdAtn": "降级（需要关注）",
    "Dgrd-Charging": "降级（充电中）",
    "Dgrd-Comm Fail": "降级（通信失败）",
}



STATE_CN_CASEFOLD = {str(key).casefold(): value for key, value in STATE_CN.items()}



STATE_CN_NORMALIZED = {
    re.sub(r"[\s_\-]+", " ", str(key).strip()).casefold(): value
    for key, value in STATE_CN.items()
}



BATTERY_PROPERTY_CN = {
    "Type": "类型",
    "State": "状态",
    "Battery State": "电池状态",
    "Temperature": "温度",
    "Voltage": "电压",
    "Current": "电流",
    "Capacitance": "电容值",
    "Charging Status": "充电状态",
    "Relative State of Charge": "相对电荷量",
    "Absolute state of charge": "绝对电荷量",
    "Remaining Capacity": "剩余容量",
    "Full Charge Capacity": "满充容量",
    "Pack Energy": "储能",
    "Remaining Reserve Space": "剩余保持容量",
    "Design Capacity": "设计容量",
    "Design Voltage": "设计电压",
    "Manufacture Name": "制造商",
    "Manufacturer": "制造商",
    "Serial Number": "序列号",
    "Date of Manufacture": "制造日期",
    "Module Version": "模块版本",
    "Device Name": "设备名称",
    "Device Chemistry": "电池化学",
    "Battery FRU": "电池 FRU",
    "Specification Info": "规格信息",
    "Pack Stat Configuration": "电池包配置",
    "tmmFru": "TMM FRU",
    "tmmBatversionNo": "TMM 电池版本号",
    "tmmSerialNo": "TMM 序列号",
    "tmm Date of Manufacture": "TMM 制造日期",
    "tmmPcbAssmNo": "TMM PCB 组件号",
    "tmmPCBversionNo": "TMM PCB 版本号",
    "tmmBatPackAssmNo": "TMM 电池包组件号",
    "scapBatversionNo": "SCAP 电池版本号",
    "scapSerialNo": "SCAP 序列号",
    "scap Date of Manufacture": "SCAP 制造日期",
    "scapPcbAssmNo": "SCAP PCB 组件号",
    "scapPCBversionNo": "SCAP PCB 版本号",
    "scapBatPackAssmNo": "SCAP 电池包组件号",
    "CacheVault Flash Size": "CacheVault Flash 容量",
    "Auto Learn Period": "自动学习周期",
    "Next Learn time": "下次学习时间",
    "Learn Delay Interval": "学习延迟",
    "Auto-Learn Mode": "自动学习模式",
    "Last Successful Learn Time": "上次成功学习时间",
    "BBU Mode": "BBU 模式",
    "Learn Cycle Requested": "请求学习周期",
    "Learn Cycle Active": "学习周期活动中",
    "Learn Cycle Status": "学习周期状态",
    "Learn Cycle Timeout": "学习周期超时",
    "I2C Errors Detected": "I2C 错误",
    "Battery Pack Missing": "电池包缺失",
    "Replacement required": "需要更换",
    "Remaining Capacity Low": "剩余容量低",
    "Periodic Learn Required": "需要定期学习",
    "Transparent Learn": "透明学习",
    "No space to cache offload": "无缓存卸载空间",
    "Pack is about to fail & should be replaced": "电池包即将故障，应更换",
    "Cache Offload premium feature required": "缓存卸载需要高级功能授权",
    "Module microcode update required": "模块微码需要更新",
    "GasGauge StatusCode": "电量计状态码",
    "Fully Discharged": "完全放电",
    "Fully Charged": "完全充满",
    "Discharging": "放电中",
    "Initialized": "已初始化",
    "Remaining Time Alarm": "剩余时间告警",
    "Terminate Discharge Alarm": "终止放电告警",
    "Over Temperature": "温度过高",
    "Charging Terminated": "充电已终止",
    "Over Charged": "过充",
    "Charger System State": "充电器状态",
    "Charger System Ctrl": "充电器控制状态",
    "Charging current": "充电电流",
    "Max Error": "最大误差",
    "Is SOH Good": "健康度正常",
    "Battery backup charge time": "电池后备充电时间",
    "Run time to empty": "放电剩余时间",
    "Average time to empty": "平均放电剩余时间",
    "Average Time to full": "平均充满时间",
    "Cycle Count": "循环次数",
    "Remaining Capacity Alarm": "剩余容量告警",
    "NVCache State": "NVCache 状态",
}



DESC_CN = {
    "No VD's have been configured.": "尚未配置任何虚拟驱动器。",
    "No drive found!": "未找到物理盘。",
    "No Controller found": "未找到控制器(需要管理员权限)。",
    "Battery is absent!": "无电池/CacheVault 模块(该卡可能本就不带缓存)。",
    "Couldn't find any foreign Configuration": "未发现外来(Foreign)配置。",
    "Show Drive Information Succeeded.": "物理盘信息读取成功。",
    "Show Drive Smart Info Succeeded.": "SMART 信息读取成功。",
    "Show Drive/Cable Error Counters Failed.": "错误计数读取失败(部分卡型不支持)。",
    "None": "",
}



TITLE_CN = {
    "Enclosure LIST": "背板列表", "Drive Information": "物理盘信息",
    "Virtual Drives": "虚拟驱动器", "Drive Groups": "磁盘组",
    "Properties": "属性", "System Overview": "系统概览", "PD LIST": "物理盘列表",
}



def tr_status(s):
    return STATUS_CN.get(s, s)



def tr_header(h):
    return HEADER_CN.get(h, h)



def tr_state(v):
    s = str(v).strip()
    if s in STATE_CN:
        return STATE_CN[s]
    folded = STATE_CN_CASEFOLD.get(s.casefold())
    if folded:
        return folded
    normalized = re.sub(r"[\s_\-]+", " ", s).casefold()
    mapped = STATE_CN_NORMALIZED.get(normalized)
    if mapped:
        return mapped
    if s.endswith(" hrs"):
        return s[:-4].strip() + " 小时"
    m = re.match(r"^(\d+)C\s+\(([\d.]+)\s*F\)$", s)
    if m:
        return f"{m.group(1)}°C ({m.group(2)}°F)"
    if " Sectors]" in s:
        s = s.replace(" Sectors]", " 扇区]")
    if s.startswith("Port "):
        s = "端口 " + s[5:]
    if "(path" in s:
        s = s.replace("(path", "(路径")
    if s.startswith("Disk "):
        s = "磁盘 " + s[5:]
    m = re.match(r"^([\d:]+)\s*(AM|PM)$", s)
    if m:
        s = ("上午 " if m.group(2) == "AM" else "下午 ") + m.group(1)
    return s



def tr_desc(d):
    d = (d or "").strip()
    if d in DESC_CN:
        return DESC_CN[d]
    for k, v in DESC_CN.items():
        if k and k in d:
            return d.replace(k, v)
    return d



def battery_property_label(prop):
    return BATTERY_PROPERTY_CN.get(prop, tr_prop(prop))



def clean_section_name(p):
    p = str(p).strip()
    p = re.sub(r"^Drive\s+\S+\s+-\s+", "", p)
    p = re.sub(r"^Drive\s+\S+\s+", "", p)
    if re.match(r"^Drive\s+\S+$", p):
        return "物理盘基本信息"
    p = re.sub(r"^Enclosure\s+\S+", "背板", p)
    p = re.sub(r"^PDs for VD\s*\d*", "成员物理盘", p)
    p = re.sub(r"^VD\d+\s*Properties", "虚拟盘属性", p)
    if re.match(r"^/c\d+/v\d+$", p):
        return "虚拟盘基本信息"
    return p



def tr_title(t):
    out = []
    for p in str(t).split(" > "):
        c = clean_section_name(p)
        out.append(SECTION_CN.get(c, TITLE_CN.get(c, c)))
    return " > ".join(out)



SECTION_CN = {
    "Basics": "基本信息", "Version": "版本信息", "Bus": "总线 / 接口",
    "Status": "运行状态", "Scheduled Tasks": "计划任务",
    "State": "运行状态", "Device attributes": "设备属性",
    "Policies/Settings": "策略 / 设置", "Detailed Information": "详细信息",
    "Port Information": "端口信息", "Information": "基本信息", "Inquiry Data": "查询数据",
    "PD LIST": "物理盘列表", "Enclosure LIST": "背板列表",
    "DG LIST": "磁盘组列表", "VD LIST": "虚拟盘列表",
    "Advanced Software Option": "高级软件选项",
    "Supported Drives": "支持的物理盘", "Supported Protocols": "支持的协议",
    "BBU_Info": "BBU 信息", "Cachevault_Info": "CacheVault 信息",
    "Controller Properties": "控制器属性",
    "BBU Properties": "BBU 属性", "BBU Capacity Info": "BBU 容量信息",
    "BBU Design Info": "BBU 设计信息", "BBU Firmware Status": "BBU 固件状态",
    "Cachevault Learn": "CacheVault 学习信息",
    "Cachevault Properties": "CacheVault 属性",
}



CONTROLLER_SECTION_CN = {
    "Basics": "基本信息",
    "Version": "固件与软件版本",
    "Bus": "总线与接口",
    "Pending Images in Flash": "Flash 中待生效映像",
    "Status": "运行状态",
    "Supported Adapter Operations": "支持的适配器操作",
    "Enterprise Key management": "企业密钥管理 (EKM)",
    "Supported PD Operations": "支持的 PD 操作",
    "Supported VD Operations": "支持的 VD 操作",
    "Advanced Software Option": "高级软件选项",
    "Safe ID": "Safe ID",
    "HwCfg": "硬件配置",
    "Policies": "策略设置",
    "Boot": "启动设置",
    "High Availability": "高可用性",
    "Defaults": "默认设置",
    "Capabilities": "控制器能力",
    "Scheduled Tasks": "计划任务",
    "Secure Boot": "安全启动",
    "Security Protocol properties": "安全协议属性",
    "FOREIGN CONFIGURATION": "外来配置",
    "TOPOLOGY": "磁盘组拓扑",
    "Drive Groups": "磁盘组",
    "Virtual Drives": "虚拟盘",
    "VD LIST": "虚拟盘列表",
    "JBOD LIST": "JBOD 列表",
    "Physical Drives": "物理盘",
    "PD LIST": "物理盘列表",
    "Enclosures": "背板",
    "Enclosure LIST": "背板列表",
    "Cachevault_Info": "CacheVault 信息",
    "Details": "映像明细",
    "BBU Capacity Info": "BBU 容量信息",
    "BBU Design Info": "BBU 设计信息",
    "BBU Firmware Status": "BBU 固件状态",
    "BBU Info": "BBU 信息",
    "BBU Properties": "BBU 属性",
    "BBU Set Property": "BBU 设置属性",
    "Cachevault Learn": "CacheVault 学习信息",
    "Cachevault Properties": "CacheVault 属性",
    "Cachevault Set Property": "CacheVault 设置属性",
    "Connector Mode Info": "连接器模式信息",
    "Controller Properties": "控制器属性",
    "Current OOB Info": "当前 OOB 信息",
    "Default OOB Info": "默认 OOB 信息",
    "Failed NVMe Devices": "失败的 NVMe 设备",
    "FOREIGN PREVIEW": "外来配置预览",
    "FREE SPACE DETAILS": "可用空间明细",
    "Foreign PD List": "外来 PD 列表",
    "Foreign VD List": "外来 VD 列表",
    "Foreign Topology": "外来配置拓扑",
    "HtbProperties": "Hot Spare 属性",
    "Link Configuration": "链路配置",
    "Mux Info": "Mux 信息",
    "PCIe Event Counters": "PCIe 事件计数",
    "Phy Error Counters": "PHY 错误计数",
    "Phy Info": "PHY 信息",
    "Re-host Information": "重新托管信息",
    "SAS Event Counters": "SAS 事件计数",
    "Slot Status Details": "槽位状态明细",
    "SnapDump Details": "SnapDump 明细",
    "SnapDump Properties": "SnapDump 属性",
    "Test Link State": "链路状态测试",
    "UN-CONFIGURED DRIVE LIST": "未配置磁盘列表",
}



PROP_CN = {
    "Controller": "控制器号", "Model": "型号", "Serial Number": "序列号",
    "Current Controller Date/Time": "控制器时间", "Current System Date/time": "系统时间",
    "SAS Address": "SAS 地址", "PCI Address": "PCI 地址", "Mfg Date": "制造日期",
    "Rework Date": "返工日期", "Revision No": "修订号",
    "Firmware Package Build": "固件包版本", "Firmware Version": "固件版本",
    "Firmware Build Time": "固件构建时间", "Firmware Build Date": "固件构建时间",
    "Bios Version": "BIOS 版本", "HII Version": "HII 版本", "HIIA Version": "HIIA 版本",
    "Ctrl-R Version": "Ctrl-R 版本", "CBB Version": "CBB 版本",
    "PSOC FW Version": "PSOC 固件版本", "PSOC Hardware Version": "PSOC 硬件版本",
    "PSOC Part Number": "PSOC 部件号",
    "Preboot CLI Version": "Preboot CLI 版本", "NVDATA Version": "NVDATA 版本",
    "Boot Block Version": "Boot Block 版本", "Driver Name": "驱动名称",
    "Driver Version": "驱动版本",
    "Vendor Id": "厂商 ID", "Device Id": "设备 ID", "SubVendor Id": "子厂商 ID",
    "SubDevice Id": "子设备 ID", "Host Interface": "主机接口", "Device Interface": "设备接口",
    "Bus Number": "总线号", "Device Number": "设备号", "Function Number": "功能号",
    "Domain ID": "域 ID",
    "Controller Status": "控制器状态", "Memory Correctable Errors": "内存可纠正错误",
    "Memory Uncorrectable Errors": "内存不可纠正错误", "ECC Bucket Count": "ECC 计数",
    "BBU Status": "BBU 状态", "Any Offline VD Cache Preserved": "离线 VD 缓存保留",
    "Consistency Check Reoccurrence": "一致性检查周期", "Next Consistency check launch": "下次一致性检查",
    "Patrol Read Reoccurrence": "巡检周期", "Next Patrol Read launch": "下次巡检",
    "Battery learn Reoccurrence": "电池学习周期", "Next Battery Learn": "下次电池学习",
    "OEMID": "OEM",
    "Shield Counter": "屏蔽计数", "Media Error Count": "介质错误计数",
    "Other Error Count": "其他错误计数", "Drive Temperature": "盘温度",
    "Predictive Failure Count": "预测性故障计数", "S.M.A.R.T alert flagged by drive": "S.M.A.R.T 告警",
    "Drive Position": "驱动器位置", "Inquiry Data": "询问数据", "Enclosure position": "背板位置",
    "Connector Name": "连接器名称",
    "Sanitize Support": "Sanitize 支持",
    "SN": "序列号", "Manufacturer Id": "制造商", "Model Number": "型号",
    "NAND Vendor": "NAND 厂商", "FRU/CRU": "FRU/CRU", "WWN": "WWN",
    "Firmware Revision": "固件版本", "Firmware Release Number": "固件发布号",
    "Raw size": "原始容量", "Coerced size": "强制容量", "Non Coerced size": "非强制容量",
    "Device Speed": "设备速度",
    "Connected Port Number": "连接端口",
    "Sequence Number": "内部序号", "Commissioned Spare": "委任热备", "Emergency Spare": "紧急热备",
    "Last Predictive Failure Event Sequence Number": "上次预测故障事件序号",
    "FDE Type": "FDE 类型", "SED Capable": "SED 能力", "SED Enabled": "SED 启用",
    "Secured": "已加密", "Cryptographic Erase Capable": "加密擦除能力",
    "PD Firmware Download in progress": "PD 固件下载进行中",
    "Support PD Firmware Download": "支持 PD 固件下载",
    "Lock Key Assigned": "已分配锁密钥", "Failed to get lock key on bootup": "启动时获取锁密钥失败",
    "Lock key has not been backed up": "锁密钥未备份",
    "Bios was not detected during boot": "启动时未检测到 BIOS",
    "Controller must be rebooted to complete security operation": "需重启控制器以完成安全操作",
    "A rollback operation is in progress": "回滚操作进行中",
    "At least one PFK exists in NVRAM": "NVRAM 中存在 PFK", "SSC Policy is WB": "SSC 策略为 WB",
    "Controller has booted into safe mode": "控制器进入安全模式",
    "Controller shutdown required": "需要关闭控制器",
    "Controller has booted into certificate provision mode": "控制器进入证书供应模式",
    "Physical Drives": "物理盘数量", "Enclosures": "背板数量",
    "Link Speed": "链路速度", "Write Cache": "写缓存",
    "Logical Sector Size": "逻辑扇区大小", "Physical Sector Size": "物理扇区大小",
    "Successful diagnostics completion on": "诊断完成时间",
    "Locked": "已锁定",
    "Needs EKM Attention": "需 EKM 关注", "PI Eligible": "PI 资格",
    "Drive is formatted for PI": "盘已按 PI 格式化", "PI type": "PI 类型",
    "Number of bytes of user data in LBA": "LBA 用户数据字节数",
    "Certified": "已认证", "Wide Port Capable": "宽端口能力", "Multipath": "多路径",
    "Device ID": "设备 ID", "Position": "位置", "Enclosure Type": "背板类型",
    "FRU Part Number": "FRU 部件号", "Enclosure Serial Number": "背板序列号",
    "Enclosure Zoning Mode": "分区模式", "Partner Device ID": "伙伴设备 ID",
    "Device Type": "设备类型", "EnclLogicalID": "逻辑 ID",
    "Vendor Identification": "厂商标识", "Product Identification": "产品标识",
    "Product Revision Level": "产品修订版本", "Status": "状态",
    "Strip Size": "条带大小", "Number of Blocks": "块数量",
    "VD has Emulated PD": "使用模拟 PD", "Span Depth": "Span 深度",
    "Number of Drives Per Span": "每 Span 盘数",
    "Write Cache(initial setting)": "写缓存(初始)", "Disk Cache Policy": "盘缓存策略",
    "Encryption": "加密", "Data Protection": "数据保护", "Active Operations": "活动操作",
    "Exposed to OS": "对 OS 暴露", "OS Drive Name": "OS 磁盘名",
    "Creation Date": "创建日期", "Creation Time": "创建时间",
    "Emulation type": "模拟类型", "Cachebypass size": "Cachebypass 大小",
    "Cachebypass Mode": "Cachebypass 模式",
    "Is LD Ready for OS Requests": "LD 就绪", "SCSI NAA Id": "SCSI NAA ID",
    "Unmap Enabled": "Unmap 启用",
}



CONTROLLER_PROP_CN = {
    "Abort CC on Error": "CC 出错时中止",
    "Access Policy": "访问策略",
    "Algorithm": "算法",
    "Alarm": "告警器状态",
    "Alarm Control": "告警器控制",
    "Allow Boot with Preserved Cache": "允许带保留缓存启动",
    "Allow Ctrl Encryption": "允许控制器加密",
    "Allow Mixed Redundancy on Array": "允许阵列使用混合冗余",
    "Auto Enhanced Import": "自动增强导入",
    "Auto Rebuild": "自动重建",
    "Auto detect BackPlane": "自动检测背板",
    "BBU": "BBU",
    "BGI Rate": "BGI 速率",
    "BGI Rate ": "BGI 速率",
    "BIOS Enumerate VDs": "BIOS 枚举 VD 数量",
    "Backend Port Count": "后端端口数",
    "BatteryFRU": "电池 FRU",
    "Battery Warning": "电池警告",
    "Base Algorithm": "基础算法",
    "Block SSD Write Disk Cache Change": "阻止变更 SSD 写盘缓存",
    "Boot Agent": "启动代理",
    "Bootloader Version": "Bootloader 版本",
    "BreakMirror RAID Support": "BreakMirror RAID 支持模式",
    "CC Rate": "CC 速率",
    "CPLD Version": "CPLD 版本",
    "Cache When BBU Bad": "BBU 异常时启用写缓存",
    "CacheVault Flash Size": "CacheVault Flash 容量",
    "Cached IO": "Cached IO",
    "Capability": "能力",
    "Certificate Algorithms": "证书算法",
    "ChipRevision": "芯片修订版",
    "Cluster Active": "集群活动状态",
    "Cluster Permitted": "允许集群",
    "Cluster Support": "集群支持",
    "Coercion Mode": "强制容量模式",
    "Configured": "已配置",
    "Controller in Hard Secure Mode": "控制器处于硬安全模式",
    "Controller in Soft Secure Mode": "控制器处于软安全模式",
    "Ctrl temperature(Degree Celsius)": "控制器温度 (°C)",
    "Ctrl-M Version": "Ctrl-M 版本",
    "Current Personality": "当前控制器模式",
    "Current Size of CacheCade (GB)": "当前 CacheCade 容量 (GB)",
    "Current Size of FW Cache (MB)": "当前固件缓存容量 (MB)",
    "Current": "当前值",
    "Dedicated Hot Spare": "支持专用热备",
    "Dedicated HotSpares Limited": "专用热备数量受限",
    "Default spin down time (mins)": "默认磁盘停转时间 (分钟)",
    "Default": "默认值",
    "Delay Among Spinup Groups (sec)": "磁盘起转组间延迟 (秒)",
    "Delay during POST": "POST 延迟 (秒)",
    "Deny CC": "禁止 CC",
    "Deny Clear": "禁止清除",
    "Deny Force Failed": "禁止强制标记 Failed",
    "Deny Force Good/Bad": "禁止强制标记 Good/Bad",
    "Deny Locate": "禁止定位",
    "Deny Missing Replace": "禁止 Missing 替换",
    "Deny SCSI Passthrough": "禁止 SCSI 直通",
    "Deny SMP Passthrough": "禁止 SMP 直通",
    "Deny STP Passthrough": "禁止 STP 直通",
    "Direct PD Mapping": "直接 PD 映射",
    "Domain Id": "域 ID",
    "Drive Coercion Mode": "磁盘强制容量模式",
    "Dirty LED Shows Drive Activity": "Dirty LED 显示磁盘活动",
    "Disable Join Mirror": "禁用 Join Mirror",
    "Disable Online Controller Reset": "禁用在在线控制器复位",
    "Disable Online PFK Change": "禁用在在线 PFK 变更",
    "Disable Puncturing": "禁用 Puncturing",
    "DisableHII": "禁用 HII",
    "Enable BIOS": "启用 BIOS",
    "Enable Ctrl-R": "启用 Ctrl-R",
    "Enable JBOD": "启用 JBOD",
    "Enable LDBBM": "启用 LDBBM",
    "Enable LED Header": "启用 LED 接口",
    "Enable PreBoot CLI": "启用 PreBoot CLI",
    "Enable SCSI Unmap": "启用 SCSI Unmap",
    "Enable Shield State": "启用 Shield State",
    "Enable Snapdump": "启用 Snapdump",
    "Enable SystemPD": "启用 SystemPD",
    "Enable Web BIOS": "启用 WebBIOS",
    "EnableCrashDump": "启用 CrashDump",
    "EnableLDBBM": "启用 LDBBM",
    "Enterprise Key management": "企业密钥管理 (EKM)",
    "ECC Bucket Leak Rate (hrs)": "ECC Bucket 泄漏率 (小时)",
    "ECC Bucket Size": "ECC Bucket 大小",
    "Expose Enclosure Devices": "向系统暴露背板设备",
    "Extended LD": "扩展 LD",
    "FDE Drive Mix Support": "FDE 磁盘混用支持",
    "FW and Event Time in GMT": "固件和事件时间采用 GMT",
    "FW Package Build": "固件包版本",
    "FW Version": "固件版本",
    "Flash Size": "Flash 容量",
    "Flush Time(Default)": "刷写时间 (默认)",
    "Force Offline": "允许强制离线",
    "Force Online": "允许强制在线",
    "Force Rebuild": "允许强制重建",
    "Foreign Config Import": "支持外来配置导入",
    "Front End Port Count": "前端端口数",
    "Global Hot Spares": "支持全局热备",
    "Headless Mode": "无头模式",
    "Hash Algorithm": "哈希算法",
    "ID": "ID",
    "Image name": "映像名称",
    "IO Policy": "IO 策略",
    "Inactivity Print": "无活动打印",
    "JBOD Drives": "JBOD 磁盘数量",
    "Key Update Pending": "密钥更新待生效",
    "LED Show Drive Activity": "LED 显示磁盘活动",
    "MPT Version": "MPT 版本",
    "Maintain PD Fail History": "保留 PD 故障历史",
    "Max Arms Per VD": "每个 VD 最大 Arm 数",
    "Max Arrays": "最大阵列数",
    "Max Chained Enclosures": "最大级联背板数",
    "Max Configurable CacheCade Size(GB)": "可配置 CacheCade 最大容量 (GB)",
    "Max Data Transfer Size": "最大数据传输大小",
    "Max Drives to Spinup at One Time": "单次最大磁盘起转数",
    "Max Number of VDs": "最大 VD 数",
    "Max Parallel Commands": "最大并行命令数",
    "Max SGE Count": "最大 SGE 数量",
    "Max Spans Per VD": "每个 VD 最大 Span 数",
    "Max Strip Size": "最大条带大小",
    "Max Strips PerIO": "每次 IO 最大条带数",
    "Max Transportable DGs": "最大可迁移磁盘组数",
    "Max VD per array": "每个阵列最大 VD 数",
    "Maximum Controller Nodes": "最大控制器节点数",
    "Maximum number of direct attached drives to spin up in 1 min": "每分钟最大直连磁盘起转数",
    "Measurement Algorithms": "度量算法",
    "Min Strip Size": "最小条带大小",
    "Mix in Enclosure": "背板内磁盘混用",
    "Mix of SAS/SATA of HDD type in VD": "VD 内 HDD 的 SAS/SATA 混用",
    "Mix of SAS/SATA of SSD type in VD": "VD 内 SSD 的 SAS/SATA 混用",
    "Mix of SSD/HDD in VD": "VD 内 SSD/HDD 混用",
    "NCQ": "NCQ",
    "NVRAM Size": "NVRAM 容量",
    "Name": "名称",
    "Number of Certificate algorithm records": "证书算法记录数",
    "Number of Measurement Algorithm Records": "度量算法记录数",
    "NVMe thermal poll Interval": "NVMe 温度轮询间隔",
    "On Board Expander": "板载 Expander",
    "On Board Memory Size": "板载内存容量",
    "PCI Slot Number": "PCI 插槽号",
    "PSOC Version": "PSOC 版本",
    "Patrol Read Rate": "巡检速率",
    "Peer Controller Status": "对端控制器状态",
    "Pending Images in Flash": "Flash 中待生效映像",
    "Performance Metrics": "性能指标",
    "Phy Polarity": "PHY 极性",
    "Phy PolaritySplit": "PHY 极性与拆分",
    "Point In Time Progress": "时间点进度",
    "Power Saving option": "节能选项",
    "Power Savings": "节能",
    "Policies Table": "策略表",
    "Policy": "策略",
    "RAID Level Supported": "支持的 RAID 级别",
    "ROC temperature(Degree Celsius)": "ROC 温度 (°C)",
    "Read Policy": "读策略",
    "Read cache bypass enabled for Parity RAID LDs": "奇偶校验 RAID LD 启用读缓存绕过",
    "Read cache bypass enabled for Parity RAID LDs ": "奇偶校验 RAID LD 启用读缓存绕过",
    "Real Time Scheduler": "实时调度器",
    "Rebuild Rate": "重建速率",
    "Reorder Host Requests": "重排主机请求",
    "Reconstruct Rate": "重构速率",
    "Reconstruction": "支持重构",
    "Remaining Secure Boot Key Slots": "剩余安全启动密钥槽位",
    "Restore Hot Spare on Insertion": "插入磁盘时恢复热备",
    "Revertible Hot Spares": "可恢复热备",
    "Restore HotSpare on Insertion": "插入时恢复热备",
    "SAS Disable": "禁用 SAS",
    "SBR Version": "SBR 版本",
    "SMART Mode": "SMART 模式",
    "Safe ID": "Safe ID",
    "Secure Boot Enabled": "已启用安全启动",
    "Security Protocol": "安全协议",
    "Security Key Assigned": "已分配安全密钥",
    "Self Diagnostic": "自诊断",
    "Serial Debugger": "串口调试",
    "Set Power State For Cfg": "按配置设置电源状态",
    "Slot Group count": "槽位组数量",
    "Slot count": "槽位数量",
    "SlotGroup No": "槽位组编号",
    "Snapshot Enabled": "快照已启用",
    "Spanning": "支持 Spanning",
    "Spin Down Mode": "磁盘停转模式",
    "Stop BIOS on Error": "出错时停止 BIOS",
    "Specification": "规格",
    "SmartPoll Interval for DirectAttached": "直连磁盘 SMART 轮询间隔",
    "Supported Drive FW Download Chunk Size": "磁盘固件下载分块大小",
    "Supported Drives": "支持的磁盘类型",
    "Temperature Sensor for Controller": "控制器温度传感器",
    "Temperature Sensor for ROC": "ROC 温度传感器",
    "Time taken to detect CME": "CME 检测时间",
    "Topology Type": "拓扑类型",
    "Total Locked Foreign PDs": "已锁定外来 PD 数",
    "Total foreign dirve groups": "外来磁盘组总数",
    "Total foreign Drive Groups": "外来磁盘组总数",
    "TPM": "TPM",
    "TTY Log In Flash": "在 Flash 中保存 TTY 日志",
    "Treat Single span R1E as R10": "将单 Span R1E 视为 R10",
    "Un-Certified Hard Disk Drives": "未认证硬盘处理方式",
    "Upgradable CPLD": "CPLD 可升级",
    "Upgradable PSOC": "PSOC 可升级",
    "Upgrade Key": "升级密钥",
    "Use drive activity for locate": "使用磁盘活动指示灯定位",
    "VD PowerSave Policy": "VD 节能策略",
    "Version": "版本",
    "Write Policy": "写策略",
    "ZCR Config": "ZCR 配置",
    "Zero Based Enclosure Enumeration": "背板从 0 开始编号",
    "Available Config": "可用配置",
    "BBU Learn": "BBU 学习",
    "Cache Cade Virtual Drives": "CacheCade 虚拟盘",
    "Cachevault Learn": "CacheVault 学习信息",
    "Clear Sequence Number": "清除序号",
    "CLI Version": "CLI 版本",
    "Connector Mode Info": "连接器模式信息",
    "ContainsCertificate": "包含证书",
    "Controller Properties": "控制器属性",
    "Controller Time": "控制器时间",
    "Current Controller Date/Time": "控制器时间",
    "Current Controller Date/time": "控制器时间",
    "Current System Date/time": "系统时间",
    "Current Config": "当前配置",
    "Current OOB Info": "当前 OOB 信息",
    "DG Drive LIST": "磁盘组成员列表",
    "Default OOB Info": "默认 OOB 信息",
    "Detailed Status": "详细状态",
    "Device_Type": "设备类型",
    "Diag Buffer": "诊断缓冲区",
    "Drive": "磁盘",
    "Event Data": "事件数据",
    "Event Info": "事件信息",
    "Event Qualifier": "事件限定符",
    "Event Trigger Information": "事件触发信息",
    "Event Value": "事件值",
    "Failed NVMe Devices": "失败的 NVMe 设备",
    "FOREIGN PREVIEW": "外来配置预览",
    "FREE SPACE DETAILS": "可用空间明细",
    "Foreign PD List": "外来 PD 列表",
    "Foreign Topology": "外来配置拓扑",
    "Foreign VD List": "外来 VD 列表",
    "GasGaugeStatus": "电量计状态",
    "HtbProperties": "热备属性",
    "IOC LogInfo": "IOC 日志信息",
    "IOC Status": "IOC 状态",
    "Lane Info": "Lane 信息",
    "Lane No": "Lane 编号",
    "LaneInformation": "Lane 信息",
    "LaneNo": "Lane 编号",
    "LaneSpeed": "Lane 速率",
    "Link Configuration": "链路配置",
    "Link No": "链路编号",
    "Message": "消息",
    "Mfg. Date": "制造日期",
    "Mode": "模式",
    "Mux Info": "Mux 信息",
    "Needs Re-hosting": "需要重新托管",
    "Newest Sequence Number": "最新序号",
    "Next Learn": "下次学习",
    "Oldest Sequence Number": "最早序号",
    "Operating system": "操作系统",
    "Operation": "操作",
    "PCIE Link Event Info": "PCIe 链路事件信息",
    "PCIe Event Counters": "PCIe 事件计数",
    "PcieLinkEventInfo": "PCIe 链路事件信息",
    "Pending Config": "待生效配置",
    "Phy Error Counters": "PHY 错误计数",
    "Phy Info": "PHY 信息",
    "Phy No": "PHY 编号",
    "PhyInfo": "PHY 信息",
    "PhyNo": "PHY 编号",
    "Port Number": "端口编号",
    "Premium Feature Key": "高级功能密钥",
    "Product Name": "产品名称",
    "Re-host Information": "重新托管信息",
    "Reboot Sequence Number": "重启序号",
    "SAS Event Counters": "SAS 事件计数",
    "SASLinkSpeed": "SAS 链路速率",
    "Shutdown Sequence Number": "关机序号",
    "Slot Status Details": "槽位状态明细",
    "SlotGroup": "槽位组",
    "SnapDump Details": "SnapDump 明细",
    "SnapDump Properties": "SnapDump 属性",
    "Snapdump Size": "SnapDump 大小",
    "Snapdump time": "SnapDump 时间",
    "Status Code": "状态码",
    "System Time": "系统时间",
    "Temp": "温度",
    "Test Link State": "链路状态测试",
    "TestLinkState": "链路状态测试",
    "Time Remaining": "剩余时间",
    "Total Cache Cade Virtual Drives": "CacheCade 虚拟盘总数",
    "Total Cached Drives": "缓存磁盘总数",
    "Total Drive Count": "磁盘总数",
    "Total Foreign PDs": "外来 PD 总数",
    "Total Free Slots": "空闲槽位总数",
    "Total Slot Count": "槽位总数",
    "Total VD Count": "VD 总数",
    "Trigger Information": "触发信息",
    "UN-CONFIGURED DRIVE LIST": "未配置磁盘列表",
    "Unconfigured Drive Count": "未配置磁盘数",
    "Vendor": "厂商",
    "Wwid": "WWID",
    "Correctable": "可纠正",
    "Uncorrectable": "不可纠正",
    "Curr": "当前值",
    "CurrSpeed": "当前速率",
    "Dflt": "默认",
    "Enbl": "启用",
    "FSpace": "可用空间",
    "FreSpc": "可用空间",
    "MaxAHCIDev": "最大 AHCI 设备数",
    "MaxLD": "最大 LD 数",
    "MaxPCIeDev": "最大 PCIe 设备数",
    "MaxPacketSize": "最大数据包大小",
    "MaxPayloadSize": "最大负载大小",
    "MaxPhyDrv": "最大物理盘数",
    "MaxSpeed": "最大速率",
    "NoVDs": "无 VD",
    "Optm": "最优",
    "Pend": "待生效",
    "RepInProg": "重建进行中",
    "SupSpeed": "支持速率",
    "WBSup": "支持回写",
    "Adv S/W Opt": "高级软件选项",
    "Arr": "阵列",
    "BIOS Version": "BIOS 版本",
    "Cmp": "比较",
    "Conn": "连接",
    "Consist": "一致性",
    "Ctrl": "控制器",
    "Msg": "消息",
}



CONTROLLER_FEATURE_CN = {
    "AES Encryption Algorithm": "AES 加密算法",
    "Allowed Operations": "允许的操作",
    "Boot Time PFK Change": "启动时 PFK 变更",
    "Breakmirror": "BreakMirror",
    "CPLDUpdate": "CPLD 更新",
    "Clear Snapdump": "清除 Snapdump",
    "Config Page Model": "配置页面模式",
    "Ctrl Info Extended": "扩展控制器信息",
    "Debug Queue": "调试队列",
    "Degraded Media": "降级介质",
    "Diagnostic results": "诊断结果",
    "DisableImmediateIO": "禁用 Immediate IO",
    "Drive Crypto Erase": "磁盘加密擦除",
    "Drive FW Download Mask": "磁盘固件下载掩码",
    "Drive Makers Authority": "磁盘厂商权限",
    "DrvActivityLEDSetting": "磁盘活动 LED 设置",
    "Dual Fw Image": "双固件映像",
    "EKM": "EKM",
    "Emergency Spares": "紧急热备",
    "Emulated Drives": "模拟磁盘",
    "Enclosure Enumeration": "背板枚举",
    "Encrypted MFC": "加密 MFC",
    "Enhanced Foreign Import": "增强外来配置导入",
    "Ext Enclosure": "扩展背板",
    "Extended Controller Property": "扩展控制器属性",
    "Extended Drive performance Monitoring": "扩展磁盘性能监控",
    "Extended Sanitize": "扩展 Sanitize",
    "FW Triggered Snapdump": "固件触发的 Snapdump",
    "FastPath": "FastPath",
    "FlushWriteVerify": "Flush Write Verify",
    "Force Personality Change": "强制变更控制器模式",
    "ForceFlash": "强制刷写",
    "ForceTo512e": "强制 512e",
    "IButton less": "无 iButton",
    "Inactivity Print": "无活动打印",
    "JBOD": "JBOD",
    "JBOD Write cache": "JBOD 写缓存",
    "LDPI Type1": "LDPI Type1",
    "LDPI Type2": "LDPI Type2",
    "LDPI Type3": "LDPI Type3",
    "Lane DeviceType": "Lane 设备类型",
    "Lane current speed": "Lane 当前速率",
    "Large QD Support": "大队列深度支持",
    "LargeIOSupport": "大 IO 支持",
    "Ld BBM Info": "LD BBM 信息",
    "Least Latency Mode": "最低延迟模式",
    "Maintenance Mode": "维护模式",
    "Max Rate SATA": "最大 SATA 速率",
    "Multipath": "多路径",
    "NVMe Init Error Device ConnectorIndex": "NVMe 初始化错误设备 ConnectorIndex",
    "NVMe Repair": "NVMe 修复",
    "NVMe Thermal Poll": "NVMe 温度轮询",
    "NVMe Width": "NVMe 宽度",
    "None Mode Params": "None 模式参数",
    "Odd & Even Drive count in RAID1E": "RAID1E 奇数/偶数磁盘数量",
    "OnDemand Snapdump": "按需 Snapdump",
    "PCIe PERST override": "PCIe PERST 覆盖",
    "PCIe Reference Clock override": "PCIe 参考时钟覆盖",
    "PFK": "PFK",
    "PHY current speed": "PHY 当前速率",
    "PI": "PI",
    "PSOC Part Information": "PSOC 部件信息",
    "PSOC Update": "PSOC 更新",
    "Parallel FW Update": "并行固件更新",
    "Parity Read Cache Bypass": "奇偶校验读缓存绕过",
    "Perf Tuning": "性能调优",
    "Phy State Control": "PHY 状态控制",
    "Physical Link Speed": "物理链路速率",
    "Platform Security": "平台安全",
    "Power State": "电源状态",
    "Powersave Max With Cache": "带缓存的最大节能",
    "Report Delay OCR Range": "报告延迟 OCR 范围",
    "Reset Now": "立即复位",
    "SMP Passthru with Port Number": "带端口号的 SMP 直通",
    "SRIOV Options": "SR-IOV 选项",
    "SSC Association": "SSC 关联",
    "SSC WriteBack": "SSC 回写",
    "SSD PatrolRead": "SSD 巡检",
    "SSD Wear Gauge": "SSD 磨损指标",
    "Sanitize": "Sanitize",
    "Secure Boot": "安全启动",
    "Security": "安全功能",
    "SecurityonJBOD": "JBOD 安全功能",
    "Sesmonitoring": "SES 监控",
    "Set Link Speed": "设置链路速率",
    "Shield State": "Shield State",
    "Slow array threshold calculation": "慢阵列阈值计算",
    "Smart Poll Interval for DirectAttached": "直连磁盘 SMART 轮询间隔",
    "SnapDump Preboot Trace Buffer Toggle": "SnapDump 预启动跟踪缓冲区切换",
    "Snapdump": "Snapdump",
    "Start of day PL log capture": "每日起始 PL 日志捕获",
    "Suspend Resume BG ops": "挂起/恢复后台操作",
    "SystemPD": "SystemPD",
    "T10 Power State": "T10 电源状态",
    "Target ID Reuse": "Target ID 重用",
    "Temperature": "温度",
    "Third Party Drive Lock Status": "第三方磁盘锁定状态",
    "Uneven span": "非均匀 Span",
    "Unrecovered Medium Error Count": "未恢复介质错误计数",
    "VD Cachebypass": "VD 缓存绕过",
    "VD Hide": "隐藏 VD",
    "VD Scsi Unmap": "VD SCSI Unmap",
    "VD discardCacheDuringLDDelete": "删除 LD 时丢弃 VD 缓存",
    "VolatileKey": "易失性密钥",
    "Write Buffer 16": "16 字节写缓冲",
    "Write Journal Pinning": "写日志固定",
    "discardCacheDuringLDDelete": "删除 LD 时丢弃缓存",
    "more than 8 Phys": "多于 8 个 PHY",
    "the OCE without adding drives": "无需增加磁盘执行 OCE",
}



CONTROLLER_PHRASE_CN = {
    "Virtual Drives": "虚拟盘",
    "Physical Drives": "物理盘",
    "Drive Groups": "磁盘组",
    "Foreign Drive Groups": "外来磁盘组",
    "Foreign Drives": "外来磁盘",
    "Foreign PDs": "外来 PD",
    "Foreign PD": "外来 PD",
    "Drive Firmware": "磁盘固件",
    "Firmware Download": "固件下载",
    "Link Configuration": "链路配置",
    "Link Status": "链路状态",
    "Power State": "电源状态",
    "Temperature Sensor": "温度传感器",
    "Controller": "控制器",
    "Configuration": "配置",
    "Information": "信息",
    "Properties": "属性",
    "Property": "属性",
    "Preservation": "保留",
    "Diagnostics": "诊断",
    "Diagnostic": "诊断",
    "Sequence Number": "序号",
    "Status": "状态",
    "Details": "明细",
    "Count": "数量",
    "Time": "时间",
    "Speed": "速率",
    "Link": "链路",
    "Power": "电源",
    "Temperature": "温度",
    "Firmware": "固件",
    "Cache": "缓存",
    "Virtual Drive": "虚拟盘",
    "Physical Drive": "物理盘",
    "Drives": "磁盘",
    "Drive": "磁盘",
    "Slots": "槽位",
    "Slot": "槽位",
    "Events": "事件",
    "Event": "事件",
    "Errors": "错误",
    "Error": "错误",
    "Learn": "学习",
    "Current": "当前",
    "Default": "默认",
    "Pending": "待生效",
    "Available": "可用",
    "Newest": "最新",
    "Oldest": "最早",
    "Next": "下次",
    "Total": "总计",
    "Maximum": "最大",
    "Minimum": "最小",
    "Mode": "模式",
    "Type": "类型",
    "Code": "代码",
    "Message": "消息",
    "Operation": "操作",
    "Re-host": "重新托管",
    "hosting": "托管",
    "System": "系统",
    "Log": "日志",
    "Device": "设备",
    "Devices": "设备",
    "Port": "端口",
    "Number": "编号",
    "Access": "访问",
    "Description": "描述",
    "Method": "方法",
    "Result": "结果",
    "Row": "行",
    "Value": "值",
    "Size": "容量",
    "State": "状态",
    "Sealed": "已封装",
    "Empty": "空",
    "Retention": "保留",
    "New": "新",
    "Requested": "请求",
    "Packet": "数据包",
    "Payload": "负载",
    "Set": "设置",
    "Prop": "属性",
    "Data": "数据",
    "Buffer": "缓冲区",
    "Queue": "队列",
    "Max": "最大",
    "Min": "最小",
    "Enable": "启用",
    "Disable": "禁用",
    "Supported": "支持",
    "Width": "宽度",
    "Thermal": "温度",
    "Poll": "轮询",
    "Interval": "间隔",
    "On Demand": "按需",
    "Is": "是否",
    "Config": "配置",
    "Management": "管理",
    "Monitor": "监控",
    "Monitoring": "监控",
    "Recovery": "恢复",
    "Reserved": "保留",
    "Usage": "使用情况",
    "Bbu": "BBU",
    "Cachevault": "CacheVault",
    "Sas": "SAS",
    "Pcie": "PCIe",
    "Nvme": "NVMe",
    "Ioc": "IOC",
    "Phy": "PHY",
    "Vd": "VD",
    "Pd": "PD",
    "Dev": "设备",
    "Fw": "固件",
    "No": "无",
    "VDs": "VD",
    "Version": "版本",
    "Boot": "启动",
    "Info": "信息",
    "Feature": "功能",
    "Unknown": "未知",
    "Hardware": "硬件",
    "Software": "软件",
    "Serial": "串行",
    "Attached": "连接",
    "Identifier": "标识",
    "Capability": "能力",
    "Threshold": "阈值",
    "Limit": "限制",
    "Level": "级别",
    "Policy": "策略",
    "Integrated": "集成",
    "Physical": "物理",
    "Logical": "逻辑",
    "Internal": "内部",
    "External": "外部",
    "Host": "主机",
    "Peer": "对端",
    "Primary": "主",
    "Secondary": "次",
    "Request": "请求",
    "Response": "响应",
    "Command": "命令",
    "Process": "进程",
    "Progress": "进度",
    "Download": "下载",
    "Upload": "上传",
    "Update": "更新",
    "Remaining": "剩余",
}



def normalize_controller_key(text):
    text = re.sub(r"[\s_\-]+", " ", str(text).strip())
    text = re.sub(r"[.:]+$", "", text)
    return text.lower()



CONTROLLER_NORMALIZED_CN = {}
for _mapping in (CONTROLLER_SECTION_CN, CONTROLLER_PROP_CN):
    for _source, _translated in _mapping.items():
        CONTROLLER_NORMALIZED_CN.setdefault(
            normalize_controller_key(_source), _translated)



PROP_NORMALIZED_CN = {
    normalize_controller_key(source): translated
    for source, translated in PROP_CN.items()
}



CONTROLLER_PHRASE_MAP = {
    source.casefold(): translated
    for source, translated in CONTROLLER_PHRASE_CN.items()
}



CONTROLLER_PHRASE_RE = re.compile(
    r"(?<![A-Za-z0-9])(?:"
    + "|".join(
        re.escape(source)
        for source in sorted(CONTROLLER_PHRASE_CN, key=len, reverse=True))
    + r")(?![A-Za-z0-9])",
    re.IGNORECASE,
)



def tr_prop(k):
    return PROP_CN.get(k, k)



@functools.lru_cache(maxsize=2048)
def translate_controller_terms(text):
    result = re.sub(r"[\s_]+", " ", str(text).strip())
    result = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", result)
    result = CONTROLLER_PHRASE_RE.sub(
        lambda m: CONTROLLER_PHRASE_MAP.get(m.group(0).casefold(), m.group(0)),
        result)
    result = result.replace("-", " ")
    result = re.sub(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])", "", result)
    return re.sub(r"\s+", " ", result).strip()



@functools.lru_cache(maxsize=2048)
def tr_controller_prop(key):
    text = str(key).strip()
    if text in CONTROLLER_PROP_CN:
        return CONTROLLER_PROP_CN[text]
    normalized = normalize_controller_key(text)
    if normalized in CONTROLLER_NORMALIZED_CN:
        return CONTROLLER_NORMALIZED_CN[normalized]
    if normalized in PROP_NORMALIZED_CN:
        return PROP_NORMALIZED_CN[normalized]
    for prefix, translated in (
            ("Support ", "支持 "), ("Deny ", "禁止 "),
            ("Force ", "强制 "), ("Enable ", "启用 "), ("Disable ", "禁用 "),
            ("Max ", "最大 "), ("Min ", "最小 "), ("Total ", "总计 "),
            ("Current ", "当前 "), ("Default ", "默认 "), ("Pending ", "待生效 "),
            ("Available ", "可用 "), ("Newest ", "最新 "), ("Oldest ", "最早 "),
            ("Next ", "下次 ")):
        if text.startswith(prefix):
            feature = text[len(prefix):]
            translated_feature = CONTROLLER_FEATURE_CN.get(
                feature, translate_controller_terms(feature))
            combined = translated + translated_feature
            return re.sub(
                r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])", "", combined)
    direct = tr_prop(text)
    if direct != text:
        return direct
    return translate_controller_terms(text)
