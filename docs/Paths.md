# 工具与模型路径 · Paths

[简体中文](../README.md) · [English](../README.en.md) · [Qwen3 GGUF](https://huggingface.co/t8star/Nanolize-Comfy)

## ComfyUI

**用 Git 安装 / Install with Git**

在 ComfyUI 根目录执行下方命令并重启。已通过 Manager 或 ZIP 安装的用户可跳过。

Run this from the ComfyUI root and restart. Skip this step if you installed via Manager or ZIP.

```bash
git clone https://github.com/T8mars/Comfyui-Nanolize-T8.git custom_nodes/nanolize-t8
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
| 节点成果 / Node exports | `ComfyUI/output/Nanolize` | `exports` |
| 节点模型 / Model folders | `ComfyUI/models/nanolize`, `ComfyUI/models/llm` | `models` |
| 节点素材 / Input | `ComfyUI/input` | `assets` |

建议在更新前备份资料库，或通过环境变量将其放在插件外部。`models` 和 `assets` 是绝对路径数组。模型重名时可将 `local_gguf` 设为完整文件路径。可执行文件请从[上游](../THIRD_PARTY.md)取得。

Back up the library before upgrading or set its environment variable to a dedicated folder outside the plugin. Both `models` and `assets` accept lists of absolute directories. Set `local_gguf` to an absolute filename to resolve duplicate model names. See [upstream downloads](../THIRD_PARTY.md).

## Studio

在「设置」中选择工具和模型文件。工作台与节点可指向同一份权重。请为两端保留不同的资料库，避免混用设置或任务记录。

Use Settings to select the tools and GGUF. Both apps can use the same weights. Keep their libraries separate so their settings and jobs stay independent.
