# LocClone · 本地大模型工作室（类 LocModel 全家桶）

自动检测硬件 → 按显存推荐模型 → 一键装 llama.cpp 引擎 → 下载/导入 GGUF → 本地聊天 + OpenAI 兼容 API，外加画图、视频、音频、Agent。**纯 Python 标准库，零依赖**，数据全在本地。

## 功能

| 模块 | 说明 |
|---|---|
| 硬件检测 | GPU 型号/显存（nvidia-smi / rocm-smi / Windows CIM）、CPU、内存、硬盘；按显存给出 1.5B–70B 档位推荐与 tok/s 粗估 |
| 模型库 | HuggingFace GGUF 搜索/量化版本列表/下载（默认 hf-mirror 国内镜像，断点续传+进度条）；本地 GGUF 导入、删除；内置 Qwen3/Llama/DeepSeek 等推荐清单 |
| 已有模型扫描 | 自动扫描 LocModel / LM Studio（`.lmstudio/models`）/ Ollama（`blobs`+清单反查名字）/ 主目录与各盘根目录 `models` 等常见位置的 GGUF；从文件名解析参数量/量化，按显存标注全显存/分层/太慢；点「使用」不复制文件、原路径启动并自动配 ngl（按显存估算）与 8K 上下文；记住上次模型，下次启动自动恢复（设置可关）；自定义扫描目录在设置页添加（`;` 分隔） |
| 推理引擎 | 自动下载 llama.cpp 对应后端 release（CUDA / Vulkan / CPU），启动 llama-server；聊天界面 + OpenAI 兼容 API 代理（Hermes 等可直连） |
| 画图 | 接口层：ComfyUI（SDXL 工作流）或 stable-diffusion.cpp（A1111 兼容接口），地址可配置 |
| 视频 | Wan2.2 TI2V via ComfyUI 接口层，可传自定义工作流 JSON 覆盖 |
| 音频 | whisper.cpp 转文字（本地命令）+ TTS 接口层（HTTP 接口或本地命令模板） |
| Agent | 指定工作文件夹 → 本地模型生成计划 → 用户确认后读写文件/执行命令；文件操作限制在工作夹内 |
| Agent 上网 | fetch 抓网页正文 + search 搜索：优先 obscura 无头浏览器（JS 渲染，设置页一键下载到 `tools/`，路径可配置），没装自动降级 urllib 普通抓取并提示；规划时涉及最新信息会先查资料再回答；只读抓取，不登录不提交 |

## 快速开始（Windows）

1. 安装 Python 3.10+（勾选 *Add Python to PATH*）
2. 双击 `start.bat`，浏览器自动打开 http://127.0.0.1:19931
3. 「概览」看硬件与推荐档位 → 「模型库」点「一键下载引擎」（RX 6700 XT 选 Vulkan，N 卡选 CUDA）
4. 电脑上已有模型不用重下：「模型库」页会自动扫出 LocModel/LM Studio/Ollama 等已下载的 GGUF，点「使用」即可（原路径启动、自动配参）；没有的话从推荐模型里选一个（如 Qwen3 8B 的 Q4_K_M）下载，或导入已有 GGUF
5. 点「启动」→ 「聊天」页开聊；API 地址 `http://127.0.0.1:19931/v1`

Linux/macOS：`python3 server.py`（端口可用环境变量 `LOCCLONE_PORT` 覆盖）。

## 打包 exe（Windows）

双击 `build_exe.bat`，产物在 `dist\LocClone\LocClone.exe`（onedir 模式，`data\` 目录在 exe 旁，模型/引擎/配置都放那里，方便备份迁移）。

## 配置

界面「设置」页可改，持久化到 `data/config.json`：HF 镜像地址、模型目录、ComfyUI / sd.cpp 地址、whisper 程序与模型路径、TTS 接口、Agent 工作夹等。

画图/视频/音频是**接口层**：需自行启动 ComfyUI（默认 127.0.0.1:8188，装好 SDXL / Wan2.2 模型）或 stable-diffusion.cpp server、准备 whisper.cpp 程序+ggml 模型。本软件不内置这些大模型。

## 目录结构

```
server.py            入口（HTTP 服务 + 路由 + OpenAI API 代理）
locclone/
  hardware.py        硬件检测与档位推荐
  models.py          HF 搜索/下载、本地模型管理
  scan.py            已有模型扫描/解析/适配标注/自动配参
  downloads.py       断点续传下载器
  engine.py          llama.cpp 下载/解压/llama-server 进程管理
  media.py           画图/视频/音频接口层
  agent.py           Agent 计划与受限执行
  webtools.py        Agent 上网工具（obscura 优先，urllib 降级）
  config.py          配置
web/                 中文深色单页界面（8 标签）
data/                模型、引擎、配置（运行时生成）
start.bat / build_exe.bat
```

## 冒烟测试结果（2027-01-01，Linux 沙箱，v4 obscura 上网工具）

obscura v0.3.0 Linux 版实测：`fetch_url` 经 obscura 抓 example.com 正文成功（沙箱代理环境需临时开 `obscura_allow_private`，用户电脑不需要，默认关保留 SSRF 防护）；未装 obscura 时自动降级 urllib 并在结果标注；Agent `fetch` 动作未确认时被拦截、确认后执行成功；服务端 `/api/obscura/status`、`/api/agent/fetch` 正常。Windows 版一键下载（GitHub Releases `obscura-x86_64-windows.zip` → `tools/`）逻辑已写，未在 Windows 真机验证。

## 冒烟测试结果（2027-01-01，Linux 沙箱，v3 已有模型扫描）

造假 GGUF（稀疏文件）验证：LM Studio/LocModel/自定义目录/Ollama blob+清单反查均扫到，mmproj 与分卷非首卷被过滤、分卷按总体积算；8B Q4_K_M 在 12GB 显存/32GB 内存下标「全显存 ngl=999」、70B IQ2_M 标「分层 ngl=36」、超大标「太慢」；服务端接口 `/api/models/scan`、`/api/models/use`（原路径启动假 llama-server，参数含 `-c 8192 -ngl`）、上次模型写入 config 且重启后自动恢复拉起，均通过。Windows 真机路径（各盘符、AppData）未实测，找不到的目录自动跳过。

## 冒烟测试结果（2026-12-31，Linux 沙箱）

详见 `NOTES.md`。页面、硬件接口、模型列表、引擎状态、API 未启动时 503、Agent 未确认 403、断点续传下载、Agent 受限执行均通过。未下载任何大模型，未在 Windows 真机验证。
