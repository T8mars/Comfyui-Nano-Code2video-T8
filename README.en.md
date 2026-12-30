# Nano-Code2video T8

[简体中文](README.md) · **English**　｜　[Download Studio](https://github.com/T8mars/Comfyui-Nano-Code2video-T8/releases/download/studio-v1.3.6/Nano-Code2video-Studio-T8-v1.3.6-Windows-x64.zip) · [ComfyUI workflows](example_workflows) · [Gallery and walkthrough](docs/showcase/README.en.md) · [Model](https://huggingface.co/t8star/Nano-Code2video-Comfy)

Build a short film from an editable 3D storyboard. Set the camera and lighting, cut to music and replace individual shots. Export MP4, Blender scenes, control passes and SRT subtitles.

## One shot, two camera moves

[![AURA shot two, a 75-degree orbit to the right alongside a 45-degree orbit to the left with a final hold](docs/showcase/orbit-ab.gif)](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/aura-b.mp4)

**A on the left** orbits 75° to the right. **B on the right** orbits 45° to the left and holds for eight frames. Only seconds 4–8 change. The first shot, last shot and score match.

**12-second MP4s with sound**　[A · Original](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/aura-a.mp4) · [B · New second shot](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/aura-b.mp4) · [Practice project](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/sample/AURA.nfilm) · [Workflow 03](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/example_workflows/03_Replace_Second_Shot.json)

| Start here | Try this first | Get it |
| --- | --- | --- |
| **Standalone Studio** | Compare two takes of shot two in the practice project | [Windows x64 · 1.3.6](https://github.com/T8mars/Comfyui-Nano-Code2video-T8/releases/download/studio-v1.3.6/Nano-Code2video-Studio-T8-v1.3.6-Windows-x64.zip) · [Checksum](https://github.com/T8mars/Comfyui-Nano-Code2video-T8/releases/tag/studio-v1.3.6) |
| **Native ComfyUI nodes** | Export a project and subtitles with workflow 16, no Blender required | [31 nodes](https://registry.comfy.org/nodes/nanolize-t8) · [16 workflows](example_workflows) |

Each app runs independently. Exchange projects with `.nfilm` files. Basic editing works without a model or API key.

> **Upgrading from Nanolize**　Studio 1.3.4 and earlier need one manual update. Close Studio, back up the installation and merge the contents of the new ZIP’s inner folder into your existing directory. Keep `Library`, `runtime`, `tools` and `models`. Start `Nano-Code2video Studio.exe`. Existing node IDs, workflows and model files still work. [Migration guide](docs/Paths.md)

## Studio

[![Live 3D preview with lighting controls and a shot scrubber](docs/showcase/studio-live.png)](docs/showcase/README.en.md)

1. [Download the ZIP](https://github.com/T8mars/Comfyui-Nano-Code2video-T8/releases/download/studio-v1.3.6/Nano-Code2video-Studio-T8-v1.3.6-Windows-x64.zip), extract it to a writable directory and open `Nano-Code2video Studio.exe`. The public ZIP excludes Python and model weights. On first launch, approve the download of a private Python runtime, UI dependencies, Blender, FFmpeg and llama.cpp. The launcher verifies about 800 MB of downloads. Allow 5 GB of free space.
2. Open **＋ → 练习工程** (practice project), select S02 and choose **实时 3D** (Live 3D). Drag the camera sliders or try front, side and back lighting under **光效动作**. Press Space to play the shot. The image refines when you stop. [Watch the orbit](docs/showcase/live-orbit.gif)
3. The CPU preview approximates lighting and requires no model or API key. Use **当前帧** to render a single frame or **拍本镜** to render the first, middle and last frames. Enable automatic updates under **更新与链接** in the lower right.

[Studio screenshots, camera motion and films](docs/showcase/README.en.md) · [Studio guide (中文)](docs/Studio.md) · [Agents and MCP (中文)](docs/Agents.md)

## ComfyUI

[![Workflow 01, from a product template through local rendering to the Save Video node](docs/showcase/comfy-product.png)](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/comfy-product.png)

Look for **Nano-Code2video T8** by `t8star` in Manager. Its [Registry](https://registry.comfy.org/nodes/nanolize-t8) ID remains `nanolize-t8` for compatibility. If Manager restricts installation, keep your security settings and [check the review status](https://api.comfy.org/nodes/nanolize-t8/versions?include_status_reason=true). Install only one copy.

Restart ComfyUI and find `T8/Nano-Code2video`. Use Python 3.11+ and a build with V3 nodes and native VIDEO support. Tested with ComfyUI 0.48.0. [Installation and paths](docs/Paths.md) · [Node guide (中文)](docs/ComfyUI.md) · [API examples](examples/api)

**Use your own project**　With node pack 1.3.2 or later, open workflow 01 and click **上传工程** (Upload project) in the first node. Select an `.nfilm` bundle or project JSON. The node selects it automatically and uses its shots and dimensions. To use a template again, set the project file to `-` and clear the JSON text. Hosted services must enable the extension and allow the file type.

**Download an original PNG or JSON below and drop it on the ComfyUI canvas.** Each PNG contains its workflow. Screenshots and recompressed images can lose this data.

| Workflow | Exercise | Drop into ComfyUI | Extra tools |
| --- | --- | --- | --- |
| 01 | Render and save a product film | [PNG](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/comfy-product.png) · [JSON](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/example_workflows/01_Product_Film.json) | Blender · FFmpeg · ffprobe |
| 02 | Keyframes, depth, normals and masks | [PNG](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/comfy-controls.png) · [JSON](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/example_workflows/02_First_Last_Controls.json) | Blender |
| 03 | Replace just the second shot | [PNG](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/comfy-replace.png) · [JSON](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/example_workflows/03_Replace_Second_Shot.json) | Blender · FFmpeg · ffprobe |
| 14 | Motion vectors and speed mask | [PNG](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/comfy-motion.png) · [JSON](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/example_workflows/14_Motion_Vectors.json) | Blender |
| 15 | Four views of one subject | [PNG](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/comfy-views.png) · [JSON](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/example_workflows/15_Four_Views.json) | Blender |
| 16 | Match lighting and export a project and subtitles | [PNG](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/comfy-handoff.png) · [JSON](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/example_workflows/16_Match_and_Handoff.json) | None |

[Full graphs and results](docs/showcase/README.en.md) · [Workflow 16 project](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/handoff.nfilm) · [Subtitles](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/docs/showcase/handoff.srt) · [All workflows](example_workflows)

## Films and control passes

<p align="center">
  <a href="https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/studio/media/aura.webm"><img width="32%" alt="Product film with headphones on a turntable" src="docs/showcase/aura.gif"></a>
  <a href="https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/studio/media/music.webm"><img width="32%" alt="Music video with a purple ring moving to the beat" src="docs/showcase/music.gif"></a>
  <a href="https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/studio/media/walk.webm"><img width="32%" alt="A tracking shot through an arcade" src="docs/showcase/walk.gif"></a>
</p>

**12-second WebMs with sound**　[Product film](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/studio/media/aura.webm) · [Music video](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/studio/media/music.webm) · [Gallery walkthrough](https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/studio/media/walk.webm) · [Shot boards](docs/showcase/README.en.md)

<p align="center">
  <a href="docs/showcase/README.en.md#tidal"><img width="19%" alt="Tidal color render" src="docs/showcase/tidal-rgb.png"></a>
  <a href="docs/showcase/README.en.md#tidal"><img width="19%" alt="Depth" src="docs/showcase/tidal-depth.png"></a>
  <a href="docs/showcase/README.en.md#tidal"><img width="19%" alt="Surface normals" src="docs/showcase/tidal-normal.png"></a>
  <a href="docs/showcase/README.en.md#tidal"><img width="19%" alt="Subject mask" src="docs/showcase/tidal-mask.png"></a>
  <a href="docs/showcase/README.en.md#tidal"><img width="19%" alt="Motion vectors" src="docs/showcase/tidal-motion.png"></a>
</p>

[Five passes from one frame of Tidal](docs/showcase/README.en.md#tidal)　Color, depth, normals, subject mask and motion vectors.

## Optional local director

Only the local AI director needs [Qwen3-1.7B-Q8_0.gguf · 1.83 GB](https://huggingface.co/t8star/Nano-Code2video-Comfy/resolve/main/Qwen3-1.7B-Q8_0.gguf?download=true) and `llama-completion`. [Model details and checksum](https://huggingface.co/t8star/Nano-Code2video-Comfy)

- **ComfyUI** looks in `ComfyUI/models/nano-code2video/` and the original `models/nanolize/` folder. [Workflow 09](example_workflows/09_Local_GGUF_Director.json) also calls Blender for the storyboard.
- **Studio** reads `models/` inside the installation. To share the same file, open **设置 → 模型与素材 → 选择 GGUF 文件** (Settings → Models and assets → Select GGUF) and click **保存并刷新**.

**Cloud generation is off by default.** Quotes may upload media. Generation may incur charges. [Check permissions and spending limits (中文)](docs/Cloud.md) before enabling it. Keep keys out of projects, workflows and source control.

<details>
<summary>Run Studio from source · Python 3.12 / Windows PowerShell</summary>

Run these commands in a separate checkout. Set tool paths in Settings.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-studio.txt
.\.venv\Scripts\python.exe start.py
```

The Registry package installs the nodes only. Studio source and its practice project are in this repository.

</details>

## License

Original work in this repository is licensed under the [Apache License 2.0](LICENSE). Third-party tools and weights retain their respective licenses.

## T8star

[Bilibili](https://space.bilibili.com/385085361) · [YouTube](https://www.youtube.com/@T8star-Aix/) · [API](https://api.seedance.nz/sign-up?aff=5f4w) · [Free gallery](https://www.openzhenzhen.com) · [AI apps](https://www.runninghub.ai/zh-cn/user-center/1907375370302308353/userPost?inviteCode=rh-v1121) · [ComfyUI bundle](https://pan.quark.cn/s/264edb7e36bd) · [Hugging Face](https://huggingface.co/t8star)

The API and AI app links include referral parameters.
