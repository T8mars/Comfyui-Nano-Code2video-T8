# Nanolize examples

[Back to the project](../../README.en.md)　｜　[简体中文](README.md) · **English**

Each film runs for 12 seconds and includes audio. The storyboards show the first, middle and last frames of each shot from left to right. Open any image at full size to inspect the composition.

## AURA headphones

[Download the film](../../studio/media/aura.webm?raw=true) · [Workflow 01](../../example_workflows/01_Product_Film.json) · [Studio sample project](../../sample/AURA.nfilm?raw=true)

The camera pushes in to establish the silhouette, circles the ear cup, then pulls back to leave room for the title on the right.

![AURA storyboard with three product shots](../../studio/media/product-board.jpg)

<details>
<summary>View workflow 01 in ComfyUI</summary>

Choose the `product` template, connect the project to the local render node and send its video output to Save Video.

![ComfyUI project, render and Save Video connections](comfy-product.png)

</details>

## Music

[Download the film](../../studio/media/music.webm?raw=true) · [Workflow 05 · Beat-based storyboards](../../example_workflows/05_Music_Beats.json)

Six shots use different camera angles and lighting on the same subject. Workflow 05 plans the cuts from the beat and outputs a storyboard.

![Six shots from the music film](../../studio/media/music-board.jpg)

## Gallery walkthrough

[Download the film](../../studio/media/walk.webm?raw=true) · [Workflow 06 · Blender export](../../example_workflows/06_Walk_Blender.json)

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
