"""硬件自动检测：GPU(nvidia-smi/rocm-smi/Windows CIM)、CPU、内存、硬盘。纯标准库。"""
import os, platform, re, shutil, subprocess

def _run(cmd, timeout=8):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.stdout.strip() if r.returncode == 0 else ""
    except Exception:
        return ""

def _gpus_nvidia():
    out = _run(["nvidia-smi", "--query-gpu=name,memory.total,memory.free,driver_version",
                "--format=csv,noheader,nounits"])
    gpus = []
    for line in out.splitlines():
        p = [x.strip() for x in line.split(",")]
        if len(p) >= 2:
            gpus.append({"name": p[0], "vendor": "NVIDIA", "backend": "cuda",
                         "vram_gb": round(float(p[1]) / 1024, 1),
                         "vram_free_gb": round(float(p[2]) / 1024, 1) if len(p) > 2 else None,
                         "driver": p[3] if len(p) > 3 else ""})
    return gpus

def _gpus_rocm():
    out = _run(["rocm-smi", "--showproductname", "--showmeminfo", "vram"])
    if not out:
        return []
    name = re.search(r"Card series:\s*(.+)", out)
    total = re.search(r"VRAM Total Memory \(B\):\s*(\d+)", out)
    return [{"name": name.group(1).strip() if name else "AMD GPU", "vendor": "AMD",
             "backend": "vulkan",
             "vram_gb": round(int(total.group(1)) / 2**30, 1) if total else None}]

_VIRTUAL = ("virtual", "gameviewer", "parsec", "remote display", "basic display",
            "microsoft basic", "idd", "spacedesk", "duet", "usbmmidd", "citrix", "vmware", "virtualbox")

def _reg_vram():
    """注册表读真实显存: HardwareInformation.qwMemorySize (REG_QWORD 或 8字节 REG_BINARY)。"""
    reg = {}
    try:
        import winreg
        base = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base) as k:
            i = 0
            while True:
                try:
                    sub = winreg.EnumKey(k, i); i += 1
                except OSError:
                    break
                if not re.fullmatch(r"\d{4}", sub):
                    continue
                try:
                    with winreg.OpenKey(k, sub) as sk:
                        try:
                            name, _ = winreg.QueryValueEx(sk, "DriverDesc")
                        except OSError:
                            continue
                        vram = 0
                        for key in ("HardwareInformation.qwMemorySize",
                                    "HardwareInformation.MemorySize"):
                            try:
                                v, _ = winreg.QueryValueEx(sk, key)
                            except OSError:
                                continue
                            if isinstance(v, (bytes, bytearray)):
                                v = int.from_bytes(v[:8].ljust(8, b"\0"), "little")
                            if isinstance(v, int) and v > vram:
                                vram = v
                        if name and vram:
                            reg[name.strip().lower()] = max(reg.get(name.strip().lower(), 0), vram)
                except OSError:
                    continue
    except Exception:
        pass
    return reg

def _gpus_windows():
    if platform.system() != "Windows":
        return []
    ps = ("Get-CimInstance Win32_VideoController | "
          "Select-Object Name,AdapterRAM | ConvertTo-Json -Compress")
    out = _run(["powershell", "-NoProfile", "-Command", ps], timeout=15)
    reg = _reg_vram()
    gpus = []
    try:
        import json
        data = json.loads(out) if out else []
        if isinstance(data, dict):
            data = [data]
        for d in data:
            name = (d.get("Name") or "GPU").strip()
            low = name.lower()
            if any(v in low for v in _VIRTUAL):
                continue
            vendor = ("NVIDIA" if any(x in low for x in ("nvidia", "geforce", "rtx", "gtx", "quadro"))
                      else "AMD" if any(x in low for x in ("amd", "radeon", "rx "))
                      else "Intel" if "intel" in low else "Unknown")
            # 注册表名可能与 CIM 名不完全一致, 做包含匹配兜底
            rv = reg.get(low, 0)
            if not rv:
                for rn, v in reg.items():
                    if rn in low or low in rn:
                        rv = max(rv, v)
            ram = max(d.get("AdapterRAM") or 0, rv)
            gpus.append({"name": name, "vendor": vendor,
                         "backend": "cuda" if vendor == "NVIDIA" else "vulkan",
                         "vram_gb": round(ram / 2**30, 1) if ram else None,
                         "note": "" if rv else "显存为下限参考"})
    except Exception:
        pass
    gpus.sort(key=lambda g: g.get("vram_gb") or 0, reverse=True)
    return gpus

def _cpu():
    name = platform.processor() or platform.machine()
    if platform.system() == "Windows":
        out = _run(["powershell", "-NoProfile", "-Command",
                    "(Get-CimInstance Win32_Processor).Name"], timeout=15)
        name = out or name
    elif platform.system() == "Linux":
        try:
            for line in open("/proc/cpuinfo", encoding="utf-8", errors="ignore"):
                if line.startswith("model name"):
                    name = line.split(":", 1)[1].strip(); break
        except Exception:
            pass
    return {"name": name, "cores_logical": os.cpu_count(),
            "arch": platform.machine()}

def _ram_gb():
    if platform.system() == "Windows":
        out = _run(["powershell", "-NoProfile", "-Command",
                    "(Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory"], timeout=15)
        try:
            return round(int(out) / 2**30, 1)
        except Exception:
            return None
    if platform.system() == "Linux":
        try:
            for line in open("/proc/meminfo"):
                if line.startswith("MemTotal"):
                    return round(int(line.split()[1]) / 2**20, 1)
        except Exception:
            pass
    try:
        return round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30, 1)
    except Exception:
        return None

def detect():
    gpus = _gpus_nvidia() or _gpus_rocm() or _gpus_windows()
    disk = shutil.disk_usage(os.path.expanduser("~"))
    hw = {"os": f"{platform.system()} {platform.release()}",
          "cpu": _cpu(), "ram_gb": _ram_gb(), "gpus": gpus,
          "disk_free_gb": round(disk.free / 2**30, 1),
          "disk_total_gb": round(disk.total / 2**30, 1)}
    hw["recommendations"] = recommend(hw)
    hw["suggested_backend"] = gpus[0]["backend"] if gpus else "cpu"
    return hw

# 档位: (参数量B, Q4_K_M 大致体积GB, 说明)
_TIERS = [
    (1.5, 1.0, "轻量聊天/分类"), (3, 2.0, "日常问答"), (7, 4.7, "主流甜点档"),
    (8, 5.2, "Llama/Qwen 8B 级"), (14, 9.0, "代码与推理更强"),
    (32, 20.0, "接近云端中档"), (70, 43.0, "旗舰级，需大显存/内存分层"),
]

def recommend(hw):
    vram = max([g.get("vram_gb") or 0 for g in hw["gpus"]], default=0)
    ram = hw.get("ram_gb") or 8
    usable_vram = max(vram - 1.0, 0)          # 给系统/桌面留 1GB
    usable_ram = max(ram - 4.0, 0)            # 给系统留 4GB
    recs = []
    for params, size, desc in _TIERS:
        if size <= usable_vram:
            fit, place = "流畅", "全显存"
            tok = round(220 / params * (1.6 if vram >= 12 else 1.0)) if params else 0
        elif size <= usable_vram + usable_ram * 0.8:
            fit, place = "可跑(分层)", "显存+内存"
            tok = round(60 / params)
        elif size <= usable_ram:
            fit, place = "勉强(CPU)", "内存/CPU"
            tok = round(28 / params)
        else:
            fit, place, tok = "不推荐", "放不下", 0
        recs.append({"params_b": params, "quant": "Q4_K_M", "size_gb": size,
                     "desc": desc, "fit": fit, "placement": place,
                     "est_tok_s": max(tok, 1) if tok else 0})
    best = [r for r in recs if r["fit"] == "流畅"]
    return {"vram_gb": vram, "ram_gb": ram, "tiers": recs,
            "best_params_b": best[-1]["params_b"] if best else None,
            "note": "tok/s 为粗略估算，实际取决于显卡带宽、上下文长度与量化方式"}
