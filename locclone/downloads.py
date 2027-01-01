"""断点续传下载器（Range 请求 + .part 文件），后台线程 + 进度查询。"""
import os, threading, time, urllib.request, uuid

JOBS = {}

def _fmt_speed(bps):
    for u in ("B/s", "KB/s", "MB/s", "GB/s"):
        if bps < 1024:
            return f"{bps:.1f} {u}"
        bps /= 1024
    return f"{bps:.1f} TB/s"

def start_download(url, dest, headers=None):
    job_id = uuid.uuid4().hex[:12]
    job = {"id": job_id, "url": url, "dest": dest, "status": "running",
           "downloaded": 0, "total": None, "speed": "", "error": "", "started": time.time()}
    JOBS[job_id] = job
    threading.Thread(target=_worker, args=(job, headers or {}), daemon=True).start()
    return job

def _worker(job, headers):
    dest, part = job["dest"], job["dest"] + ".part"
    os.makedirs(os.path.dirname(os.path.abspath(dest)), exist_ok=True)
    try:
        existing = os.path.getsize(part) if os.path.exists(part) else 0
        req = urllib.request.Request(job["url"], headers={
            "User-Agent": "LocClone/1.0", **headers,
            **({"Range": f"bytes={existing}-"} if existing else {})})
        with urllib.request.urlopen(req, timeout=60) as resp:
            if existing and resp.status != 206:   # 服务器不支持续传，从头来
                existing = 0
            length = resp.headers.get("Content-Length")
            job["total"] = (existing + int(length)) if length else None
            mode = "ab" if existing else "wb"
            done, t0, last = existing, time.time(), existing
            with open(part, mode) as f:
                while True:
                    if job["status"] == "cancelled":
                        return
                    chunk = resp.read(1024 * 256)
                    if not chunk:
                        break
                    f.write(chunk); done += len(chunk); job["downloaded"] = done
                    now = time.time()
                    if now - t0 >= 1:
                        job["speed"] = _fmt_speed((done - last) / (now - t0))
                        t0, last = now, done
        os.replace(part, dest)
        job["status"] = "done"; job["downloaded"] = os.path.getsize(dest)
    except Exception as e:
        job["status"] = "error"; job["error"] = str(e)

def list_jobs():
    return [{**j, "percent": round(j["downloaded"] * 100 / j["total"], 1)
             if j["total"] else None} for j in JOBS.values()]

def cancel(job_id):
    if job_id in JOBS:
        JOBS[job_id]["status"] = "cancelled"
        return True
    return False
