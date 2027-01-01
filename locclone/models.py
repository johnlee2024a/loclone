"""模型库：HuggingFace GGUF 搜索/文件列表/下载，本地 GGUF 导入与管理。"""
import json, os, shutil, urllib.parse, urllib.request
from . import downloads

CURATED = [  # 按档位推荐的常用 GGUF 仓库（bartowski/unsloth 量化）
    {"name": "Qwen3 4B", "repo": "unsloth/Qwen3-4B-GGUF", "params_b": 4, "desc": "中文强，入门首选"},
    {"name": "Qwen3 8B", "repo": "unsloth/Qwen3-8B-GGUF", "params_b": 8, "desc": "12GB 显存甜点"},
    {"name": "Qwen3 14B", "repo": "unsloth/Qwen3-14B-GGUF", "params_b": 14, "desc": "代码/推理更强"},
    {"name": "Qwen3 32B", "repo": "unsloth/Qwen3-32B-GGUF", "params_b": 32, "desc": "需分层到内存"},
    {"name": "Llama 3.1 8B", "repo": "bartowski/Meta-Llama-3.1-8B-Instruct-GGUF", "params_b": 8, "desc": "英文生态好"},
    {"name": "DeepSeek R1 蒸馏 14B", "repo": "unsloth/DeepSeek-R1-Distill-Qwen-14B-GGUF", "params_b": 14, "desc": "推理链模型"},
    {"name": "Gemma 3 12B", "repo": "unsloth/gemma-3-12b-it-GGUF", "params_b": 12, "desc": "多模态文本版"},
]

def _get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "LocClone/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))

def hf_search(endpoint, query, limit=20):
    q = urllib.parse.quote(query or "GGUF")
    url = f"{endpoint}/api/models?search={q}&filter=gguf&sort=downloads&direction=-1&limit={limit}"
    data = _get_json(url)
    return [{"repo": m["id"], "downloads": m.get("downloads"),
             "likes": m.get("likes"), "updated": m.get("lastModified")} for m in data]

def hf_files(endpoint, repo):
    data = _get_json(f"{endpoint}/api/models/{repo}?blobs=true")
    files = []
    for s in data.get("siblings", []):
        name = s["rfilename"]
        if name.lower().endswith(".gguf"):
            files.append({"file": name, "size_gb": round((s.get("size") or 0) / 2**30, 2),
                          "url": f"{endpoint}/{repo}/resolve/main/{urllib.parse.quote(name)}"})
    return sorted(files, key=lambda x: x["size_gb"])

def download_model(cfg, repo, filename):
    url = f"{cfg['hf_endpoint']}/{repo}/resolve/main/{urllib.parse.quote(filename)}"
    dest = os.path.join(cfg["models_dir"], os.path.basename(filename))
    return downloads.start_download(url, dest)

def local_models(cfg):
    os.makedirs(cfg["models_dir"], exist_ok=True)
    out = []
    for name in sorted(os.listdir(cfg["models_dir"])):
        path = os.path.join(cfg["models_dir"], name)
        if os.path.isfile(path) and name.lower().endswith(".gguf"):
            out.append({"name": name, "path": path,
                        "size_gb": round(os.path.getsize(path) / 2**30, 2)})
    return out

def import_model(cfg, src):
    if not os.path.isfile(src) or not src.lower().endswith(".gguf"):
        raise ValueError("源文件不存在或不是 .gguf")
    os.makedirs(cfg["models_dir"], exist_ok=True)
    dest = os.path.join(cfg["models_dir"], os.path.basename(src))
    if os.path.abspath(src) != os.path.abspath(dest):
        shutil.copy2(src, dest)
    return {"name": os.path.basename(dest), "path": dest,
            "size_gb": round(os.path.getsize(dest) / 2**30, 2)}

def delete_model(cfg, name):
    path = os.path.join(cfg["models_dir"], os.path.basename(name))
    if os.path.isfile(path):
        os.remove(path)
        return True
    return False
