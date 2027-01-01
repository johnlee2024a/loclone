#!/usr/bin/env python3
"""LocClone —— 类 LocModel 本地大模型全家桶。纯标准库，python server.py 即可运行。"""
import json, os, sys, urllib.request, urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from locclone import agent, config as cfgmod, downloads, engine, hardware, media, models, scan, webtools

ROOT = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "web")
CFG = cfgmod.load()
_HW = None
def _hw():
    global _HW
    if _HW is None:
        _HW = hardware.detect()
    return _HW

def _proxy_llama(handler, path, body=None):
    url = f"http://127.0.0.1:{CFG['llama_port']}{path}"
    req = urllib.request.Request(url, data=body, method=handler.command,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            data = r.read()
            handler._send(r.status, data, r.headers.get("Content-Type", "application/json"))
    except urllib.error.URLError:
        handler._json({"error": {"message": "本地模型未启动，请先在模型库页启动 llama-server",
                                 "type": "engine_not_running"}}, 503)

class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        msg = fmt % args
        if '" 404 ' in msg:   # 旧标签页/探针的 404 不刷屏
            return
        sys.stderr.write("[%s] %s\n" % (self.log_date_time_string(), msg))

    def _send(self, code, data, ctype="application/json; charset=utf-8"):
        if isinstance(data, str):
            data = data.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(data)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj, ensure_ascii=False))

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b""
        try:
            return json.loads(raw.decode()) if raw else {}
        except Exception:
            return {}

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.end_headers()

    def do_GET(self):
        u = urlparse(self.path); q = {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            if u.path in ("/", "/index.html"):
                return self._send(200, open(os.path.join(WEB, "index.html"), "rb").read(),
                                  "text/html; charset=utf-8")
            if u.path == "/service-worker.js":   # 注销旧标签页残留的 SW，停止反复请求
                return self._send(200, "self.addEventListener('install',()=>self.skipWaiting());"
                                  "self.addEventListener('activate',e=>{e.waitUntil("
                                  "self.registration.unregister().then(()=>self.clients.claim()))});",
                                  "text/javascript; charset=utf-8")
            if u.path in ("/app.js", "/style.css"):
                ctype = "text/javascript" if u.path.endswith(".js") else "text/css"
                return self._send(200, open(os.path.join(WEB, u.path[1:]), "rb").read(),
                                  ctype + "; charset=utf-8")
            if u.path == "/api/hardware":
                global _HW; _HW = hardware.detect()
                return self._json(_HW)
            if u.path == "/api/models/scan":
                return self._json(scan.scan_models(CFG, _hw()))
            if u.path == "/api/config":
                return self._json(CFG)
            if u.path == "/api/models/local":
                return self._json({"models": models.local_models(CFG), "curated": models.CURATED})
            if u.path == "/api/hf/search":
                return self._json({"results": models.hf_search(CFG["hf_endpoint"], q.get("q", ""))})
            if u.path == "/api/hf/files":
                return self._json({"files": models.hf_files(CFG["hf_endpoint"], q["repo"])})
            if u.path == "/api/jobs":
                engine.extract_if_needed(CFG)
                return self._json({"jobs": downloads.list_jobs()})
            if u.path == "/api/obscura/status":
                return self._json(webtools.status(CFG))
            if u.path == "/api/engine/status":
                return self._json(engine.status(CFG))
            if u.path in ("/v1/models", "/v1/chat/completions"):
                return _proxy_llama(self, u.path)
            return self._json({"error": "not found"}, 404)
        except Exception as e:
            return self._json({"error": str(e)}, 500)

    def do_POST(self):
        u = urlparse(self.path)
        raw_len = int(self.headers.get("Content-Length") or 0)
        if u.path.startswith("/v1/"):   # OpenAI 兼容 API 代理（Hermes 等可直连本端口）
            return _proxy_llama(self, u.path, self.rfile.read(raw_len) if raw_len else None)
        b = self._body()
        try:
            global CFG
            if u.path == "/api/config":
                if isinstance(b.get("scan_dirs"), str):
                    b["scan_dirs"] = [d.strip() for d in b["scan_dirs"].replace("\n", ";").split(";") if d.strip()]
                if isinstance(b.get("auto_restore_model"), str):
                    b["auto_restore_model"] = b["auto_restore_model"].lower() not in ("false", "0", "否", "")
                CFG = cfgmod.save({**CFG, **b}); return self._json(CFG)
            if u.path == "/api/models/scan":
                if b.get("dirs"):
                    CFG = cfgmod.save({**CFG, "scan_dirs": b["dirs"]})
                return self._json(scan.scan_models(CFG, _hw()))
            if u.path == "/api/models/use":   # 使用已有模型：原路径启动 + 自动配参
                auto = scan.auto_config_for(CFG, b["model"], _hw())
                ctx = b.get("ctx") or auto["ctx"]
                ngl = b.get("gpu_layers", auto["gpu_layers"])
                st = engine.start(CFG, b["model"], ctx, ngl, b.get("host", "127.0.0.1"))
                CFG = cfgmod.save({**CFG, "last_model": {
                    "path": b["model"], "name": os.path.basename(b["model"]),
                    "ctx": ctx, "gpu_layers": ngl}})
                return self._json({**st, "auto": auto, "last_model": CFG["last_model"]})
            if u.path == "/api/models/download":
                return self._json(models.download_model(CFG, b["repo"], b["file"]))
            if u.path == "/api/models/import":
                return self._json(models.import_model(CFG, b["path"]))
            if u.path == "/api/models/delete":
                return self._json({"deleted": models.delete_model(CFG, b["name"])})
            if u.path == "/api/jobs/cancel":
                return self._json({"cancelled": downloads.cancel(b["id"])})
            if u.path == "/api/engine/install":
                return self._json(engine.install_engine(CFG, b.get("backend", "cpu")))
            if u.path == "/api/engine/start":
                auto = scan.auto_config_for(CFG, b["model"], _hw())
                ctx = b.get("ctx") or auto["ctx"]
                ngl = b.get("gpu_layers", auto["gpu_layers"])
                st = engine.start(CFG, b["model"], ctx, ngl, b.get("host", "127.0.0.1"))
                CFG = cfgmod.save({**CFG, "last_model": {
                    "path": b["model"], "name": os.path.basename(b["model"]),
                    "ctx": ctx, "gpu_layers": ngl}})
                return self._json({**st, "auto": auto, "last_model": CFG["last_model"]})
            if u.path == "/api/engine/stop":
                return self._json(engine.stop())
            if u.path == "/api/chat":   # 聊天页走同一代理
                body = json.dumps({"model": "local", "messages": b["messages"],
                                   "temperature": b.get("temperature", 0.7)}).encode()
                return _proxy_llama(self, "/v1/chat/completions", body)
            if u.path == "/api/image":
                return self._json(media.txt2img(CFG, **b))
            if u.path == "/api/video":
                return self._json(media.txt2video_wan(CFG, **b))
            if u.path == "/api/audio/transcribe":
                return self._json(media.transcribe(CFG, b["path"], b.get("language", "auto")))
            if u.path == "/api/audio/tts":
                out = os.path.join(cfgmod.DATA, "tts_out.wav")
                return self._json(media.tts(CFG, b["text"], out))
            if u.path == "/api/obscura/download":
                return self._json(webtools.download_obscura(CFG))
            if u.path == "/api/agent/fetch":   # 直接测试上网抓取
                return self._json(webtools.fetch_url(CFG, b["url"]))
            if u.path == "/api/agent/search":
                return self._json(webtools.search_web(CFG, b["query"]))
            if u.path == "/api/agent/plan":
                return self._json(agent.plan(CFG, b["task"], b.get("workdir") or CFG["agent_workdir"]))
            if u.path == "/api/agent/execute":
                return self._json(agent.execute(b.get("workdir") or CFG["agent_workdir"],
                                                b["actions"], b.get("confirm", False), CFG))
            return self._json({"error": "not found"}, 404)
        except PermissionError as e:
            return self._json({"error": str(e)}, 403)
        except Exception as e:
            return self._json({"error": str(e)}, 500)

def main():
    port = int(os.environ.get("LOCCLONE_PORT", CFG["port"]))
    os.makedirs(CFG["models_dir"], exist_ok=True)
    os.makedirs(CFG["engine_dir"], exist_ok=True)
    import threading, webbrowser
    threading.Timer(1.0, lambda: webbrowser.open(f"http://127.0.0.1:{port}")).start()
    print(f"LocClone 已启动: http://127.0.0.1:{port}  (OpenAI API: http://127.0.0.1:{port}/v1)")
    last = CFG.get("last_model") or {}
    if CFG.get("auto_restore_model", True) and last.get("path") \
            and os.path.isfile(last["path"]) and engine.find_server_bin(CFG):
        try:
            engine.start(CFG, last["path"], last.get("ctx", 8192),
                         last.get("gpu_layers", 999))
            print(f"已自动恢复上次模型: {last.get('name') or last['path']}")
        except Exception as e:
            print(f"上次模型自动恢复失败（可到模型库手动启动）: {e}")
    try:
        ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
    except OSError:
        print(f"端口 {port} 被占用。先关掉占用该端口的程序，"
              "或改 data/config.json 里的 port 后重试。")
        raise SystemExit(1)

if __name__ == "__main__":
    main()
