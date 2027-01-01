"""Agent 模块：指定工作文件夹，调用本地模型 API 做计划，读写文件/执行命令（需确认）。
安全边界：所有文件操作限制在工作文件夹内；执行命令必须带 confirm=true；
上网工具（fetch/search）只读抓取，不登录不提交。"""
import json, os, subprocess, urllib.request

from . import webtools

SYSTEM = """你是一个本地 Agent。把用户任务拆成步骤，只输出 JSON 数组，不要解释。
每步格式: {"action":"read|write|run|fetch|search|done","path":"相对路径","content":"write时内容","command":"run时命令","url":"fetch时网址","query":"search时关键词","desc":"这步做什么"}
规则: path 只能是工作文件夹内相对路径；命令尽量用 python；最后一步 action=done 并在 desc 总结。
上网工具: 任务涉及最新信息、你不确定的事实、或需要查资料时，先用 search 搜、再用 fetch 抓具体网页正文，然后基于抓到的内容再 write/done，不要凭记忆编造。"""

def _chat(cfg, messages):
    url = f"http://127.0.0.1:{cfg['llama_port']}/v1/chat/completions"
    req = urllib.request.Request(url, data=json.dumps(
        {"model": "local", "messages": messages, "temperature": 0.2}).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.loads(r.read().decode())["choices"][0]["message"]["content"]

def plan(cfg, task, workdir):
    os.makedirs(workdir, exist_ok=True)
    listing = []
    for root, dirs, files in os.walk(workdir):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for f in files[:50]:
            listing.append(os.path.relpath(os.path.join(root, f), workdir))
    reply = _chat(cfg, [{"role": "system", "content": SYSTEM},
                        {"role": "user", "content": f"工作文件夹现有文件: {listing[:50]}\n任务: {task}"}])
    start, end = reply.find("["), reply.rfind("]")
    actions = json.loads(reply[start:end + 1]) if start >= 0 else []
    return {"actions": actions, "raw": reply}

def _safe_path(workdir, rel):
    base = os.path.abspath(workdir)
    path = os.path.abspath(os.path.join(base, rel))
    if not (path == base or path.startswith(base + os.sep)):
        raise ValueError(f"路径越界，拒绝: {rel}")
    return path

def execute(workdir, actions, confirm=False, cfg=None):
    cfg = cfg or {}
    if not confirm:
        raise PermissionError("执行 Agent 动作需要用户确认 (confirm=true)")
    os.makedirs(workdir, exist_ok=True)
    results = []
    for a in actions:
        kind, desc = a.get("action"), a.get("desc", "")
        try:
            if kind == "read":
                with open(_safe_path(workdir, a["path"]), encoding="utf-8", errors="ignore") as f:
                    results.append({"desc": desc, "ok": True, "output": f.read()[:4000]})
            elif kind == "write":
                path = _safe_path(workdir, a["path"])
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w", encoding="utf-8") as f:
                    f.write(a.get("content", ""))
                results.append({"desc": desc, "ok": True, "output": f"已写入 {a['path']}"})
            elif kind == "run":
                r = subprocess.run(a["command"], shell=True, cwd=workdir,
                                   capture_output=True, text=True, timeout=300)
                results.append({"desc": desc, "ok": r.returncode == 0,
                                "output": (r.stdout + r.stderr)[-4000:]})
            elif kind == "fetch":   # 上网抓正文（只读）
                r = webtools.fetch_url(cfg, a["url"])
                results.append({"desc": desc, "ok": True,
                                "output": f"[{r['engine']}] {r['url']}\n{r['text']}"})
            elif kind == "search":  # 上网搜索（只读）
                r = webtools.search_web(cfg, a["query"])
                lines = [f"{i+1}. {x['title']}\n   {x['url']}"
                         for i, x in enumerate(r["results"])] or ["无结果"]
                results.append({"desc": desc, "ok": True, "output": "\n".join(lines)})
            elif kind == "done":
                results.append({"desc": desc, "ok": True, "output": "完成"})
            else:
                results.append({"desc": desc, "ok": False, "output": f"未知动作 {kind}"})
        except Exception as e:
            results.append({"desc": desc, "ok": False, "output": str(e)})
    return {"results": results}
