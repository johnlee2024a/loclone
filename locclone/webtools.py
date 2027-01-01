"""Agent 上网工具：优先 obscura 无头浏览器（JS 渲染），没装时降级 urllib 抓取。
只读抓取，不登录、不提交表单。obscura: https://github.com/h4ckf0r0day/obscura"""
import html.parser, json, os, platform, re, shutil, subprocess, urllib.parse, urllib.request, zipfile

from . import config as cfgmod

RELEASE_API = "https://api.github.com/repos/h4ckf0r0day/obscura/releases/latest"

def tools_dir(cfg):
    return cfg.get("tools_dir") or os.path.join(cfgmod.ROOT, "tools")

def find_obscura(cfg):
    """配置路径 > 程序目录 tools/ > PATH。返回路径或 None。"""
    exe = "obscura.exe" if os.name == "nt" else "obscura"
    cands = [cfg.get("obscura_path") or "",
             os.path.join(tools_dir(cfg), exe),
             os.path.join(tools_dir(cfg), "obscura", exe),
             shutil.which("obscura") or ""]
    for c in cands:
        if c and os.path.isfile(c):
            return c
    return None

def status(cfg):
    p = find_obscura(cfg)
    return {"installed": bool(p), "path": p or "", "tools_dir": tools_dir(cfg),
            "hint": "" if p else "未安装 obscura，Agent 上网将降级为普通抓取（不支持 JS 渲染）。"
                                  "可在设置页一键下载 Windows 版。"}

def _obscura_fetch(cfg, url, timeout=60):
    binp = find_obscura(cfg)
    if not binp:
        return None
    cmd = [binp]
    if cfg.get("obscura_allow_private"):   # 默认关：保留 obscura 的 SSRF 防护
        cmd.append("--allow-private-network")
    cmd += ["fetch", "--dump", "text", "--timeout", str(timeout), url]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout + 30,
                       cwd=os.path.dirname(binp) or None)
    if r.returncode != 0 or not r.stdout.strip():
        raise RuntimeError(f"obscura 抓取失败: {(r.stderr or r.stdout)[-300:]}")
    return r.stdout.strip()

class _Text(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(); self.parts = []; self.skip = 0
    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript"):
            self.skip += 1
    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript") and self.skip:
            self.skip -= 1
    def handle_data(self, data):
        if not self.skip and data.strip():
            self.parts.append(data.strip())

def _urllib_fetch(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 LocClone"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read(2_000_000)
        charset = r.headers.get_content_charset() or "utf-8"
    text = raw.decode(charset, errors="ignore")
    if "<" in text[:2000]:
        p = _Text(); p.feed(text); text = "\n".join(p.parts)
    return re.sub(r"\n{3,}", "\n\n", text).strip()

def fetch_url(cfg, url, max_chars=8000):
    if not re.match(r"^https?://", url or ""):
        raise ValueError(f"只支持 http/https 地址: {url}")
    try:
        text = _obscura_fetch(cfg, url)
        engine = "obscura"
    except Exception as e:
        text, engine = None, f"obscura 失败降级 urllib（{e}）"
    if text is None:
        text = _urllib_fetch(url)
        if engine == "obscura":
            engine = "urllib（未装 obscura，不支持 JS 渲染；设置页可一键下载）"
    return {"url": url, "engine": engine, "text": text[:max_chars],
            "truncated": len(text) > max_chars}

def search_web(cfg, query, max_results=5):
    """DuckDuckGo HTML 搜索（只读），返回标题+链接列表。"""
    url = "https://html.duckduckgo.com/html/?q=" + urllib.parse.quote(query)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 LocClone"})
    with urllib.request.urlopen(req, timeout=30) as r:
        page = r.read().decode("utf-8", errors="ignore")
    out = []
    for href, title in re.findall(r'class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', page):
        m = re.search(r"uddg=([^&]+)", href)
        link = urllib.parse.unquote(m.group(1)) if m else href
        out.append({"title": re.sub(r"<[^>]+>", "", title).strip(), "url": link})
        if len(out) >= max_results:
            break
    return {"query": query, "results": out}

def _asset_name():
    arch = "aarch64" if platform.machine().lower() in ("arm64", "aarch64") else "x86_64"
    if os.name == "nt":
        return f"obscura-{arch}-windows.zip"
    if platform.system() == "Darwin":
        return f"obscura-{arch}-macos.tar.gz"
    return f"obscura-{arch}-linux.tar.gz"

def download_obscura(cfg):
    """从 GitHub Releases 下载对应平台 obscura 到 tools/。"""
    req = urllib.request.Request(RELEASE_API, headers={"User-Agent": "LocClone"})
    with urllib.request.urlopen(req, timeout=30) as r:
        rel = json.loads(r.read().decode())
    want = _asset_name()
    asset = next((a for a in rel.get("assets", []) if a["name"] == want), None)
    if not asset:
        raise RuntimeError(f"Release {rel.get('tag_name')} 里没有 {want}")
    dest_dir = tools_dir(cfg); os.makedirs(dest_dir, exist_ok=True)
    archive = os.path.join(dest_dir, want)
    req = urllib.request.Request(asset["browser_download_url"],
                                 headers={"User-Agent": "LocClone"})
    with urllib.request.urlopen(req, timeout=600) as r, open(archive, "wb") as f:
        shutil.copyfileobj(r, f)
    if want.endswith(".zip"):
        with zipfile.ZipFile(archive) as z:
            z.extractall(dest_dir)
    else:
        import tarfile
        with tarfile.open(archive) as t:
            t.extractall(dest_dir)
    os.remove(archive)
    for root, _, files in os.walk(dest_dir):
        for name in files:
            if name in ("obscura", "obscura.exe", "obscura-worker", "obscura-worker.exe"):
                p = os.path.join(root, name)
                if os.name != "nt":
                    os.chmod(p, 0o755)
                if root != dest_dir:   # 挪到 tools/ 根，方便查找
                    shutil.move(p, os.path.join(dest_dir, name))
    st = status(cfg)
    if not st["installed"]:
        raise RuntimeError("下载解压完成但没找到 obscura 可执行文件")
    return {**st, "version": rel.get("tag_name")}
