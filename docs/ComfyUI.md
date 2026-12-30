# ComfyUI 原生节点

## 安装

Registry 安装时搜索 `Nano-Code2video T8`，核对发布者 `t8star`。[Registry ID](https://registry.comfy.org/nodes/nanolize-t8) 保留 `nanolize-t8`，旧工作流可直接使用。首次安装与已有 Git 仓库升级请看[安装与路径](Paths.md)。若 Manager 限制安装，请保留安全设置并[查看审核状态](https://api.comfy.org/nodes/nanolize-t8/versions?include_status_reason=true)。只保留一份插件。重启后节点位于 `T8/Nano-Code2video`。工作流模板在 `example_workflows`，可从模板菜单打开或直接把 JSON 拖入画布。[示例页](https://github.com/T8mars/Comfyui-Nano-Code2video-T8/blob/main/docs/showcase/README.md)还有 6 张含工作流数据的 PNG，下载原图后同样可以拖入画布。`examples/api` 供客户端提交到宿主 `/prompt` 的 `prompt` 字段。

节点使用 [V3 接口](https://docs.comfy.org/custom-nodes/v3_migration)，需有 `comfy_api.latest`、原生 VIDEO 支持及 Python 3.11 以上。实测宿主 0.48.0。使用宿主已有的 Torch、NumPy、Pillow，不要求替换宿主 Python、CUDA 或 Torch。旧宿主提示找不到 `comfy_api.latest` 或 `InputImpl` 时，请用支持该接口的宿主。

- 先用 `16_Match_and_Handoff.json` 试运行。它会输出一份精简工程和 SRT 字幕，无需渲染器或模型。
- 本地 3D 渲染使用 Blender 4.5 LTS，合成、音乐分析与编码使用 FFmpeg 和 ffprobe。可选的本地编导使用 llama-completion 和 [Qwen3 GGUF](https://huggingface.co/t8star/Nano-Code2video-Comfy)。
- 推荐使用启动 ComfyUI 时的 PATH。也可以在本机资料库的 `settings.local.json` 中填写程序绝对路径，参考[配置示例](Paths.md)。移动工具后请更新配置并重启。
- 本地已有文件仍可从宿主 `input` 或已配置的素材目录选择。下拉项的数字前缀表示根目录序号。可选的编导 GGUF 放在宿主 `models/nano-code2video`、`models/llm`、旧的 `models/nanolize`，或通过 [额外模型路径](https://docs.comfy.org/basic-concepts/models) 已注册的 `nano-code2video`、`nanolize`、`llm`、`gguf`、`text_encoders` 目录。共享模型只需两端选同一文件夹。重名时在本机配置中指定完整路径。
- 缓存、任务和项目默认在节点自己的 `Library`。进程启动前可通过 `NANOFILM_NODE_HOME` 指向另一个专用目录。成果默认在宿主 `output/Nano-Code2video`，也可通过设置修改。宿主「保存视频」会另存一份到其设定位置。

## 从浏览器上传工程和素材

1. 用 1.3.2 或更新版本的节点打开示例 01。点第一个「新建 / 读取工程」节点底部的 **上传工程**，选择 [AURA.nfilm 练习工程](https://github.com/T8mars/Comfyui-Nano-Code2video-T8/raw/main/sample/AURA.nfilm) 或自己的文件。上传到当前 ComfyUI 后，「工程文件」会自动选中服务器返回的文件名。
2. 选中的工程优先于手填 JSON 和模板，保留文件中的镜头、画幅、帧率和配乐。连接自定义音乐可覆盖配乐。要恢复模板，选 `-` 并清空手填 JSON。`.nfilm` 包含素材，工程 JSON 只含清单。ComfyUI 工作流 JSON 请直接拖入画布。
3. 只检查工程时，连接「导入工程包 → 检查工程与时间码」，同样点 **上传工程**。练习工程有 S01、S02、S03 共 288 帧，3 个素材齐全。连接「导出可编辑工程」运行后，点 **下载导出文件** 可取回保存在宿主输出目录内的文件。

| 其他素材 | 如何上传 |
| --- | --- |
| GLB 模型、HDR / EXR 环境光 | 在「资产与布景」分别点 **上传 3D 模型**、**上传环境光**。请将依赖材质打包进单个 GLB 2.0 |
| 贴图、参考图 | 用「加载图像」上传后，接「资产与布景」的贴图输入或「询价」的图像输入 |
| 自定义配乐 | 用「加载音频」上传后，接工程、节拍分析或剪辑节点的 AUDIO 输入 |
| 替换镜头 | 用「加载视频」上传后，接「回填替换片段」或剪辑节点的 VIDEO 输入，示例 03 演示替换第二镜 |

上传使用当前 ComfyUI 的文件服务，无需打开服务器目录。工作流只保存文件引用。换实例或文件过期后请重新上传。云端需允许自定义前端扩展、对应的文件类型和大小，更新节点后请刷新页面。

## 从示例开始

| 文件开头 | 做什么 | 建议试改 |
| --- | --- | --- |
| 01 Product Film | 建工程 → 本地渲染 → 保存视频 | 先用 draft，留空镜头 ID 可合成 12 秒全片 |
| 02 First Last Controls | 同一次试拍取首尾、深度、法线、主体遮罩 | 切换 first、middle、last 和 all_three，按需接其他图像节点 |
| 03 Replace Second Shot | 新机位渲染第二镜，回填后合成 | 断开「回填替换片段」的视频输入，接自己的「加载视频」输出，断开无用的原渲染分支 |
| 04 Director Board | 本地规则给出运镜提议并拍分镜板 | 改角度和停顿数，对照关闭或开启应用后的结果 |
| 05 Music Beats | 分析节拍和重排切点 | 给工程接一条 AUDIO，检查每镜拍数和尾镜长度 |
| 06 Walk Blender | 导出漫游场景 | 打开独立 .blend 文件继续调灯和相机 |
| 07 Project Exchange | 将副本存进节点项目库，另导出 .nfilm | 下载导出包，在「导入工程包」点「上传工程」开启新分支 |
| 08 Optional Cloud Disabled | 首尾帧 → 询价 → 付费提交 → 查询 → 视频 | 默认关闭。演示连接顺序，未授权时预期会停止。请先看 [费用与授权](Cloud.md) |
| 09 Local GGUF Director | 用本地 Qwen3 规划镜头 | 示例会应用提案并调用 Blender 试拍。只看建议时，把「编导提议」的文字输出接到预览，断开后续应用和拍摄分支 |
| 10 Original Score | 导出原配乐 AUDIO | 接宿主音频预览或保存节点 |
| 11 Portrait Take | 锁住指定内容，切换候选镜头，竖版构图 | 查看 9:16 版分镜和时间码，必要时手工调构图 |
| 12 Quote Only Disabled | 仅演示询价 | 无提交节点，默认关闭。询价前也需核对外发素材 |
| 13 Timing 30fps | 保持总秒数转成 30 fps，再缩短 S02 | 时间码应为 0、120、210、330，试片仅截取第二镜第 20 至 49 帧 |
| 14 Motion Vectors | 读取 S02 第 48 帧的运动 | 对照 RGB、彩色方向图和速度遮罩，查看输出的 NPZ 路径 |
| 15 Four Views | 本地拍摄同一主体的四个角度，预览原图和四宫格 | 先检查方向和留白，再按需要将第一路 IMAGE 批次接到询价节点的 images |
| 16 Match and Handoff | 将 S02 缩至 48 帧，复用 S01 灯光后交付精简工程和 SRT | 先将 Match 的 apply 关闭查看差异，再开启并检查是否只改动 S02 与 S03 的灯光。全片共 240 帧，落版从 6.5 秒到 10 秒 |

## 31 个节点如何组合

下表中的名称加上前缀 `T8Nano` 即为 API 类名。工程线为 `NANOFILM_PROJECT`，编导提议是 `NANOFILM_PROPOSAL`，云报价为 `NANOFILM_QUOTE`。工程分支可单独修改。需要可持久打开的项目时，使用 Library 或 Export。

| 节点 | 输入和用途 |
| --- | --- |
| Project、Import、Inspect | 模板或完整镜头表建项目，导入带素材的 .nfilm 或仅含清单的 JSON，检查缺件、工具和切点 |
| Scene、Camera、Locks | 设置主体和灯光，调整镜头参数和时间，锁定或解锁字段。Camera 的 fields 可填 `{"end_az":-18,"hold":8}` |
| Director、Apply | 规则、本地 GGUF 或已授权的远端模型提出修改。先接 PreviewAny 看差异，把同一版工程和提议接到 Apply。开关为关闭时透传原版 |
| Beats、Soundtrack | 分析音乐，选定每镜拍数，可取回音轨 AUDIO |
| Board、Controls | 分镜总览 IMAGE，首尾 IMAGE、中间选择的 RGB / 深度 / 法线 IMAGE、主体 MASK 与 EXR 目录。all_three 返回首中尾批次 |
| Views | 输出 4 张方图的 IMAGE 批次、四宫格 IMAGE、独立工程副本、顺序文字和目录。Tripo 顺序为正、左、后、右。混元为正、左、右、后。改变拟用模型时注意切换顺序 |
| Timing | `fps=0` 保持帧率，`duration` 尽量保持秒数，`frames` 保持帧数。`length` 大于 0 时单独指定一镜的新长度。`stretch` 拉伸运动，`speed` 保持基础运镜速度。会保留变时前的镜头版本。 |
| Match | `source` 为来源，`targets` 用逗号分隔。勾选 camera、light、motion、titles 中的组合，保留各镜时长，按比例映射关键帧。关闭 apply 时原工程透传，差异从第二个输出查看。开启后在每个改动的镜头留一份候选。涉及锁定字段时整次停止 |
| Motion | 单帧 RGB 和方向图 IMAGE、前向速度 MASK、NPZ 与原始多层 EXR 路径。`max_speed` 控制速度遮罩达到纯白的阈值。NPZ 中 `previous` 和 `next` 是 H × W × 2 的 float32 数组，以当前像素为原点，单位为像素，向右、向下为正。用于本地几何分层。 |
| Render、Replace、Edit | 逐镜或全片生成文件型 VIDEO，把视频回填到单镜，按镜头 ID 重排与合成。Edit 可直接接前三镜的视频和自定义音乐 |
| Take、Reframe | 按 ID 采用另一分支的一镜，保留当前场景和音乐。调整横竖比例，竖版先检查标题和主体位置 |
| Export、Library | `nfilm` 备份全部素材，`active` 打包当前剪辑的关联原件，`srt` 导出主副标题。还可导出 JSON、Blender 工程、主体 GLB，或保存一个供本端 Agent 操作的项目副本 |
| Review | 向已授权的视觉对话服务发送勾选的参考图和提示词，获得文字审片意见 |
| Quote、Submit、Query | 分开完成外发与估价、确认付费、按已有 ID 查询与下载。请单独保留请求号 |
| Ledger | 只读查询本节点资料库的媒体结算、预留和可用预估额度。独立运行即可，无需凭据和网络。输出汇总说明和 JSON |
| CloudImage、CloudVideo、Cloud3D | 读取已下载结果，转成 IMAGE、VIDEO 或含 GLB 的工程。只接受本节点云结果目录中的对应文件 |

`active` 保留调用到的整份视频和音频，包括未选中的片段。它会清理未使用的素材、候选、导演手记与批注，仍保留名称和扩展字段。分享前检查文件。`srt` 使用全片时间码。没有落版文字时，请先填写标题或副标题。

## 运行和恢复

镜头 ID 例如 `S02`。帧从 0 开始。Render 的 end 不计入输出，0 表示到镜头结尾。只渲染指定镜头才可填写区间。质量设置与 [工作台](Studio.md) 相同。相同输入重跑会由宿主或逐帧缓存复用。暂停后再次排入同一参数的任务，已完成的帧会被检查并继续使用。

「回填替换片段」可以选择裁切、尾帧补齐、变速或循环，处理的是画面。合成沿用项目音乐。控制图、可编辑场景仍来自原始 3D 镜头。只改 S02 时，S01 和 S03 不需要重新渲染。

`Replace` 的 `source_in` 和 `source_out` 单位为秒，包含入点、不含出点。出点 0 表示到素材结尾，两项都为 0 时使用整段。先截取再适配，选区不改变项目配乐的时间线。`Scene` 的 `glb_floor_percent` 为 −1 时保留当前设置，0 关闭，正值最多 25。更换主体时会重置清理范围。仅支持静态 GLB，先核对产品底部有无误删。

升级前保留自定义素材、成果和节点 `Library` 备份。移出旧插件目录后再放入新版，避免同名节点注册两次。把数据恢复到节点自己的资料库，或导入 .nfilm。不要分享个人设置、服务密钥、带授权开关的付费工作流或整个资料库。

[返回首页](../README.md) · [本地 Agent](Agents.md) · [联网和费用](Cloud.md)
