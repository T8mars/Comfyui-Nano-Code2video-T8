# Nano-Code2video T8

**简体中文** · [English](README.en.md)　｜　[下载 Studio](https://github.com/T8mars/Comfyui-Nano-Code2video-T8/releases/download/studio-v1.3.6/Nano-Code2video-Studio-T8-v1.3.6-Windows-x64.zip) · [ComfyUI 工作流](example_workflows) · [作品与教程](docs/showcase/README.md) · [模型](https://huggingface.co/t8star/Nano-Code2video-Comfy)

用 3D 分镜制作短片。调整机位和灯光，按音乐安排剪辑，再把选中的镜头换进成片。可导出 MP4、Blender 工程、控制图和 SRT 字幕。

## 同一个镜头，两种运镜

[![AURA 第二镜左右对照，左侧向右环绕 75 度，右侧向左环绕 45 度并在结尾停住](docs/showcase/orbit-ab.gif)](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/aura-b.mp4)

**左 A** 向右环绕 75°。**右 B** 向左环绕 45°，末尾停 8 帧。只改了第 4 至 8 秒，首尾两镜和配乐相同。

**12 秒有声 MP4**　[A · 原版](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/aura-a.mp4) · [B · 替换第二镜](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/aura-b.mp4) · [下载练习工程](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/sample/AURA.nfilm) · [工作流 03](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/example_workflows/03_Replace_Second_Shot.json)

| 选择入口 | 第一次试用 | 获取方式 |
| --- | --- | --- |
| **Studio 独立工作台** | 打开练习工程，切换第二镜的两个版本 | [Windows x64 · 1.3.6](https://github.com/T8mars/Comfyui-Nano-Code2video-T8/releases/download/studio-v1.3.6/Nano-Code2video-Studio-T8-v1.3.6-Windows-x64.zip) · [校验文件](https://github.com/T8mars/Comfyui-Nano-Code2video-T8/releases/tag/studio-v1.3.6) |
| **ComfyUI 原生节点** | 用工作流 16 导出工程和字幕，无需 Blender | [31 个节点](https://registry.comfy.org/nodes/nanolize-t8) · [16 套工作流](example_workflows) |

两端可独立运行，用 `.nfilm` 交换工程。基础功能无需模型或 API 密钥。

> **原 Nanolize 用户**　Studio 1.3.4 及更早版本需要手动升级一次。退出并备份后，将新版 ZIP 内层目录的内容合并到原安装目录，保留 `Library`、`runtime`、`tools` 和 `models`，改用 `Nano-Code2video Studio.exe` 启动。节点 ID、旧工作流和模型文件沿用原来的即可。[迁移说明](docs/Paths.md)

## Studio 工作台

[![实时 3D 工作台，右侧切换灯位，下方拖动镜头进度](docs/showcase/studio-live.png)](docs/showcase/README.md)

1. [下载并解压](https://github.com/T8mars/Comfyui-Nano-Code2video-T8/releases/download/studio-v1.3.6/Nano-Code2video-Studio-T8-v1.3.6-Windows-x64.zip)到可写目录，双击 `Nano-Code2video Studio.exe`。公开 ZIP 不含 Python 和模型。首次确认后启动器下载并校验私有 Python、界面组件、Blender、FFmpeg 和 llama.cpp，约 800 MB，建议预留 5 GB。
2. 进入 **＋ → 练习工程**，选 S02，点 **实时 3D**。拖动相机滑杆，或在 **光效动作** 切换顺光、侧光、逆光。空格播放本镜，停下后画面自动细化。[看运镜动图](docs/showcase/live-orbit.gif)
3. 预览用 CPU 估算光影，无需模型或 API。点 **当前帧** 试拍，点 **拍本镜** 拍首、中、尾帧。右下角 **更新与链接** 可开启自动更新。

[查看工作台全景、运镜动图与样片](docs/showcase/README.md) · [Studio 手册](docs/Studio.md) · [Agent 与 MCP](docs/Agents.md)

## ComfyUI 节点

[![工作流 01，从产品模板到本地渲染，输出连接到保存视频节点](docs/showcase/comfy-product.png)](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/comfy-product.png)

在 Manager 查找 **Nano-Code2video T8**，发布者 `t8star`。为兼容旧工作流，[Registry](https://registry.comfy.org/nodes/nanolize-t8) 标识保留 `nanolize-t8`。若 Manager 限制安装，请保留安全设置并[查看版本审核状态](https://api.comfy.org/nodes/nanolize-t8/versions?include_status_reason=true)。已有安装无需再装一份。

重启后搜索 `T8/Nano-Code2video`。使用 Python 3.11+ 和支持 V3、原生 VIDEO 的 ComfyUI，已在 0.48.0 验证。[安装与工具路径](docs/Paths.md) · [节点手册](docs/ComfyUI.md) · [API 示例](examples/api)

**用自己的工程**　节点 1.3.2 起，打开示例 01，点第一个节点的 **上传工程**，选 `.nfilm` 或工程 JSON。上传后自动选中，保留工程中的镜头和画幅。要用模板，把「工程文件」切回 `-` 并清空手填 JSON。云端需加载节点前端扩展并允许相应文件类型。

**下载下表中的 PNG 原图或 JSON，拖进 ComfyUI 画布。** PNG 内嵌了工作流，截图或转存压缩后可能丢失节点数据。

| 工作流 | 练习内容 | 拖入画布 | 额外工具 |
| --- | --- | --- | --- |
| 01 | 耳机短片 · 渲染并保存视频 | [PNG](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/comfy-product.png) · [JSON](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/example_workflows/01_Product_Film.json) | Blender · FFmpeg · ffprobe |
| 02 | 首尾帧、深度、法线与遮罩 | [PNG](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/comfy-controls.png) · [JSON](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/example_workflows/02_First_Last_Controls.json) | Blender |
| 03 | 只换第二镜，再合成全片 | [PNG](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/comfy-replace.png) · [JSON](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/example_workflows/03_Replace_Second_Shot.json) | Blender · FFmpeg · ffprobe |
| 14 | 运动矢量与速度遮罩 | [PNG](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/comfy-motion.png) · [JSON](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/example_workflows/14_Motion_Vectors.json) | Blender |
| 15 | 同一主体的四个视角 | [PNG](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/comfy-views.png) · [JSON](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/example_workflows/15_Four_Views.json) | Blender |
| 16 | 跨镜匹配灯光并导出工程与字幕 | [PNG](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/comfy-handoff.png) · [JSON](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/example_workflows/16_Match_and_Handoff.json) | 无 |

[查看全部连线与效果图](docs/showcase/README.md) · [工作流 16 的工程](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/handoff.nfilm) · [字幕](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/handoff.srt) · [更多工作流](example_workflows)

## 样片与控制图

<p align="center">
  <a href="https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/studio/media/aura.webm"><img width="32%" alt="耳机发布片，镜头从转台全景推近" src="docs/showcase/aura.gif"></a>
  <a href="https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/studio/media/music.webm"><img width="32%" alt="音乐短片，紫色光环随节拍转动" src="docs/showcase/music.gif"></a>
  <a href="https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/studio/media/walk.webm"><img width="32%" alt="空间漫游，沿拱廊向展品推进" src="docs/showcase/walk.gif"></a>
</p>

**12 秒有声 WebM**　[耳机发布片](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/studio/media/aura.webm) · [音乐短片](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/studio/media/music.webm) · [空间漫游](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/studio/media/walk.webm) · [逐镜分镜表](docs/showcase/README.md)

<p align="center">
  <a href="docs/showcase/README.md#tidal"><img width="19%" alt="潮汐环彩色画面" src="docs/showcase/tidal-rgb.png"></a>
  <a href="docs/showcase/README.md#tidal"><img width="19%" alt="深度图" src="docs/showcase/tidal-depth.png"></a>
  <a href="docs/showcase/README.md#tidal"><img width="19%" alt="表面法线" src="docs/showcase/tidal-normal.png"></a>
  <a href="docs/showcase/README.md#tidal"><img width="19%" alt="主体遮罩" src="docs/showcase/tidal-mask.png"></a>
  <a href="docs/showcase/README.md#tidal"><img width="19%" alt="运动矢量" src="docs/showcase/tidal-motion.png"></a>
</p>

[《潮汐环》同一帧的五种输出](docs/showcase/README.md#tidal)　彩色画面、深度、法线、主体遮罩、运动矢量。

## 可选编导模型

仅使用本地智能编导时需要 [Qwen3-1.7B-Q8_0.gguf · 1.83 GB](https://huggingface.co/t8star/Nano-Code2video-Comfy/resolve/main/Qwen3-1.7B-Q8_0.gguf?download=true) 和 `llama-completion`。[模型说明与校验值](https://huggingface.co/t8star/Nano-Code2video-Comfy)

- **ComfyUI** 将模型放在 `ComfyUI/models/nano-code2video/`。节点也会读取原来的 `models/nanolize/`。[示例 09](example_workflows/09_Local_GGUF_Director.json) 还会用 Blender 试拍。
- **Studio** 放在安装目录的 `models/` 内，或从 **设置 → 模型与素材 → 选择 GGUF 文件 → 保存并刷新** 指向同一份权重。

**云端生成默认关闭。** 询价可能上传素材，提交生成可能产生费用。[启用前请核对授权和预算](docs/Cloud.md)。请勿将密钥写入工程、工作流或仓库。

<details>
<summary>从源码启动 Studio · Python 3.12 / Windows PowerShell</summary>

在独立的源码目录中运行以下命令，在设置中指定工具路径。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-studio.txt
.\.venv\Scripts\python.exe start.py
```

Registry 安装包只包含节点端。Studio 源码与练习工程在本仓库。

</details>

## 许可

仓库原创内容采用 [Apache License 2.0](LICENSE)。第三方工具和模型保留各自许可。

## T8star

[B 站](https://space.bilibili.com/385085361) · [YouTube](https://www.youtube.com/@T8star-Aix/) · [API](https://api.seedance.nz/sign-up?aff=5f4w) · [免费画廊](https://www.openzhenzhen.com) · [在线 AI 应用](https://www.runninghub.ai/zh-cn/user-center/1907375370302308353/userPost?inviteCode=rh-v1121) · [ComfyUI 整合包](https://pan.quark.cn/s/264edb7e36bd) · [Hugging Face](https://huggingface.co/t8star)

API 与在线应用链接含邀请参数。
