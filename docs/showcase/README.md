# Nano-Code2video T8 · 作品与操作示例

[返回首页](../../README.md)　｜　**简体中文** · [English](README.en.md)　｜　[Studio](#studio) · [ComfyUI](#comfyui) · [分镜表](#aura) · [Tidal](#tidal)

只改一镜，其他画面和配乐会变吗？这里用同一支耳机短片演示。A 和 B 都是 24 fps、共 288 帧的草稿。逐帧比对，两端各 96 帧相同，只有第二镜的 96 帧发生变化。两版音轨一致。

[![左侧右绕，右侧左绕并停顿](orbit-ab.gif)](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/aura-b.mp4)

**MP4 · 640 × 360 · 12 s**　[A · 原版](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/aura-a.mp4) · [B · 替换第二镜](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/aura-b.mp4) · [下载练习工程](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/sample/AURA.nfilm)

## Studio

打开 **＋ → 练习工程**。左侧选 S02，右侧点 **相机**。下方的时间线能看出第二镜在配乐中的位置。

![Studio 主界面与三镜时间线](studio-timeline.png)

**实时 3D**　点中央预览区的「实时 3D」，拖动进度条检查 S02 的完整环绕。下图按时间顺序截取 36 个工作台画面。点图查看布光面板。

[![实时预览 S02 从起点绕向终点](live-orbit.gif)](studio-live.png)

**看运镜**　在 **运镜检查** 拖动滑块。A 版方位从 27° 变到 102°。轨迹图显示相机走到哪里，曲线显示角度如何变化。点击动图查看完整面板。

<p align="center"><a href="studio-motion.png"><img width="590" alt="拖动运镜检查滑块查看环绕轨迹和曲线" src="studio-orbit.gif"></a></p>

**比较两个版本**　B 版也从 27° 起拍，向左绕到 −18°，尾部停顿 8 帧。两版首帧的机位相同。选中帧或尾帧，再用 **拍本镜** 检查构图。实时 3D 会跟随修改，A/B 对比保留已渲染的版本。

![练习工程中 A、B 两条候选镜头的实拍对照](studio-compare.png)

[下载 Studio 1.3.6](https://github.com/T8mars/Comfyui-Nano-Code2video-T8/releases/download/studio-v1.3.6/Nano-Code2video-Studio-T8-v1.3.6-Windows-x64.zip) · [工作台手册](../Studio.md)

## ComfyUI

每张节点连线图都包含可导入的工作流。点击 **工作流原图**，保存为 PNG 后拖入 ComfyUI 画布。如果图片被压缩过，改用 JSON。API 链接供宿主 `/prompt` 调用。 [安装与路径](../Paths.md)

### 16 · 跨镜匹配灯光并导出工程与字幕

**从这里开始，无需模型和渲染工具。** 将 S02 缩至 48 帧，复用 S01 的灯光。导出的工程有 96、48、96 帧三镜，共 10 秒。字幕从 6.5 秒出现，持续到片尾。可将工程导回 Studio。

[工作流原图](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/comfy-handoff.png) · [JSON](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/example_workflows/16_Match_and_Handoff.json) · [API](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/examples/api/16_Match_and_Handoff.json) · [工程](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/handoff.nfilm) · [SRT](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/handoff.srt)

[![ComfyUI 16 · 跨镜匹配灯光并导出工程与字幕](comfy-handoff.png)](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/comfy-handoff.png)

### 01 · 耳机短片 · 渲染并保存视频

从 `product` 模板开始，留空镜头 ID，以 `draft` 渲染全片，再交给「保存视频」。需要 Blender、FFmpeg 和 ffprobe。

[工作流原图](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/comfy-product.png) · [JSON](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/example_workflows/01_Product_Film.json) · [API](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/examples/api/01_Product_Film.json) · [MP4 A](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/aura-a.mp4)

[![ComfyUI 01 · 耳机短片 · 渲染并保存视频](comfy-product.png)](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/comfy-product.png)

### 03 · 只换第二镜，再合成全片

保留原镜头，新建向左环绕 45° 的版本，尾部停 8 帧。将第二镜的渲染结果接入「回填替换片段」，再合成全片。需要与 01 相同的工具。

[工作流原图](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/comfy-replace.png) · [JSON](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/example_workflows/03_Replace_Second_Shot.json) · [API](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/examples/api/03_Replace_Second_Shot.json) · [MP4 B](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/aura-b.mp4)

[![ComfyUI 03 · 只换第二镜，再合成全片](comfy-replace.png)](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/comfy-replace.png)

### 02 · 首尾帧、深度、法线与遮罩

用 Blender 试拍 S01。对照首尾构图，用深度判断前后关系，用遮罩检查主体轮廓。

[工作流原图](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/comfy-controls.png) · [JSON](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/example_workflows/02_First_Last_Controls.json) · [API](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/examples/api/02_First_Last_Controls.json)

[![ComfyUI 02 · 首尾帧、深度、法线与遮罩](comfy-controls.png)](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/comfy-controls.png)

### 14 · 运动矢量与速度遮罩

检查 S02 的第 48 帧。彩色图显示方向，速度遮罩标出运动区域。需要数值时可读取节点输出的 NPZ 文件。

[工作流原图](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/comfy-motion.png) · [JSON](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/example_workflows/14_Motion_Vectors.json) · [API](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/examples/api/14_Motion_Vectors.json)

[![ComfyUI 14 · 运动矢量与速度遮罩](comfy-motion.png)](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/comfy-motion.png)

### 15 · 同一主体的四个视角

按正面、左侧、背面、右侧对照耳机的结构与留白。第一路 IMAGE 是四张独立画面，四宫格便于快速审阅。

[工作流原图](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/comfy-views.png) · [JSON](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/example_workflows/15_Four_Views.json) · [API](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/examples/api/15_Four_Views.json)

[![ComfyUI 15 · 同一主体的四个视角](comfy-views.png)](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/comfy-views.png)

<p align="center"><a href="aura-views.png"><img width="480" alt="工作流 15 耳机四视角原图" src="aura-views.png"></a></p>

[全部 16 套工作流](../../example_workflows) · [节点手册](../ComfyUI.md)

## AURA

以下三部样片均为 12 秒有声 WebM。分镜表每行代表一镜，从左到右依次为首帧、中帧和尾帧。耳机发布片先推近，再环绕耳罩，最后拉远，为片名留出空间。

[耳机发布片](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/studio/media/aura.webm) · [AURA.nfilm](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/sample/AURA.nfilm)

![AURA 三镜分镜表](../../studio/media/product-board.jpg)

## 音乐短片

[下载有声样片](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/studio/media/music.webm) · [工作流 05 · 节拍分镜](../../example_workflows/05_Music_Beats.json)

六个镜头围绕同一主体改变机位与布光。工作流 05 用节拍规划剪辑并输出分镜表。

![音乐短片六镜分镜表](../../studio/media/music-board.jpg)

## 空间漫游

[下载有声样片](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/studio/media/walk.webm) · [工作流 06 · Blender 导出](../../example_workflows/06_Walk_Blender.json)

沿拱廊推进，贴近展品横移，再回望入口。观察前景拱门与远处展品的相对位移，可以比较三段运镜。

![空间漫游三镜分镜表](../../studio/media/walk-board.jpg)

## Tidal

《潮汐环》第五镜的第 30 帧。五张图来自同一机位，点击通道名可查看 1280 × 720 原图。

[彩色画面](tidal-rgb.png)

![潮汐环第五镜彩色画面](tidal-rgb.png)

| [深度](tidal-depth.png) | [表面法线](tidal-normal.png) |
| --- | --- |
| ![深度图](tidal-depth.png) | ![表面法线图](tidal-normal.png) |
| **[主体遮罩](tidal-mask.png)** | **[运动矢量](tidal-motion.png)** |
| ![主体遮罩](tidal-mask.png) | ![运动矢量](tidal-motion.png) |

用 [工作流 02](../../example_workflows/02_First_Last_Controls.json) 查看深度、法线与遮罩，用 [工作流 14](../../example_workflows/14_Motion_Vectors.json) 查看运动矢量。两套入门工作流默认使用耳机工程。
