"""配置持久化：data/config.json。"""
import json, os, sys

if getattr(sys, "frozen", False):  # PyInstaller exe: data 放在 exe 旁（可写、可备份）
    ROOT = os.path.dirname(os.path.abspath(sys.executable))
else:
    ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
CONFIG_PATH = os.path.join(DATA, "config.json")

DEFAULTS = {
    "port": 19931,  # 避开 LocModel 的 9931
    "models_dir": os.path.join(DATA, "models"),
    "engine_dir": os.path.join(DATA, "engine"),
    "hf_endpoint": "https://hf-mirror.com",   # 国内镜像，可改 https://huggingface.co
    "llama_port": 8080,
    "comfyui_url": "http://127.0.0.1:8188",
    "sd_cpp_url": "http://127.0.0.1:7860",    # stable-diffusion.cpp server
    "image_backend": "comfyui",               # comfyui | sd_cpp
    "whisper_bin": "",                        # whisper.cpp 可执行文件路径
    "whisper_model": "",                      # ggml 模型路径
    "tts_url": "",                            # TTS HTTP 接口(POST {text} -> audio)
    "tts_cmd": "",                            # 或本地命令模板，{text} {out} 占位
    "agent_workdir": os.path.join(DATA, "agent_workspace"),
    "scan_dirs": [],          # 自定义已有模型扫描目录（列表，或设置页用 ; 分隔）
    "last_model": {},         # 上次使用的模型 {path, ctx, gpu_layers, name}
    "auto_restore_model": True,  # 启动时自动恢复上次模型配置并拉起
    "obscura_path": "",       # obscura 无头浏览器路径，空=自动找 tools/ 与 PATH
    "tools_dir": os.path.join(ROOT, "tools"),  # obscura 等工具目录
    "obscura_allow_private": False,  # 允许抓内网地址（默认关，保留 SSRF 防护）
}

def load():
    cfg = dict(DEFAULTS)
    try:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            cfg.update(json.load(f))
    except Exception:
        pass
    if cfg.get("port") == 9931:  # 旧版默认端口与 LocModel 冲突，自动迁移
        cfg["port"] = 19931
    return cfg

def save(cfg):
    os.makedirs(DATA, exist_ok=True)
    merged = {**DEFAULTS, **cfg}
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(merged, f, ensure_ascii=False, indent=2)
    return merged
