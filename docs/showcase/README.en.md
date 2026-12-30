# Nano-Code2video T8 · Gallery and walkthrough

[Project home](../../README.en.md)　｜　[简体中文](README.md) · **English**　｜　[Studio](#studio) · [ComfyUI](#comfyui) · [Shot boards](#aura) · [Tidal](#tidal)

What changes when you replace one shot? These two headphone films are 288-frame drafts at 24 fps. A frame comparison found 96 changed frames, all in shot two. The first and last 96 frames match, and the soundtracks are identical.

[![Right orbit on the left, left orbit with a hold on the right](orbit-ab.gif)](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/aura-b.mp4)

**MP4 · 640 × 360 · 12 s**　[A · Original](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/aura-a.mp4) · [B · New second shot](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/aura-b.mp4) · [Practice project](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/sample/AURA.nfilm)

## Studio

Open **＋ → 练习工程** (practice project). Select S02 on the left and **相机** (Camera) on the right. The timeline shows where the shot falls against the music.

![Studio with the three-shot timeline](studio-timeline.png)

**Live 3D**　Choose **实时 3D** and scrub through the orbit in S02. This sequence shows 36 frames captured in Studio. Click it to see the lighting controls.

[![Scrubbing the live preview of the S02 orbit](live-orbit.gif)](studio-live.png)

**Inspect motion**　Scrub **运镜检查**. In take A the azimuth moves from 27° to 102°. The path shows camera position and the curve shows how the angle changes. Click the animation for the full panel.

<p align="center"><a href="studio-motion.png"><img width="590" alt="Scrubbing the orbit and its angle curve" src="studio-orbit.gif"></a></p>

**Compare takes**　B also starts at 27°. It orbits left to −18° and holds for eight frames. The starting poses match. Select the middle or final frame and click **拍本镜** to shoot S02 alone. Live 3D follows your edits. A/B keeps the rendered takes available for comparison.

![Take A and B in the practice project](studio-compare.png)

[Download Studio 1.3.6](https://github.com/T8mars/Comfyui-Nano-Code2video-T8/releases/download/studio-v1.3.6/Nano-Code2video-Studio-T8-v1.3.6-Windows-x64.zip) · [Studio guide (中文)](../Studio.md)

## ComfyUI

Each graph below is an importable workflow. Open **Workflow PNG**, save the original and drop it on the ComfyUI canvas. Use JSON if the image was recompressed. The API links are for the host’s `/prompt` endpoint. [Setup and paths](../Paths.md)

### 16 · Match lighting and export a project and subtitles

**Start here, without a model or renderer.** Trim S02 to 48 frames and reuse S01 lighting. The three shots run for 96, 48 and 96 frames, or 10 seconds in total. The title appears at 6.5 seconds and stays until the end. Open the exported project in Studio.

[Workflow PNG](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/comfy-handoff.png) · [JSON](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/example_workflows/16_Match_and_Handoff.json) · [API](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/examples/api/16_Match_and_Handoff.json) · [Project](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/handoff.nfilm) · [SRT](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/handoff.srt)

[![ComfyUI 16 · Match lighting and export a project and subtitles](comfy-handoff.png)](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/comfy-handoff.png)

### 01 · Render and save a product film

Choose the `product` template, leave the shot ID empty and render the full timeline at `draft` quality. Connect the result to Save Video. Requires Blender, FFmpeg and ffprobe.

[Workflow PNG](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/comfy-product.png) · [JSON](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/example_workflows/01_Product_Film.json) · [API](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/examples/api/01_Product_Film.json) · [MP4 A](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/aura-a.mp4)

[![ComfyUI 01 · Render and save a product film](comfy-product.png)](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/comfy-product.png)

### 03 · Replace just the second shot

Keep the original take and branch off a 45° left orbit with an eight-frame hold. Feed the rendered shot back into the replacement node and assemble the film. Use the same tools as in 01.

[Workflow PNG](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/comfy-replace.png) · [JSON](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/example_workflows/03_Replace_Second_Shot.json) · [API](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/examples/api/03_Replace_Second_Shot.json) · [MP4 B](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/aura-b.mp4)

[![ComfyUI 03 · Replace just the second shot](comfy-replace.png)](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/comfy-replace.png)

### 02 · Keyframes, depth, normals and masks

Use Blender to capture S01. Compare the opening and closing compositions. Check spatial separation with depth and inspect the subject outline with the mask.

[Workflow PNG](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/comfy-controls.png) · [JSON](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/example_workflows/02_First_Last_Controls.json) · [API](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/examples/api/02_First_Last_Controls.json)

[![ComfyUI 02 · Keyframes, depth, normals and masks](comfy-controls.png)](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/comfy-controls.png)

### 14 · Motion vectors and speed mask

Inspect frame 48 of S02. The color map shows direction, and the speed mask identifies moving regions. Read the NPZ output for numerical data.

[Workflow PNG](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/comfy-motion.png) · [JSON](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/example_workflows/14_Motion_Vectors.json) · [API](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/examples/api/14_Motion_Vectors.json)

[![ComfyUI 14 · Motion vectors and speed mask](comfy-motion.png)](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/comfy-motion.png)

### 15 · Four views of one subject

Compare the front, left, back and right views. The first IMAGE output provides four individual frames. The grid makes it easy to check framing at a glance.

[Workflow PNG](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/comfy-views.png) · [JSON](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/example_workflows/15_Four_Views.json) · [API](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/examples/api/15_Four_Views.json)

[![ComfyUI 15 · Four views of one subject](comfy-views.png)](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/comfy-views.png)

<p align="center"><a href="aura-views.png"><img width="480" alt="Headphone views from workflow 15" src="aura-views.png"></a></p>

[All 16 workflows](../../example_workflows) · [Node guide (中文)](../ComfyUI.md)

## AURA

The next three examples are 12-second WebMs with sound. Each row shows one shot at its first, middle and last frames. In AURA, the camera pushes in, circles the ear cup and pulls back to make room for the title.

[Product film](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/studio/media/aura.webm) · [AURA.nfilm](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/sample/AURA.nfilm)

![AURA three-shot board](../../studio/media/product-board.jpg)

## Music

[Download the film](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/studio/media/music.webm) · [Workflow 05 · Beat-based storyboards](../../example_workflows/05_Music_Beats.json)

Six shots use different camera angles and lighting on the same subject. Workflow 05 plans the cuts from the beat and outputs a storyboard.

![Six shots from the music film](../../studio/media/music-board.jpg)

## Gallery walkthrough

[Download the film](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/studio/media/walk.webm) · [Workflow 06 · Blender export](../../example_workflows/06_Walk_Blender.json)

The camera moves into the arcade, tracks past the sculpture and looks back. Compare how the arches move against the subject across the three shots.

![Three shots from the gallery walkthrough](../../studio/media/walk-board.jpg)

## Tidal

Frame 30 of shot S05. All five views share the same camera pose. Select a pass name to open the 1280 × 720 original.

[RGB](tidal-rgb.png)

![The Tidal sculpture in shot S05](tidal-rgb.png)

| [Depth](tidal-depth.png) | [Surface normals](tidal-normal.png) |
| --- | --- |
| ![Depth](tidal-depth.png) | ![Surface normals](tidal-normal.png) |
| **[Subject mask](tidal-mask.png)** | **[Motion vectors](tidal-motion.png)** |
| ![Subject mask](tidal-mask.png) | ![Motion vectors](tidal-motion.png) |

Try [workflow 02](../../example_workflows/02_First_Last_Controls.json) for depth, normals and masks, or [workflow 14](../../example_workflows/14_Motion_Vectors.json) for motion vectors. Both starter graphs use the headphone project by default.
