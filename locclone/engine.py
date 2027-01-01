"""推理引擎：自动下载 llama.cpp 对应后端 release，管理 llama-server 进程。"""
import json, os, platform, subprocess, time, urllib.request, zipfile, tarfile
from . import downloads

_proc = None
_state = {"model": None, "model_path": None, "port": None, "started": None,
          "ctx": None, "gpu_layers": None}

# llama.cpp release 资产命名规律: llama-bXXXX-bin-win-cuda-12.4-x64.zip /
# bin-win-vulkan-x64.zip / bin-win-cpu-x64.zip / bin-ubuntu-x64.zip / bin-macos-arm64.zip
def _asset_hint(backend):
    system = platform.system()
    if system == "Windows":
        return {"cuda": "bin-win-cuda", "vulkan": "bin-win-vulkan", "cpu": "bin-win-cpu"}[backend]
    if system == "Darwin":
        return "bin-macos-arm64" if platform.machine() == "arm64" else "bin-macos-x64"
    return "bin-ubuntu-x64"  # Linux 官方预编译以 CPU/Vulkan 为主

def latest_release():
    req = urllib.request.Request(
        "https://api.github.com/repos/ggml-org/llama.cpp/releases/latest",
        headers={"User-Agent": "LocClone/1.0", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())

def _pick_asset(assets, backend):
    """按后端+架构精确选资产。注意资产列表里 arm64 和 cudart 包排在前面，
    只按子串匹配会下错包（arm64 在 x64 电脑上跑不了，cudart 里没有 llama-server）。"""
    hint = _asset_hint(backend)
    arch = {"amd64": "x64", "x86_64": "x64", "arm64": "arm64", "aarch64": "arm64"}.get(
        platform.machine().lower(), "x64")
    cands = [a for a in assets if hint in a["name"]
             and a["name"].endswith((".zip", ".tar.gz"))
             and not a["name"].startswith("cudart")]
    exact = [a for a in cands if f"-{arch}." in a["name"] or a["name"].endswith(f"-{arch}.zip")]
    return (exact or cands or [None])[0]

def install_engine(cfg, backend):
    rel = latest_release()
    hint = _asset_hint(backend)
    asset = _pick_asset(rel["assets"], backend)
    if not asset:
        raise RuntimeError(f"未找到匹配 {hint} 的 llama.cpp 资产，版本 {rel['tag_name']}")
    os.makedirs(cfg["engine_dir"], exist_ok=True)
    dest = os.path.join(cfg["engine_dir"], asset["name"])
    job = downloads.start_download(asset["browser_download_url"], dest)
    job["extract_to"] = cfg["engine_dir"]
    job["version"] = rel["tag_name"]
    return job

def extract_if_needed(cfg):
    """下载完成后调用：解压引擎包（幂等）。"""
    for name in os.listdir(cfg["engine_dir"]) if os.path.isdir(cfg["engine_dir"]) else []:
        path = os.path.join(cfg["engine_dir"], name)
        marker = path + ".extracted"
        if name.endswith(".zip") and not os.path.exists(marker):
            with zipfile.ZipFile(path) as z:
                z.extractall(cfg["engine_dir"])
            open(marker, "w").close()
        elif name.endswith(".tar.gz") and not os.path.exists(marker):
            with tarfile.open(path) as t:
                t.extractall(cfg["engine_dir"])
            open(marker, "w").close()

def find_server_bin(cfg):
    extract_if_needed(cfg)
    exe = "llama-server.exe" if platform.system() == "Windows" else "llama-server"
    for root, _dirs, files in os.walk(cfg["engine_dir"]):
        if exe in files:
            return os.path.join(root, exe)
    return shutil_which(exe)

def shutil_which(name):
    import shutil
    return shutil.which(name)

def status(cfg):
    return {"installed": bool(find_server_bin(cfg)), "bin": find_server_bin(cfg),
            "running": _proc is not None and _proc.poll() is None, **_state}

def start(cfg, model_path, ctx=8192, gpu_layers=999, host="127.0.0.1"):
    global _proc
    stop()
    binary = find_server_bin(cfg)
    if not binary:
        raise RuntimeError("未找到 llama-server，请先在「模型库」页安装引擎")
    if not os.path.isfile(model_path):
        raise RuntimeError(f"模型文件不存在: {model_path}")
    port = cfg["llama_port"]
    cmd = [binary, "-m", model_path, "--host", host, "--port", str(port),
           "-c", str(ctx), "-ngl", str(gpu_layers), "--jinja"]
    _proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    _state.update({"model": os.path.basename(model_path), "model_path": model_path,
                   "port": port, "started": time.time(),
                   "ctx": ctx, "gpu_layers": gpu_layers})
    return status(cfg)

def stop():
    global _proc
    if _proc and _proc.poll() is None:
        _proc.terminate()
        try:
            _proc.wait(timeout=5)
        except Exception:
            _proc.kill()
    _proc = None
    _state.update({"model": None, "model_path": None, "port": None,
                   "started": None, "ctx": None, "gpu_layers": None})
    return {"running": False}
