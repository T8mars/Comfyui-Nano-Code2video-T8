# Nanolize T8

[简体中文](README.md) · **English**　｜　[Comfy Registry](https://registry.comfy.org/nodes/nanolize-t8) · [Model](https://huggingface.co/t8star/Nanolize-Comfy) · [Workflows](example_workflows)

Build a short film from editable 3D shots. Compare camera angles and lighting on a storyboard, replace a single take or cut to a beat, then export an MP4, a Blender scene, control passes and subtitles.

<p align="center">
  <a href="studio/media/aura.webm?raw=true"><img width="32%" alt="A dolly shot of AURA headphones on a turntable" src="docs/showcase/aura.gif"></a>
  <a href="studio/media/music.webm?raw=true"><img width="32%" alt="Violet rings in motion against a dark stage" src="docs/showcase/music.gif"></a>
  <a href="studio/media/walk.webm?raw=true"><img width="32%" alt="Camera moving through an arched gallery" src="docs/showcase/walk.gif"></a>
</p>

**12-second films with sound**　[AURA headphones](studio/media/aura.webm?raw=true) · [Music](studio/media/music.webm?raw=true) · [Gallery walkthrough](studio/media/walk.webm?raw=true)　｜　[Storyboards and control passes](docs/showcase/README.en.md)

**31 native nodes · 16 example workflows · Two independent apps**

ComfyUI and the desktop Studio run independently. They can share one GGUF file and exchange projects through `.nfilm` files. Basic editing works offline without weights or an API key.

## ComfyUI

> **1.3.0 is awaiting review.** The [Registry scan](https://api.comfy.org/nodes/nanolize-t8/versions?include_status_reason=true) shows `Flagged` with six `info` findings on environment access and local render, encoding and director processes. If Manager restricts installation, keep its security settings and wait for review.

Search for **Nanolize T8** by `t8star` in Manager. The `nightly` build tracks the GitHub main branch. To pin **1.3.0**, run this command in a ComfyUI workspace with Manager and Comfy CLI configured.

```bash
comfy node install --mode cache --no-deps nanolize-t8@1.3.0
```

For a manual install, extract the [Registry 1.3.0 ZIP](https://cdn.comfy.org/t8star/nanolize-t8/1.3.0/node.zip) into `ComfyUI/custom_nodes/nanolize-t8/` with `__init__.py` directly inside. Keep only one installation per host. [Git instructions](docs/Paths.md)

Restart ComfyUI and search for `Nanolize`. Use Python 3.11+ and a host with the V3 API and native VIDEO support. Tested on ComfyUI 0.48.0 using its existing PyTorch, NumPy and Pillow packages.

| Goal | Open this workflow | Additional requirements |
| --- | --- | --- |
| Check an offline export | [16 · Match lighting and export a project and SRT](example_workflows/16_Match_and_Handoff.json) | None |
| Make a 12-second headphone film | [01 · Render and save video](example_workflows/01_Product_Film.json) | Blender, FFmpeg and ffprobe |
| Extract endpoint frames, depth and normals | [02 · Control passes](example_workflows/02_First_Last_Controls.json) | Blender |
| Direct the second shot with a text prompt | [09 · Local director and storyboard](example_workflows/09_Local_GGUF_Director.json) | GGUF, llama-completion and Blender |

Open a template or drag JSON from `example_workflows` onto the canvas. Use the [API graphs](examples/api) for `/prompt`. Install the tools you need and add them to PATH or [configure absolute paths](docs/Paths.md). Place the optional [Qwen3 GGUF](https://huggingface.co/t8star/Nanolize-Comfy) in `ComfyUI/models/nanolize/`.

**[Workflow 16 · Offline export](example_workflows/16_Match_and_Handoff.json)** shortens the second shot to 48 frames, matches the lighting of the last two shots to the first, and exports a compact project and SRT subtitles.

[![ComfyUI graph for shot timing, lighting reuse, project export and subtitles](docs/showcase/comfy-handoff.png)](docs/showcase/comfy-handoff.png)

**Five outputs from one frame**　From left to right, RGB, depth, surface normals, subject mask and motion vectors. [Full images and related workflows](docs/showcase/README.en.md#tidal)

<p align="center">
  <img width="19%" alt="Tidal beauty render" src="docs/showcase/tidal-rgb.png">
  <img width="19%" alt="Depth" src="docs/showcase/tidal-depth.png">
  <img width="19%" alt="Surface normals" src="docs/showcase/tidal-normal.png">
  <img width="19%" alt="Subject mask" src="docs/showcase/tidal-mask.png">
  <img width="19%" alt="Motion vectors" src="docs/showcase/tidal-motion.png">
</p>

## Standalone Studio

**[Download Studio v1.3.4 for Windows x64](https://github.com/T8mars/Comfyui-Nanolize-T8/releases/download/studio-v1.3.4/Nanolize-Studio-T8-v1.3.4-Windows-x64.zip)** · [Release notes and checksum](https://github.com/T8mars/Comfyui-Nanolize-T8/releases/tag/studio-v1.3.4)

The ZIP excludes the Python runtime and model weights. Extract it to a writable directory and run `Nanolize Studio.exe`. After confirmation, setup downloads and verifies a private Python installation, UI libraries, Blender, FFmpeg and llama.cpp. Allow about 800 MB of downloads and 5 GB of disk space. Basic editing and rendering work offline after setup.

- Open **相机 → 运镜检查** to compare the camera path and focal length at the first, middle and last frames. Choose **定位到此帧** to return to that frame on the timeline. No render is needed.
- Select a shot and a camera move. **拍本镜** captures the selected shot and **拍全部** captures the sequence. Moves with a common starting pose share the first frame. The board opens on the middle frame. Compare the last frames or choose 单镜 → 动态预演 for motion playback.
- Open **任务** to review each aspect ratio. You can cancel a capture while Studio saves your edits. Choose **续渲** to reuse completed sizes after validation. Missing or modified outputs are rebuilt in a separate folder.
- Only the local GGUF director needs a model. [Download Qwen3-1.7B-Q8_0.gguf · 1.83 GB](https://huggingface.co/t8star/Nanolize-Comfy/resolve/main/Qwen3-1.7B-Q8_0.gguf?download=true) and put it in `models/`, or use 设置 → 模型与素材 → 选择 GGUF 文件 → 保存并刷新 to select an existing file. [Model card and checksum](https://huggingface.co/t8star/Nanolize-Comfy)
- Open **更新与链接** at the bottom right to check manually or enable automatic updates. Once enabled, Studio checks GitHub daily at launch, verifies the download and replaces `app/` on the next launch. Projects, models and the runtime stay in place.
- To update the launcher, close Studio, back up the installation and merge the contents of the ZIP’s inner folder into the installation root. If a required component is missing, close Studio and run `修复环境.cmd` to repair it.

![Studio showing the shot list, AURA playback, camera settings and audio timeline](docs/showcase/studio-timeline.png)

<details>
<summary>Inspect the camera move</summary>

![Camera orbit and azimuth curve at frame 48](docs/showcase/studio-motion.png)

</details>

### Run from source

Use a separate checkout and Python 3.12 virtual environment. These commands run in Windows PowerShell.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-studio.txt
.\.venv\Scripts\python.exe start.py
```

Open **＋ → 练习工程** to compare two takes of the second shot. Set tool and model paths in Settings. The Registry package installs the node side only. Studio and its practice project are available in this repository.

[Node guide (中文)](docs/ComfyUI.md) · [Studio (中文)](docs/Studio.md) · [Agent & MCP (中文)](docs/Agents.md) · [External components](THIRD_PARTY.md)

**Cloud access is off by default.** Cloud workflows may upload media and incur charges. [Review permissions and limits (中文)](docs/Cloud.md) before enabling them. Keep keys out of workflows and source control.

## License

Original work in this repository is licensed under the [Apache License 2.0](LICENSE). Third-party tools and weights retain their respective licenses.

## T8star

[Bilibili](https://space.bilibili.com/385085361) · [YouTube](https://www.youtube.com/@T8star-Aix/) · [API](https://api.seedance.nz/sign-up?aff=5f4w) · [Free gallery](https://www.openzhenzhen.com) · [AI apps](https://www.runninghub.ai/zh-cn/user-center/1907375370302308353/userPost?inviteCode=rh-v1121) · [ComfyUI bundle](https://pan.quark.cn/s/264edb7e36bd) · [Hugging Face](https://huggingface.co/t8star)

The API and AI app links include referral parameters.
