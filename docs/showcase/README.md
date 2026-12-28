# Nanolize 作品示例

[返回首页](../../README.md)　｜　**简体中文** · [English](README.en.md)

三部样片都长 12 秒，含原声。分镜表从左到右依次为每个镜头的首帧、中帧和尾帧。点击图片可打开原图。

## AURA · 耳机发布片

[下载有声样片](../../studio/media/aura.webm?raw=true) · [工作流 01](../../example_workflows/01_Product_Film.json) · [Studio 示例工程](../../sample/AURA.nfilm?raw=true)

先推近看耳机轮廓，再绕到耳罩细节。最后一镜拉远，把主体留在画面左侧，右侧留给片名。

![AURA 三镜分镜表](../../studio/media/product-board.jpg)

<details>
<summary>查看工作流 01 的 ComfyUI 连线</summary>

选择 `product` 模板，把工程交给「本地渲染」，再连接 Save Video 保存成片。

![从创建工程到渲染和保存视频的 ComfyUI 连线](comfy-product.png)

</details>

## 音乐短片

[下载有声样片](../../studio/media/music.webm?raw=true) · [工作流 05 · 节拍分镜](../../example_workflows/05_Music_Beats.json)

六个镜头围绕同一主体改变机位与布光。工作流 05 用节拍规划剪辑并输出分镜表。

![音乐短片六镜分镜表](../../studio/media/music-board.jpg)

## 空间漫游

[下载有声样片](../../studio/media/walk.webm?raw=true) · [工作流 06 · Blender 导出](../../example_workflows/06_Walk_Blender.json)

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
