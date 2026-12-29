# Nanolize T8

**简体中文** · [English](README.en.md)　｜　[Comfy Registry](https://registry.comfy.org/nodes/nanolize-t8) · [模型下载](https://huggingface.co/t8star/Nanolize-Comfy) · [示例工作流](example_workflows)

用可编辑的 3D 分镜制作短片。先在分镜板上比较机位和布光，再替换单个镜头或按音乐重排剪辑，最后导出 MP4、Blender 工程、控制图与字幕。

<p align="center">
  <a href="studio/media/aura.webm?raw=true"><img width="32%" alt="耳机发布片，镜头从转台全景推近" src="docs/showcase/aura.gif"></a>
  <a href="studio/media/music.webm?raw=true"><img width="32%" alt="音乐短片，紫色光环随节拍转动" src="docs/showcase/music.gif"></a>
  <a href="studio/media/walk.webm?raw=true"><img width="32%" alt="空间漫游，沿拱廊向展品推进" src="docs/showcase/walk.gif"></a>
</p>

**12 秒有声样片**　[耳机发布片](studio/media/aura.webm?raw=true) · [音乐短片](studio/media/music.webm?raw=true) · [空间漫游](studio/media/walk.webm?raw=true)　｜　[查看分镜表和控制图](docs/showcase/README.md)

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

**[工作流 16 · 离线交付](example_workflows/16_Match_and_Handoff.json)**　将第二镜缩到 48 帧，把第一镜的灯光复用到后两镜，再导出精简工程和 SRT 字幕。

[![ComfyUI 画布，镜头时长、灯光复用、工程与字幕交付节点的连线](docs/showcase/comfy-handoff.png)](docs/showcase/comfy-handoff.png)

**同一帧的五种输出**　从左到右为彩色画面、深度、法线、主体遮罩和运动矢量。[对照原图与工作流](docs/showcase/README.md#tidal)

<p align="center">
  <img width="19%" alt="潮汐环彩色画面" src="docs/showcase/tidal-rgb.png">
  <img width="19%" alt="深度图" src="docs/showcase/tidal-depth.png">
  <img width="19%" alt="表面法线" src="docs/showcase/tidal-normal.png">
  <img width="19%" alt="主体遮罩" src="docs/showcase/tidal-mask.png">
  <img width="19%" alt="运动矢量" src="docs/showcase/tidal-motion.png">
</p>

## 独立工作台

**[下载 Studio v1.3.4 · Windows x64](https://github.com/T8mars/Comfyui-Nanolize-T8/releases/download/studio-v1.3.4/Nanolize-Studio-T8-v1.3.4-Windows-x64.zip)**　[版本说明及校验文件](https://github.com/T8mars/Comfyui-Nanolize-T8/releases/tag/studio-v1.3.4)

ZIP 不含 Python 运行时或模型。完整解压到可写目录，双击 `Nanolize Studio.exe`，确认后自动下载并校验私有 Python、界面组件、Blender、FFmpeg 和 llama.cpp，约 800 MB，建议预留 5 GB。装好后基础功能可离线使用。

- 先在 **相机 → 运镜检查** 拖动滑块，比较首、中、尾帧的机位和焦距。点 **定位到此帧** 可回到时间线。检查参数无需渲染。
- 选中镜头，切换运镜后点 **拍本镜** 或 **拍全部**。同一起点的运镜首帧相同，默认显示中帧。点尾帧比较终点，选「单镜 → 动态预演」查看连续运动。
- 底栏 **任务** 可分画幅查看成果。等待保存时也能取消拍摄，镜头修改仍会保存。「续渲」会检查已完成的画幅，遇到文件缺失或改动会另建输出。
- 仅「智能编导 → 本地 GGUF」需要模型。手动下载 [Qwen3-1.7B-Q8_0.gguf · 1.83 GB](https://huggingface.co/t8star/Nanolize-Comfy/resolve/main/Qwen3-1.7B-Q8_0.gguf?download=true)，放在解压目录的 `models/` 下，或点「设置 → 模型与素材 → 选择 GGUF 文件 → 保存并刷新」。[模型说明与校验值](https://huggingface.co/t8star/Nanolize-Comfy)
- 在右下角 **更新与链接** 手动检查或开启自动更新。开启后每天首次启动检查并下载，下一次启动更新 `app/`，保留项目、模型和运行环境。
- 如需升级启动器，请退出工作台并备份，将新版 ZIP 内层目录的内容合并到原安装目录。缺少运行组件或工具时，退出后运行 `修复环境.cmd`。

![Nanolize Studio 的耳机发布片工程，左侧为分镜，中间预演，右侧调相机，底部为音画时间线](docs/showcase/studio-timeline.png)

<details>
<summary>查看运镜检查示例</summary>

![环绕镜头的俯视轨迹与方位曲线，中帧为第 48 帧](docs/showcase/studio-motion.png)

</details>

### 从源码运行

在单独的源码目录和 Python 3.12 虚拟环境中运行。Windows 示例使用 PowerShell。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-studio.txt
.\.venv\Scripts\python.exe start.py
```

打开「＋ → 练习工程」可比较第二镜的两个版本。在设置中选择外部工具和模型路径。Registry 安装包仅含节点端，工作台源码和练习工程在本仓库。

[节点手册](docs/ComfyUI.md) · [工作台](docs/Studio.md) · [Agent 与 MCP](docs/Agents.md) · [第三方组件](THIRD_PARTY.md)

**云端生成默认关闭。** 云端工作流可能上传素材并产生费用，[启用前请核对授权与预算](docs/Cloud.md)。请勿把密钥保存到工作流或提交到仓库。

## 许可

仓库原创内容采用 [Apache License 2.0](LICENSE)。第三方工具和模型保留各自许可。

## T8star

[B 站](https://space.bilibili.com/385085361) · [YouTube](https://www.youtube.com/@T8star-Aix/) · [API](https://api.seedance.nz/sign-up?aff=5f4w) · [免费画廊](https://www.openzhenzhen.com) · [在线 AI 应用](https://www.runninghub.ai/zh-cn/user-center/1907375370302308353/userPost?inviteCode=rh-v1121) · [ComfyUI 整合包](https://pan.quark.cn/s/264edb7e36bd) · [Hugging Face](https://huggingface.co/t8star)

API 与在线应用链接含邀请参数。
