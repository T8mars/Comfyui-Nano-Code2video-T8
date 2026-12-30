# 让本地 Agent 帮你改镜头

两套产品都带有 `agent.py`。它通过命令行和 MCP 标准输入输出运行，不需要监听端口。可以在没有桌面窗口、没有启动节点宿主的情况下读写本端项目。节点侧操作范围是节点工程库，图的执行依旧交给 ComfyUI。

## 选择接入位置

工作台右上角打开「Agent」，默认限定当前工程。选择客户端并复制片段，合入该客户端已有配置。工作台只生成文本，不会修改客户端偏好或自动登录。移动安装位置、资料库或目标工程后需重新生成。两个安装都接入同一客户端时，请将其中一个服务器名 `nano-code2video` 改为独立名称。

| 客户端 | 使用哪个片段 | 如何验证 |
| --- | --- | --- |
| [Codex](https://developers.openai.com/codex/mcp/) | TOML，合入当前配置的 `config.toml`。避免重复同名表 | `codex mcp get nano-code2video`，再调用 capabilities |
| [Claude Code](https://code.claude.com/docs/en/mcp) | Claude Code JSON，合入受信任项目的 `.mcp.json` 中的 mcpServers | `claude mcp list` 检查连接并按客户端要求确认 |
| [DeepSeek Harness / DSH](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/mcp/mcp-client/README.md) | 把 YAML 补丁保存为 `nano.yml` | `dsh --profile headless --patch nano.yml --dump-config` 检查客户端插件，再在自己的会话启用这份补丁 |
| [Antigravity](https://antigravity.google/docs/mcp/) | 标准 MCP JSON，合入客户端管理的 MCP 配置。验收所用的 agy CLI 读取 `~/.gemini/config/mcp_config.json` | 在 MCP 设置查看启用状态，或使用 `agy mcp list`。交互对话需要客户端具备相应访问权限 |

生成的片段有本机路径，不要提交给其他人。客户端可能需要单独授权项目文件，使用的模型也可能位于云端。向外部模型发送任何画面之前请先核对范围。

## 命令行

在源码根目录打开 PowerShell，并激活独立版的虚拟环境。下面的代码只读取工具清单、工程与配置片段。

```powershell
$python = "python"
$entry = ".\agent.py"
& $python -B -X utf8 $entry capabilities
& $python -B -X utf8 $entry list_projects
& $python -B -X utf8 $entry tools
& $python -B -X utf8 $entry config toml
```

节点用户可先运行示例 07 创建副本。Registry 包内直接使用宿主 Python 和 `agent.py`，默认读取节点的 `Library` 或 `NANOFILM_NODE_HOME`。若使用同时包含工作台的 Git 源码，默认读取 `StudioLibrary`，要访问节点工程请明确指定 `python agent.py --home ./Library list_projects`。设置过资料库路径时请替换为实际值。

可选的配置格式为 `toml`、`claude`、`dsh`、`json`、`cli`。全局参数必须放在操作名之前。以下命令会按第一个可用工程创建一个**待审提案**，再试拍当前已保存的 S02，不会直接应用提案。请先在示例工程中试用。

```powershell
$OutputEncoding = [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$items = (& $python -B -X utf8 $entry list_projects | ConvertFrom-Json).projects
$target = $items | Where-Object { $_.id } | Select-Object -First 1
if (-not $target) { throw '请先创建一个三镜头工程' }
$read = @{project=$target.id} | ConvertTo-Json -Compress
$sheet = $read | & $python -B -X utf8 $entry read_project - | ConvertFrom-Json
if ('S02' -notin $sheet.shots.id) { throw '当前工程没有 S02' }
$edit = @{project=$sheet.id; revision=$sheet.revision; instruction='只给 S02 向左环绕 45 度，末尾停 8 帧'}
$edit | ConvertTo-Json -Compress | & $python -B -X utf8 $entry propose -
$preview = @{project=$sheet.id; revision=$sheet.revision; mode='frame'; shots=@('S02'); frame=0}
$job = $preview | ConvertTo-Json -Compress | & $python -B -X utf8 $entry produce - | ConvertFrom-Json
@{job=$job.job} | ConvertTo-Json -Compress | & $python -B -X utf8 $entry status -
```

命令末尾的 `-` 从标准输入读取一份 JSON，也可传入 `'@request.json'`。`status` 可重复调用。想预演新版本时，先在「智能编导 → 本地 Agent 提案」审阅并应用，再重读当前修订。CLI 以 JSON 输出，业务错误带 error 并返回非零退出码。MCP 客户端则运行 `mcp` 子命令。

## 权限与结果

| 启动选项 | 授权范围 |
| --- | --- |
| 默认 | capabilities、list_projects、read_project、validate_project、propose、produce、status、cancel、resume。可以保存待审差异、试拍 draft / preview 级别单帧和分镜，不能替你应用修改 |
| `--project ID` | 只访问该工程，禁用新建工程。也限制对已知任务号的查询和恢复 |
| `--write` | 允许 create_project、create_views、apply_proposal、export_project。应用和导出还需客户端传 `approved=true`。只授予可信客户端，想逐次手工审阅时保留默认权限 |
| `--render` | 可渲染影片、场景及高质量图。默认单任务以 720 帧为限，可在工作台设置中调整 |
| `--home 路径` | 显式选择本端资料库。不要把两个产品连到同一份任务库 |

`propose` 可传中文快速指令，或传 `changes` 数组，例如 `[{"id":"S02","set":{"end_az":-18,"hold":8}}]`。返回版本、提案编号和字段差异。请用读取到的 revision 调用，工程已更新时需重新提议。`apply_proposal` 写入新修订，锁定组依然有效。

`produce` 返回 job。`status` 显示队列状态、进度、复用量和结果。`files` 相对 capabilities 返回的 `export_base`，最多列出 128 项。取消后可以用 `resume` 基于原修订续渲，返回新的任务号。每次批次独立存档。

### 复用参数、预演一段与交付

下面是给三个工具的参数片段。每次都要补上正确的 `project` 和当前 `revision`，应用后重新读取修订号。

| 工具 | 参数示例 | 注意 |
| --- | --- | --- |
| propose | `{"match_from":"S01","targets":["S02","S03"],"groups":["light"]}` | 参数组为 camera、light、object、titles。与 instruction、changes 分开使用。返回差异，另行确认应用 |
| produce | `{"mode":"movie","shots":["S02"],"start":27,"end":55,"quality":"draft"}` | 需启用 --render。只渲染第 27 至 54 帧，按 28 帧核对限额。结束帧填 0 表示到镜尾 |
| export_project | `{"format":"active","approved":true}` | 需启用 --write，并取得授权。可选 nfilm、active、json、srt |

`export_project` 默认使用 `nfilm` 备份全部登记素材。`active` 清理未引用素材、候选、批注和导演手记，保留名称、扩展信息与当前场景关联的完整原文件。`srt` 只导出主副标题和对应时间码。

进度超过 20 秒未更新时，查询会检查后台渲染进程是否仍持有任务锁。渲染器还在工作时请继续等待。进程异常退出、状态变为 `interrupted` 时，使用原任务号调用一次 `resume`，后续查询它返回的新任务号。恢复会检查已有帧，只补算缺失或损坏的帧。

需要四向参考时，用 `--write` 且不限定单一工程。向 `create_views` 传入已有的 `project`、当前 `revision`、`order`（`tripo` 或 `hunyuan`）和 `size`（256 至 4096 的偶数）。返回新工程。再用新 ID 和修订号调用 `produce`，选择 `mode=boards`。原工程不变，操作不会向云端发送图片。启用 `--project` 后不能创建副本。

对已回填视频的镜头，`propose` 支持 `[{"id":"S02","set":{"source_in":0.5,"source_out":2.5}}]`。单位为秒，出点不包含在选段内，出点填 0 表示直到片尾。若同时更换 `replacement`，引用的资源须已登记在工程中。更换时未指定的入出点会重置。

重复对原任务号调用 `resume` 会返回首次恢复产生的任务及其当前状态。若恢复任务本身再次中断，请对最新任务号调用 `resume`。选择不相邻镜头时，渲染输出会保留每镜原有的配乐时间段。

**建议交给 Agent 的第一句话**

> 先读我授权的工程和锁定范围，只提议 S02 左环绕 45 度，结尾停 8 帧。列出字段差异和需要重渲的帧数，等我确认。保留其他镜头、音轨和主体。不要联网发送素材。

工具不提供付费生成或任意系统命令接口。Agent 客户端若另外拥有终端和文件权限，这些权限仍由客户端自己管理。

[返回首页](../README.md) · [路径与配置](Paths.md)
