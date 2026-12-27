# Nanolize T8

**简体中文** · [English](README.en.md)　｜　[Comfy Registry](https://registry.comfy.org/nodes/nanolize-t8) · [模型下载](https://huggingface.co/t8star/Nanolize-Comfy) · [示例工作流](example_workflows)

用可编辑的 3D 分镜制作短片。先在分镜板上比较机位和布光，再替换单个镜头或按音乐重排剪辑，最后导出 MP4、Blender 工程、控制图与字幕。

<p align="center">
  <img width="32%" alt="耳机与转台全景" src="https://raw.githubusercontent.com/T8mars/Comfyui-Nanolize-T8/main/studio/media/product-S01-1.webp">
  <img width="32%" alt="耳罩细节特写" src="https://raw.githubusercontent.com/T8mars/Comfyui-Nanolize-T8/main/studio/media/product-S02-1.webp">
  <img width="32%" alt="留出片名位置的落版" src="https://raw.githubusercontent.com/T8mars/Comfyui-Nanolize-T8/main/studio/media/product-S03-1.webp">
</p>

**31 个原生节点 · 16 套工作流 · 两种独立入口**

ComfyUI 和桌面工作台 Studio 各自运行，可以共享同一份 GGUF，也能用 `.nfilm` 交换工程。基础剪辑无需模型或 API 密钥。

## ComfyUI

> **1.3.0 审核中**　[Registry 扫描报告](https://api.comfy.org/nodes/nanolize-t8/versions?include_status_reason=true)标记为 `Flagged`。6 项 `info` 提示涉及读取环境变量及启动本地渲染、编码和编导进程。如果 Manager 限制安装，请保留安全设置并等待官方复核。

在 Manager 搜索 **Nanolize T8**，确认发布者为 `t8star`。`nightly` 跟随 GitHub 主分支。要固定安装 **1.3.0**，可在已配置 Manager 和 Comfy CLI 的宿主中运行下方命令。

```bash
comfy node install --mode cache --no-deps nanolize-t8@1.3.0
```

也可将 [Registry 1.3.0 ZIP](https://cdn.comfy.org/t8star/nanolize-t8/1.3.0/node.zip) 解压到 `ComfyUI/custom_nodes/nanolize-t8/`，确保这一层直接包含 `__init__.py`。同一宿主只装一份。[Git 安装说明](docs/Paths.md)

重启后搜索 `Nanolize`。使用 Python 3.11+ 和支持 V3 节点、原生 VIDEO 的 ComfyUI，已在 0.48.0 验证。沿用宿主的 PyTorch、NumPy 和 Pillow。

| 想做什么 | 从这里开始 | 额外依赖 |
| --- | --- | --- |
| 先跑通一次离线交付 | [16 · 跨镜复用灯光，导出工程与 SRT](example_workflows/16_Match_and_Handoff.json) | 无 |
| 制作 12 秒耳机短片 | [01 · 渲染并保存视频](example_workflows/01_Product_Film.json) | Blender、FFmpeg、ffprobe |
| 提取首尾帧、深度和法线 | [02 · 控制图](example_workflows/02_First_Last_Controls.json) | Blender |
| 用文字规划第二镜 | [09 · 本地编导与试拍](example_workflows/09_Local_GGUF_Director.json) | GGUF、llama-completion、Blender |

从模板菜单打开示例，或将 `example_workflows` 中的 JSON 拖进画布。[API 示例](examples/api) 供 `/prompt` 调用。渲染工具需自行安装并加入 PATH，或[填写绝对路径](docs/Paths.md)。可选的 [Qwen3 GGUF](https://huggingface.co/t8star/Nanolize-Comfy) 放到 `ComfyUI/models/nanolize/`。

## 独立工作台

在单独的源码目录和 Python 3.12 虚拟环境中运行。Windows 示例使用 PowerShell。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-studio.txt
.\.venv\Scripts\python.exe start.py
```

打开「＋ → 练习工程」可比较第二镜的两个版本。在设置中选择外部工具和模型路径。Registry 安装包仅含节点端，工作台源码和练习工程在本仓库。

[节点手册](docs/ComfyUI.md) · [工作台](docs/Studio.md) · [Agent 与 MCP](docs/Agents.md) · [第三方组件](THIRD_PARTY.md)

**联网默认关闭。** 云端工作流可能上传素材并产生费用，[启用前请核对授权与预算](docs/Cloud.md)。请勿把密钥保存到工作流或提交到仓库。

## 许可

仓库原创内容采用 [Apache License 2.0](LICENSE)。第三方工具和模型保留各自许可。

## T8star

[B 站](https://space.bilibili.com/385085361) · [YouTube](https://www.youtube.com/@T8star-Aix/) · [API](https://api.seedance.nz/sign-up?aff=5f4w) · [免费画廊](https://www.openzhenzhen.com) · [在线 AI 应用](https://www.runninghub.ai/zh-cn/user-center/1907375370302308353/userPost?inviteCode=rh-v1121) · [ComfyUI 整合包](https://pan.quark.cn/s/264edb7e36bd) · [Hugging Face](https://huggingface.co/t8star)

API 与在线应用链接含邀请参数。
