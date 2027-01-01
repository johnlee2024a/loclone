"""扫描电脑上已有的 GGUF 模型（LocModel / LM Studio / Ollama / 散落的 models 目录），
解析参数量/量化，按显存标注适配，并给出自动启动参数（ngl / 上下文）。纯标准库。"""
import json, os, platform, re, string, time

# 常见模型存放位置（相对主目录）；不存在的自动跳过
_HOME_SUBDIRS = [
    ".lmstudio/models",                 # LM Studio（新版）
    ".cache/lm-studio/models",          # LM Studio（旧版）
    "AppData/Local/LMStudio/models",
    "AppData/Roaming/LMStudio/models",
    ".ollama/models",                   # Ollama（blobs 无 .gguf 后缀，单独处理）
    "LocModel/models", "locmodel/models",
    "AppData/Local/LocModel/models",
    "AppData/Roaming/LocModel/models",
    "Documents/LocModel/models",
    "models", "Models", "GGUF", "gguf",
    "Downloads/models",
]
# 各盘根目录下常见的模型目录名
_DRIVE_SUBDIRS = ["models", "Models", "GGUF", "LocModel/models",
                  "LMStudio/models", "lmstudio/models", "ollama/models"]

_QUANT_RE = re.compile(
    r"(IQ\d(?:_[A-Z0-9]+)*|Q\d(?:_[A-Z0-9]+)*|F32|F16|BF16|MXFP4(?:_MOE)?)",
    re.IGNORECASE)
_PARAMS_RE = re.compile(r"(?<![\d.])(\d+(?:\.\d+)?)\s*[Bb](?![a-zA-Z])")
_SPLIT_RE = re.compile(r"-(\d{5})-of-(\d{5})\.gguf$", re.IGNORECASE)


def candidate_dirs(cfg):
    """汇总要扫描的目录：自定义目录优先，其次常见位置、各盘根目录。"""
    dirs, seen = [], set()

    def add(p, source):
        if not p:
            return
        p = os.path.expandvars(os.path.expanduser(str(p).strip()))
        key = os.path.normcase(os.path.abspath(p))
        if key not in seen and os.path.isdir(p):
            seen.add(key)
            dirs.append({"dir": p, "source": source})

    for d in cfg.get("scan_dirs") or []:
        add(d, "自定义目录")
    add(cfg.get("models_dir"), "LocClone 模型目录")
    home = os.path.expanduser("~")
    for sub in _HOME_SUBDIRS:
        add(os.path.join(home, *sub.split("/")), _source_name(sub))
    if platform.system() == "Windows":
        for letter in string.ascii_uppercase:
            root = f"{letter}:\\"
            if os.path.isdir(root):
                for sub in _DRIVE_SUBDIRS:
                    add(os.path.join(root, *sub.split("/")), f"{letter} 盘")
    return dirs


def _source_name(sub):
    s = sub.lower()
    if "lmstudio" in s or "lm-studio" in s:
        return "LM Studio"
    if "ollama" in s:
        return "Ollama"
    if "locmodel" in s:
        return "LocModel"
    return "主目录"


def parse_name(name):
    """从文件名推断参数量(B)与量化方式，解析不到返回 None。"""
    stem = re.sub(r"\.gguf$", "", name, flags=re.IGNORECASE)
    quant = None
    m = _QUANT_RE.search(stem)
    if m:
        quant = m.group(1).upper()
    params = None
    # MoE 命名如 30B-A3B：总参数取第一个
    m = _PARAMS_RE.search(stem)
    if m:
        try:
            params = float(m.group(1))
        except ValueError:
            params = None
    return params, quant


def _est_layers(params_b, size_gb):
    """粗估 transformer 层数（用于把显存占比换算成 -ngl 层数）。"""
    if params_b:
        for p, layers in [(1.5, 28), (3, 36), (4, 36), (7, 32), (8, 36),
                          (12, 48), (14, 48), (27, 62), (32, 64), (70, 80)]:
            if params_b <= p:
                return layers
        return 80
    # 没解析出参数量时按体积猜
    return 32 if size_gb <= 6 else 48 if size_gb <= 12 else 64


def fit_and_config(size_gb, params_b, vram_gb, ram_gb):
    """按硬件标注适配，并给出自动启动参数。

    返回 (fit, placement, ngl, ctx)：fit ∈ 全显存/分层/太慢；
    ngl=999 表示全部层进显存，0 表示纯 CPU。
    """
    ctx = 8192
    usable_vram = max((vram_gb or 0) - 1.0, 0)      # 给系统/桌面/KV 缓存留余量
    usable_ram = max((ram_gb or 0) - 4.0, 0)
    if usable_vram and size_gb <= usable_vram:
        return "全显存", "全部放进显存，流畅", 999, ctx
    if usable_vram and size_gb <= usable_vram + usable_ram * 0.8:
        layers = _est_layers(params_b, size_gb)
        frac = usable_vram / size_gb if size_gb else 0
        ngl = max(1, min(layers - 1, int(layers * frac)))
        return "分层", "显存+内存分层，可跑但慢一些", ngl, ctx
    if size_gb <= usable_ram:
        return "太慢", "只能放内存跑 CPU，很慢", 0, ctx
    return "太慢", "显存+内存都放不下，不推荐", 0, ctx


def _entry(path, source, vram_gb, ram_gb, display_name=None):
    try:
        size = os.path.getsize(path)
        m = _SPLIT_RE.search(os.path.basename(path))
        if m:  # 分卷模型按所有分卷总和算体积
            prefix = os.path.basename(path)[:m.start()]
            folder = os.path.dirname(path)
            size = sum(os.path.getsize(os.path.join(folder, f))
                       for f in os.listdir(folder)
                       if f.startswith(prefix) and _SPLIT_RE.search(f))
    except OSError:
        return None
    name = display_name or os.path.basename(path)
    params, quant = parse_name(name)
    size_gb = round(size / 2**30, 2)
    fit, placement, ngl, ctx = fit_and_config(size_gb, params, vram_gb, ram_gb)
    return {"name": name, "path": path, "source": source,
            "size_gb": size_gb, "params_b": params, "quant": quant,
            "fit": fit, "placement": placement,
            "auto": {"gpu_layers": ngl, "ctx": ctx}}


def _ollama_entries(ollama_dir, vram_gb, ram_gb):
    """Ollama 的模型是 models/blobs/sha256-*（无后缀的 GGUF），
    名字要从 models/manifests 里的清单反查 digest。"""
    blobs = os.path.join(ollama_dir, "blobs")
    manifests = os.path.join(ollama_dir, "manifests")
    if not os.path.isdir(blobs):
        return []
    digest_name = {}
    for root, _dirs, files in os.walk(manifests):
        for f in files:
            try:
                with open(os.path.join(root, f), encoding="utf-8") as fh:
                    manifest = json.load(fh)
            except Exception:
                continue
            rel = os.path.relpath(os.path.join(root, f), manifests)
            model_name = rel.replace(os.sep, "/").split("/", 2)[-1].replace("/", ":")
            for layer in manifest.get("layers", []):
                if "model" in (layer.get("mediaType") or ""):
                    digest_name[layer.get("digest", "")] = model_name
    out = []
    for name in os.listdir(blobs):
        path = os.path.join(blobs, name)
        if not os.path.isfile(path):
            continue
        digest = "sha256:" + name[len("sha256-"):] if name.startswith("sha256-") else None
        model_name = digest_name.get(digest)
        if not model_name:
            continue  # 不是模型层（可能是模板/参数等小 blob）
        e = _entry(path, "Ollama", vram_gb, ram_gb, display_name=model_name + ".gguf")
        if e:
            e["name"] = model_name
            out.append(e)
    return out


def scan_models(cfg, hw=None, max_depth=6, time_budget_s=20):
    """扫描所有候选目录，返回模型列表（按体积从大到小）与实际扫过的目录。"""
    if hw is None:
        from . import hardware
        hw = hardware.detect()
    vram = max([g.get("vram_gb") or 0 for g in hw.get("gpus", [])], default=0)
    ram = hw.get("ram_gb") or 0
    deadline = time.time() + time_budget_s
    found, seen_paths, scanned = [], set(), []
    for item in candidate_dirs(cfg):
        base, source = item["dir"], item["source"]
        scanned.append(item)
        if os.path.basename(base) == "models" and os.path.isdir(os.path.join(base, "blobs")) \
                and os.path.isdir(os.path.join(base, "manifests")):
            for e in _ollama_entries(base, vram, ram):
                key = os.path.normcase(os.path.abspath(e["path"]))
                if key not in seen_paths:
                    seen_paths.add(key)
                    found.append(e)
            continue
        for root, dirs, files in os.walk(base):
            if time.time() > deadline:
                break
            depth = os.path.relpath(root, base).count(os.sep)
            if depth >= max_depth:
                dirs[:] = []
            # 跳过明显无关的大目录，避免扫太久
            dirs[:] = [d for d in dirs if d.lower() not in
                       ("node_modules", ".git", "__pycache__", "blobs")]
            for f in files:
                if not f.lower().endswith(".gguf"):
                    continue
                if "mmproj" in f.lower():
                    continue  # 多模态投影器不是主模型
                m = _SPLIT_RE.search(f)
                if m and m.group(1) != "00001":
                    continue  # 分卷只列第一卷，llama.cpp 会自动加载其余
                path = os.path.join(root, f)
                key = os.path.normcase(os.path.abspath(path))
                if key in seen_paths:
                    continue
                seen_paths.add(key)
                e = _entry(path, source, vram, ram)
                if e and e["size_gb"] >= 0.05:  # 过滤掉占位小文件
                    found.append(e)
    found.sort(key=lambda e: -e["size_gb"])
    return {"models": found, "scanned_dirs": scanned,
            "vram_gb": vram, "ram_gb": ram}


def auto_config_for(cfg, model_path, hw=None):
    """给任意 GGUF 路径算自动启动参数（ngl 按显存估算、上下文 8K）。"""
    if hw is None:
        from . import hardware
        hw = hardware.detect()
    vram = max([g.get("vram_gb") or 0 for g in hw.get("gpus", [])], default=0)
    ram = hw.get("ram_gb") or 0
    size_gb = round(os.path.getsize(model_path) / 2**30, 2) \
        if os.path.isfile(model_path) else 0
    params, quant = parse_name(os.path.basename(model_path))
    fit, placement, ngl, ctx = fit_and_config(size_gb, params, vram, ram)
    return {"gpu_layers": ngl, "ctx": ctx, "fit": fit, "placement": placement,
            "params_b": params, "quant": quant, "size_gb": size_gb}
