# 工具与模型路径 · Paths

[简体中文](../README.md) · [English](https://github.com/T8mars/Comfyui-Nano-Code2video-T8/blob/main/README.en.md) · [Qwen3 GGUF](https://huggingface.co/t8star/Nano-Code2video-Comfy)

## 旧版升级 / Upgrading from Nanolize

**Studio**　1.3.4 及更早版本会按旧仓库地址筛选更新，可能提示找不到正式版。请退出并备份一次，将 [Studio 1.3.5](https://github.com/T8mars/Comfyui-Nano-Code2video-T8/releases/tag/studio-v1.3.5) ZIP 内层目录的文件合并到原安装目录。确认新 `app` 与原有 `runtime` 同级。保留 `Library`、`models`、`tools` 和 `runtime`，改用 `Nano-Code2video Studio.exe`。原来的绝对路径可继续使用。新版在「更新与链接」检查后续更新。

Studio 1.3.4 and earlier filter downloads by the previous repository name. Close Studio, back up your installation, and merge the inner folder of the 1.3.5 ZIP into that directory once. The new `app` folder should sit beside your existing `runtime`. Keep your library, models and tools. Launch `Nano-Code2video Studio.exe` and use **更新与链接** for future updates.

**ComfyUI**　保留现有安装和 `Library`。旧工程、节点 ID 和 `models/nanolize/` 继续可用。新导出默认放在 `output/Nano-Code2video/`，旧文件留在原目录。通过 Git 安装的用户可在现有插件目录中更新远端地址。

Keep your existing node folder and `Library`. Prior projects, node IDs and `models/nanolize/` remain compatible. New exports default to `output/Nano-Code2video/`. Older files stay in place. For Git installations only, run the following inside the existing plugin directory.

```bash
git remote set-url origin https://github.com/T8mars/Comfyui-Nano-Code2video-T8.git
git pull --ff-only
```

## ComfyUI

**用 Git 安装 / Install with Git**

在 ComfyUI 根目录执行下方命令并重启。已通过 Manager 或 ZIP 安装的用户可跳过。

Run this from the ComfyUI root and restart. Skip this step if you installed via Manager or ZIP.

```bash
git clone https://github.com/T8mars/Comfyui-Nano-Code2video-T8.git custom_nodes/Comfyui-Nano-Code2video-T8
```

**外部工具 / External tools**

先试运行示例 16。若只需工程和字幕交付，可跳过以下配置。工具可从宿主 PATH 查找。手动配置时，将下列 JSON 存为节点资料库的 `settings.local.json`，按实际位置修改。仅保留已安装的项目。重启宿主后运行「检查工程与时间码」查看工具状态。

Try workflow 16 first. Project and subtitle export work without additional tools. For rendering, make the tools available on the host PATH, or save the example below as `settings.local.json` in the node library. Adjust the paths, remove unused entries and restart ComfyUI. An explicit path takes precedence over PATH.

```json
{
  "blender": "D:/Apps/Blender/blender.exe",
  "ffmpeg": "D:/Apps/ffmpeg/bin/ffmpeg.exe",
  "ffprobe": "D:/Apps/ffmpeg/bin/ffprobe.exe",
  "llama": "D:/Apps/llama.cpp/llama-completion.exe",
  "models": ["D:/AI/Models/GGUF"],
  "assets": ["D:/Media/Products"],
  "cloud_enabled": false
}
```

| 项目 / Item | 默认位置 / Default | 可选设置 / Override |
| --- | --- | --- |
| 节点资料库 / Node library | `<node>/Library` | `NANOFILM_NODE_HOME` |
| 工作台源码 / Studio source | `<repo>/StudioLibrary` | `NANOFILM_HOME` |
| 节点成果 / Node exports | `ComfyUI/output/Nano-Code2video` | `exports` |
| 节点模型 / Model folders | `ComfyUI/models/nano-code2video`, `ComfyUI/models/nanolize`, `ComfyUI/models/llm` | `models` |
| 节点素材 / Input | `ComfyUI/input` | `assets` |

建议在更新前备份资料库，或通过环境变量将其放在插件外部。`models` 和 `assets` 是绝对路径数组。模型重名时可将 `local_gguf` 设为完整文件路径。可执行文件请从[上游](../THIRD_PARTY.md)取得。

Back up the library before upgrading or set its environment variable to a dedicated folder outside the plugin. Both `models` and `assets` accept lists of absolute directories. Set `local_gguf` to an absolute filename to resolve duplicate model names. See [upstream downloads](../THIRD_PARTY.md).

## Studio

在「设置」中选择工具和模型文件。工作台与节点可指向同一份权重。请为两端保留不同的资料库，避免混用设置或任务记录。

Use Settings to select the tools and GGUF. Both apps can use the same weights. Keep their libraries separate so their settings and jobs stay independent.
