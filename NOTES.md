# 开发与测试记录

## 2026-12-31 首版

环境：Linux 沙箱，Python 3.12.3，无 GPU，7.8GB 内存。未下载大模型。

冒烟测试（`LOCCLONE_PORT=19931 python3 server.py`）：

- `GET /` → 200，5026B，中文界面正常
- `GET /api/hardware` → 正确检出 CPU（AMD EPYC，4 线程）、内存 7.8GB、硬盘可用 148.4GB；无 GPU 时推荐逻辑按内存分层给出 1.5B/3B 可跑、7B+ 不推荐
- `GET /api/models/local` → 空列表 + 7 个推荐模型清单
- `GET /api/engine/status` → installed=false, running=false（符合预期）
- `GET /v1/models`（引擎未启动）→ 503 + 中文错误提示
- `POST /api/agent/execute` 未确认 → 403
- 下载器：预置 100B `.part` 后下载小文件，Range 续传成功，status=done
- Agent 执行（confirm=true）：写文件 ✅、跑命令 ✅、路径越界 `../escape.txt` 被拒绝 ✅
- 全部 .py `py_compile` 通过

## 未验证 / 待真机确认

- Windows 真机：nvidia-smi / PowerShell CIM 检测、start.bat、PyInstaller 打包 exe（沙箱为 Linux，无法打包 Windows exe，需在 John 的 PC 上跑 build_exe.bat）
- llama.cpp release 资产命名匹配（cuda/vulkan/cpu）需联网实测；AMD 卡（RX 6700 XT）应选 Vulkan 后端
- HF 搜索/下载走 hf-mirror，需联网实测大文件续传
- ComfyUI 画图/Wan2.2 视频、whisper.cpp、TTS 均为接口层，需对应服务启动后实测；Wan 工作流节点名按 ComfyUI 官方 Wan2.2 TI2V-5B 模板写，版本差异可能需调整
- tok/s 为粗估公式，未做基准校准

## 2027-01-01 预检修复（真机试跑前）
- 引擎资产选择：原按子串匹配会先命中 arm64 包（vulkan/cpu）和 cudart 包（cuda，无 llama-server），x64 电脑装了也跑不了。已改为按后端+架构精确匹配并排除 cudart，假资产列表实测 vulkan/cpu/cuda 均选对 x64 包。
- Windows 显存检测：AdapterRAM 为 32 位，RX 6700 XT 12GB 只会报约 4GB，推荐档位会全错。已改为优先读注册表 HardwareInformation.qwMemorySize（64 位），AdapterRAM 兜底。真机待验。
- 端口冲突：LocModel 也占 9931，端口被占用时给出中文提示而非堆栈。
