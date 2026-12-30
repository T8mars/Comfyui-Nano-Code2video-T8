# Nano-Code2video Studio v1.3.6 · Windows x64

[中文文档](https://github.com/T8mars/Comfyui-Nano-Code2video-T8) · [English](https://github.com/T8mars/Comfyui-Nano-Code2video-T8/blob/main/README.en.md) · [离线手册](docs/handbook.html)

## 启动

1. 完整解压到本机可写目录，建议预留 5 GB。双击 `Nano-Code2video Studio.exe` 或 `一键启动.bat`。
2. ZIP 不含 Python 和模型。首次运行确认后，启动器联网下载约 800 MB，核验 SHA-256，再把 Python 3.12、界面依赖和工具装到本目录。已有完整环境时直接启动。无需安装系统 Python 或 ComfyUI。
3. 下载中断可再次双击。若界面组件或工具缺失，退出工作台后运行 `修复环境.cmd` 补齐组件。旧目录和安装日志保留在 `.setup`。显示异常时可运行 `Diagnose.cmd`。
4. 点底栏「终止当前任务」可取消当前拍摄，等待保存时也有效，镜头修改仍会保存。右上角「终止」可停止本窗口全部渲染任务或退出。也可使用 `终止工作台.cmd`。

## 拍分镜

点 **实时 3D**，拖动相机滑杆，或在 **光效动作** 点顺光、侧光、逆光。空格播放当前镜头，拖动下方进度条逐帧检查，停下后自动细化。CPU 草图用于检查构图和光影，点 **当前帧** 核对实际渲染效果。选用替换视频时，实时 3D 只显示原场景。

选中镜头，调整运镜，点「拍本镜」或「拍全部」。同一起点的运镜首帧相同，默认显示中帧。点尾帧比较终点，用「单镜 → 动态预演」看连续运动。在成果库打开单帧时会定位到实际拍摄帧。基础剪辑、拍摄、导出与快速指令不需要大模型或 API 密钥。

在「任务」中点画幅名称可分别查看成果。多画幅任务中断后点「续渲」，程序会验证已完成的画幅。文件有变化时另建输出目录，保留原文件。

## 可选本地编导

手动[下载 Qwen3-1.7B-Q8_0.gguf · 1.83 GB](https://huggingface.co/t8star/Nano-Code2video-Comfy/resolve/main/Qwen3-1.7B-Q8_0.gguf?download=true)。在安装目录新建 `models` 文件夹并放入权重，或在「设置 → 模型与素材 → 选择 GGUF 文件」中指定外部路径，点「保存并刷新」。在「智能编导」选择「本地 GGUF」。[模型校验与许可](https://huggingface.co/t8star/Nano-Code2video-Comfy)

## 更新

右下角「更新与链接」支持手动检查及自动更新。自动更新默认关闭。开启后每天首次启动检查一次 GitHub，发现新版会下载并校验，下次启动替换 `app`。旧版保存在 `.updates`，新版没能完成启动时，下次启动会尝试恢复旧版。更新不改动 `Library`、`models`、`runtime` 或 `tools`。启动器及运行环境如需升级，请按对应发行说明手动更新。

原 Nanolize Studio 1.3.4 及更早版本需手动升级一次。退出并备份后，将新版 ZIP 内层目录的内容合并到原目录，确保 `app` 与原有 `runtime` 同级。保留 `Library`、`models`、`tools` 和 `runtime`。改用 `Nano-Code2video Studio.exe`，并将旧快捷方式指向新程序。

[作品与操作示例](docs/handbook.html#Showcase) · [可拖入 ComfyUI 的工作流图](docs/showcase) · [升级与路径](docs/Paths.md)

## T8star

[B 站](https://space.bilibili.com/385085361) · [YouTube](https://www.youtube.com/@T8star-Aix/) · [API](https://api.seedance.nz/sign-up?aff=5f4w) · [免费画廊](https://www.openzhenzhen.com) · [在线 AI 应用](https://www.runninghub.ai/zh-cn/user-center/1907375370302308353/userPost?inviteCode=rh-v1121) · [ComfyUI 整合包](https://pan.quark.cn/s/264edb7e36bd) · [Hugging Face](https://huggingface.co/t8star)

API 与在线应用链接含邀请参数。云端任务可能上传选定素材并产生费用，提交前请核对授权及预算。

[Apache License 2.0](LICENSE) · [第三方组件](THIRD_PARTY.md)
