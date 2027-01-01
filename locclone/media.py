"""多媒体接口层：画图(stable-diffusion.cpp / ComfyUI)、视频(Wan2.2 via ComfyUI)、
音频(whisper.cpp 转文字 + TTS)。均为可配置地址的接口层，不内置大模型。"""
import base64, json, os, subprocess, time, urllib.request, uuid

def _post_json(url, payload, timeout=600):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())

def _get_json(url, timeout=30):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.loads(r.read().decode())

# ---------- 画图 ----------
def txt2img_sd_cpp(cfg, prompt, negative="", width=1024, height=1024, steps=20, seed=-1):
    """stable-diffusion.cpp server: POST /sdapi/v1/txt2img (A1111 兼容)"""
    data = _post_json(f"{cfg['sd_cpp_url']}/sdapi/v1/txt2img", {
        "prompt": prompt, "negative_prompt": negative, "width": width,
        "height": height, "steps": steps, "seed": seed})
    return {"images_b64": data.get("images", [])}

def _comfy_queue(cfg, workflow):
    client_id = uuid.uuid4().hex
    res = _post_json(f"{cfg['comfyui_url']}/prompt",
                     {"prompt": workflow, "client_id": client_id}, timeout=60)
    return res["prompt_id"]

def _comfy_wait(cfg, prompt_id, timeout=1800):
    t0 = time.time()
    while time.time() - t0 < timeout:
        hist = _get_json(f"{cfg['comfyui_url']}/history/{prompt_id}")
        if prompt_id in hist:
            return hist[prompt_id]
        time.sleep(2)
    raise TimeoutError("ComfyUI 任务超时")

def _comfy_outputs(cfg, hist):
    files = []
    for node in hist.get("outputs", {}).values():
        for key in ("images", "gifs", "videos"):
            for item in node.get(key, []):
                files.append({"filename": item["filename"], "subfolder": item.get("subfolder", ""),
                              "type": item.get("type", "output"),
                              "url": f"{cfg['comfyui_url']}/view?filename={item['filename']}"
                                     f"&subfolder={item.get('subfolder','')}&type={item.get('type','output')}"})
    return files

def txt2img_comfy(cfg, prompt, negative="", width=1024, height=1024, steps=20,
                  ckpt="sd_xl_base_1.0.safetensors", seed=None):
    seed = seed if seed is not None else int(time.time()) % 2**31
    wf = {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": ckpt}},
        "5": {"class_type": "EmptyLatentImage", "inputs": {"width": width, "height": height, "batch_size": 1}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": negative, "clip": ["4", 1]}},
        "3": {"class_type": "KSampler", "inputs": {"seed": seed, "steps": steps, "cfg": 7.0,
              "sampler_name": "euler", "scheduler": "normal", "denoise": 1.0,
              "model": ["4", 0], "positive": ["6", 0], "negative": ["7", 0], "latent_image": ["5", 0]}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage", "inputs": {"filename_prefix": "locclone", "images": ["8", 0]}},
    }
    pid = _comfy_queue(cfg, wf)
    return {"prompt_id": pid, "files": _comfy_outputs(cfg, _comfy_wait(cfg, pid))}

def txt2img(cfg, **kw):
    if cfg.get("image_backend") == "sd_cpp":
        kw.pop("ckpt", None)
        return txt2img_sd_cpp(cfg, **kw)
    return txt2img_comfy(cfg, **kw)

# ---------- 视频 Wan2.2 via ComfyUI ----------
def txt2video_wan(cfg, prompt, negative="", width=832, height=480, frames=49,
                  steps=20, unet="wan2.2_ti2v_5B_fp16.safetensors",
                  clip="umt5_xxl_fp8_e4m3fn_scaled.safetensors",
                  vae="wan2.2_vae.safetensors", seed=None, workflow=None):
    """默认 Wan2.2 TI2V-5B 工作流；也可在设置里粘贴自己的 ComfyUI API 工作流 JSON 覆盖。"""
    if workflow:
        pid = _comfy_queue(cfg, workflow)
        return {"prompt_id": pid, "files": _comfy_outputs(cfg, _comfy_wait(cfg, pid))}
    seed = seed if seed is not None else int(time.time()) % 2**31
    wf = {
        "37": {"class_type": "UNETLoader", "inputs": {"unet_name": unet, "weight_dtype": "default"}},
        "38": {"class_type": "CLIPLoader", "inputs": {"clip_name": clip, "type": "wan"}},
        "39": {"class_type": "VAELoader", "inputs": {"vae_name": vae}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["38", 0]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": negative, "clip": ["38", 0]}},
        "40": {"class_type": "Wan22ImageToVideoLatent", "inputs": {
            "vae": ["39", 0], "width": width, "height": height, "length": frames, "batch_size": 1}},
        "3": {"class_type": "KSampler", "inputs": {"seed": seed, "steps": steps, "cfg": 5.0,
              "sampler_name": "uni_pc", "scheduler": "simple", "denoise": 1.0,
              "model": ["37", 0], "positive": ["6", 0], "negative": ["7", 0], "latent_image": ["40", 0]}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["39", 0]}},
        "47": {"class_type": "SaveAnimatedWEBP", "inputs": {"filename_prefix": "locclone_wan",
               "fps": 16.0, "lossless": False, "quality": 90, "method": "default", "images": ["8", 0]}},
    }
    pid = _comfy_queue(cfg, wf)
    return {"prompt_id": pid, "files": _comfy_outputs(cfg, _comfy_wait(cfg, pid))}

# ---------- 音频 ----------
def transcribe(cfg, audio_path, language="auto"):
    """whisper.cpp: whisper-cli -m model -f audio.wav -otxt。需 16kHz wav。"""
    binary, model = cfg.get("whisper_bin"), cfg.get("whisper_model")
    if not binary or not model:
        raise RuntimeError("请先在设置里配置 whisper.cpp 程序与 ggml 模型路径")
    if not os.path.isfile(audio_path):
        raise RuntimeError(f"音频文件不存在: {audio_path}")
    out_base = audio_path + ".transcript"
    cmd = [binary, "-m", model, "-f", audio_path, "-l", language, "-otxt", "-of", out_base]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
    if r.returncode != 0:
        raise RuntimeError(f"whisper.cpp 失败: {r.stderr[-500:]}")
    with open(out_base + ".txt", encoding="utf-8") as f:
        return {"text": f.read().strip()}

def tts(cfg, text, out_path):
    """TTS 接口层：优先 HTTP 接口，其次本地命令模板。"""
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    if cfg.get("tts_url"):
        req = urllib.request.Request(cfg["tts_url"],
            data=json.dumps({"text": text}).encode(),
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=300) as r:
            data = r.read()
        # 兼容返回 JSON {audio_b64} 或直接音频字节
        try:
            parsed = json.loads(data.decode())
            data = base64.b64decode(parsed["audio_b64"])
        except Exception:
            pass
        with open(out_path, "wb") as f:
            f.write(data)
        return {"path": out_path}
    if cfg.get("tts_cmd"):
        cmd = cfg["tts_cmd"].replace("{text}", text).replace("{out}", out_path)
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=600)
        if r.returncode != 0:
            raise RuntimeError(f"TTS 命令失败: {r.stderr[-500:]}")
        return {"path": out_path}
    raise RuntimeError("请先在设置里配置 TTS 接口地址或本地命令")
