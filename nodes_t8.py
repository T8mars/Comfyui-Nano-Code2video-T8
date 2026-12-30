"""Native ComfyUI V3 nodes. All state is local to this installation."""

from __future__ import annotations

import json
import os
from pathlib import Path
from copy import deepcopy
import wave

import numpy as np
from PIL import Image
import torch
import folder_paths
from comfy import model_management
from comfy.utils import ProgressBar
from comfy_api.latest import ComfyExtension, io, ui, InputImpl

from .nano_film.assets import Catalog
from .nano_film.editing import match_shots, export_file, section_for
from .nano_film.common import (
    Home,
    FilmError,
    digest,
    uid,
    key,
    file_sha,
    read_json,
    write_json,
    lock,
    clean_text,
)
from .nano_film.project import (
    template,
    validate,
    protect,
    shot,
    patch_sheet,
    retime,
    require,
    ProjectStore,
    PALETTES,
    PRESETS,
    timeline,
    total,
    GROUPS,
    conform_fps,
    remap_comments,
    four_views,
)
from .nano_film.production import render_movie, resize
from .nano_film.director import suggest, camera_inputs
from .nano_film import audio, media
from .nano_film.cloud import Cloud, MODELS, Chat
from .node_files import InputFiles, PROJECT_FILES, GLB_FILES, LIGHTS, download_ui

PROJECT = io.Custom("NANOFILM_PROJECT")
PROPOSAL = io.Custom("NANOFILM_PROPOSAL")
QUOTE = io.Custom("NANOFILM_QUOTE")
CATEGORY = "T8/Nano-Code2video"
FOLDER = Path(__file__).resolve().parent


def local():
    roots = []
    for cat in ("nano-code2video", "nanolize", "llm", "gguf", "text_encoders"):
        if cat in folder_paths.folder_names_and_paths:
            roots.extend(folder_paths.get_folder_paths(cat))
    roots.extend(Path(folder_paths.models_dir) / name for name in ("nano-code2video", "nanolize", "llm"))
    h = Home(
        os.environ.get("NANOFILM_NODE_HOME") or FOLDER / "Library",
        base=FOLDER,
        extra_assets=[folder_paths.get_input_directory()],
        extra_models=roots,
    )
    h.config.setdefault("exports", str(Path(folder_paths.get_output_directory()).resolve() / "Nano-Code2video"))
    return h


def ensure_online(h):
    require(
        h.config.get("cloud_enabled") is True or os.getenv("NANOFILM_ENABLE_CLOUD") == "1",
        "节点云能力默认关闭，请从本机配置启用，导入工作流不能自行授权",
    )


def scalar(id, label, v, lo, hi, step=1):
    cls = io.Float if isinstance(v, float) else io.Int
    return cls.Input(id, display_name=label, default=v, min=lo, max=hi, step=step)


def choice(id, label, values, default=None):
    return io.Combo.Input(id, display_name=label, options=list(values), default=default or values[0])


def text(id, label, default="", multiline=False):
    return io.String.Input(
        id, display_name=label, default=default, multiline=multiline, dynamic_prompts=False
    )


def toggle(id, label, default=False):
    return io.Boolean.Input(id, display_name=label, default=default)


def link():
    return PROJECT.Input("project", display_name="工程")


def strout(label):
    return io.String.Output(display_name=label)


def node(name, title, inputs, outputs, about="", end=False):
    return io.Schema(
        node_id="T8Nano" + name,
        display_name="Nano-Code2video · " + title,
        category=CATEGORY,
        inputs=inputs,
        outputs=outputs,
        description=about,
        is_output_node=end,
    )


def result(p):
    validate(p)
    return io.NodeOutput(p, json.dumps(p, ensure_ascii=False))


def checked():
    model_management.throw_exception_if_processing_interrupted()


def progress():
    bar = ProgressBar(1000)
    current = [0, 1]

    def update(e):
        checked()
        if e["stage"] == "shot":
            current[:] = e["number"] - 1, e["count"]
        if "done" in e and e.get("total"):
            bar.update_absolute(min(990, int(990 * (current[0] + e["done"] / e["total"]) / current[1])), 1000)
        elif e["stage"] == "complete":
            bar.update_absolute(1000, 1000)

    return update


def as_image(path):
    with Image.open(path) as im:
        return torch.from_numpy(np.array(im.convert("RGB")).astype(np.float32) / 255).unsqueeze(0)


def as_mask(path):
    with Image.open(path) as im:
        return torch.from_numpy(np.array(im.convert("L")).astype(np.float32) / 255).unsqueeze(0)


def as_depth(path):
    with Image.open(path) as im:
        a = np.array(im).astype(np.float32)
    return torch.from_numpy(a / 65535).unsqueeze(0).unsqueeze(-1).repeat(1, 1, 1, 3)


def tensor_png(h, x):
    require(x.ndim == 3 and x.shape[-1] in (3, 4), "需要 RGB 或 RGBA 图像")
    a = np.clip(np.rint(x.detach().float().cpu().numpy() * 255), 0, 255).astype(np.uint8)
    folder = h.folder("staging")
    folder.mkdir(exist_ok=True)
    path = folder / (uid() + ".png")
    Image.fromarray(a).save(path)
    return path


def video_path(h, v):
    src = v.get_stream_source()
    if isinstance(src, (str, Path)) and Path(src).is_file():
        return Path(src), False
    folder = h.folder("staging")
    folder.mkdir(exist_ok=True)
    path = folder / (uid() + ".mp4")
    v.save_to(str(path))
    return path, True


def bind_audio(h, q, aud):
    require("audio" not in q["locks"], "音轨已锁定，请先解锁再替换音乐")
    sr = int(aud["sample_rate"])
    waveforms = aud["waveform"]
    require(waveforms.ndim == 3 and waveforms.shape[0] == 1, "请传入单条 AUDIO")
    data = waveforms[0].detach().float().cpu().numpy().T
    require(1 <= data.shape[1] <= 2 and 8000 <= sr <= 384000, "只支持单声道或立体声")
    folder = h.folder("staging")
    folder.mkdir(exist_ok=True)
    path = folder / (uid() + ".wav")
    try:
        with wave.open(str(path), "wb") as out:
            out.setparams((data.shape[1], 2, sr, 0, "NONE", "not compressed"))
            out.writeframes((np.clip(data, -1, 1) * 32767).astype("<i2").tobytes())
        aid = Catalog(h).import_file(q, path, "audio", copy=True)
        if aid != q["audio"]:
            q.update(audio=aid, beats=[], audio_offset=0.0)
    finally:
        path.unlink(missing_ok=True)


def bind_video(h, q, sid, v, fit, source_in=0.0, source_out=0.0):
    require("source" not in shot(q, sid)["locks"], sid + " 的替换来源已锁定")
    src, tmp = video_path(h, v)
    try:
        s = shot(q, sid)
        s["replacement"] = Catalog(h).import_file(q, src, "video", copy=True)
        s["fit"] = fit
        s.pop("source_in", None)
        s.pop("source_out", None)
        if source_in or source_out:
            s.update(source_in=source_in, source_out=source_out)
        if source_in or source_out or fit == "trim":
            a, b = media.selected_time(s, media.probe(h, src, checked))
            require(
                fit != "trim" or b - a + 0.00051 >= s["frames"] / q["fps"],
                "所选视频短于镜头，请改用循环、定格或变速",
            )
    finally:
        if tmp:
            src.unlink(missing_ok=True)


def inputs(home=None):
    return InputFiles(home or local(), folder_paths.get_input_directory())


def project_picker(optional=False):
    return io.Combo.Input(
        "source",
        display_name="工程文件",
        options=["-", *inputs().options(PROJECT_FILES)],
        default="-",
        optional=optional,
        tooltip="上传 .nfilm 或完整工程 JSON 后自动选中。工程文件优先于手填 JSON 和模板。"
        if optional else "上传 .nfilm 或完整工程 JSON，也可选用已有文件。",
    )


class Project(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return node(
            "Project",
            "新建 / 读取工程",
            [
                choice("template_name", "模板", ["product", "music", "walk", "blank"]),
                text("name", "名称", "我的短片"),
                scalar("fps", "帧率", 24, 1, 120),
                scalar("width", "宽", 1280, 64, 8192, 2),
                scalar("height", "高", 720, 64, 8192, 2),
                io.String.Input(
                    "sheet",
                    display_name="工程 JSON（可选）",
                    default="",
                    multiline=True,
                    dynamic_prompts=False,
                    placeholder="新建用上方模板。读取 .nfilm 请点下方「上传工程」。\n也可在这里粘贴完整工程 JSON。",
                ),
                choice("audio_mode", "配乐", ["builtin", "silent"]),
                io.Audio.Input("audio", optional=True, display_name="自定义音乐"),
                project_picker(optional=True),
            ],
            [PROJECT.Output(display_name="工程"), strout("项目 JSON")],
            "直接上传 .nfilm 或工程 JSON。选中工程时使用文件中的镜头、帧率、画幅与配乐。选 - 后使用手填 JSON 或模板。自定义音乐可覆盖配乐。",
        )

    @classmethod
    def validate_inputs(cls, source="-"):
        return inputs().check((source, PROJECT_FILES)) if source not in (None, "-") else True

    @classmethod
    def fingerprint_inputs(cls, source="-", **kwargs):
        return inputs().fingerprint(source, PROJECT_FILES) if source not in (None, "-") else ""

    @classmethod
    def execute(cls, template_name, name, fps, width, height, sheet, audio_mode, audio=None, source="-"):
        if source not in (None, "-"):
            h = local()
            p = inputs(h).project(h, source)
        elif sheet.strip():
            try:
                data = json.loads(sheet)
            except (ValueError, RecursionError) as exc:
                raise FilmError("工程 JSON 无法解析。可清空文字，点「上传工程」选择 .nfilm 文件。") from exc
            require(
                isinstance(data, dict) and "shots" in data and "scene" in data,
                "请粘贴完整工程 JSON。ComfyUI 工作流 JSON 请直接拖到画布。",
            )
            p = validate(data)
        else:
            p = template(
                template_name,
                name=name,
                fps=fps,
                width=width,
                height=height,
                pid="film-" + digest([name, template_name, fps, width, height])[:12],
            )
            if audio_mode == "silent":
                p["audio"] = ""
                p["beats"] = []
        if audio is not None:
            bind_audio(local(), p, audio)
        return result(p)


class Import(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return node(
            "Import",
            "导入工程包",
            [project_picker()],
            [PROJECT.Output(), strout("项目 JSON")],
            "上传 Nano-Code2video 工程包或工程 JSON，自动选中后即可运行。请勿上传 ComfyUI 工作流 JSON。",
        )

    @classmethod
    def validate_inputs(cls, source):
        return "请先上传或选择工程文件" if source == "-" else inputs().check((source, PROJECT_FILES))

    @classmethod
    def fingerprint_inputs(cls, source):
        return inputs().fingerprint(source, PROJECT_FILES)

    @classmethod
    def execute(cls, source):
        h = local()
        return result(inputs(h).project(h, source))


class Scene(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        files = inputs()
        return node(
            "Scene",
            "资产与布景",
            [
                link(),
                choice("preset", "主体", ["keep", *PRESETS]),
                choice("model", "3D 模型 · GLB", ["-", *files.options(GLB_FILES)]),
                choice("palette", "色板", ["keep", *PALETTES]),
                scalar("scale", "比例", 1.0, 0.001, 100, 0.01),
                scalar("yaw", "朝向", 0.0, -360, 360, 0.5),
                scalar("height", "高度调整", 0.0, -30, 30, 0.01),
                text("props", "道具 JSON 数组", "", True),
                io.Image.Input("texture", optional=True, display_name="内置材质贴图"),
                io.Combo.Input(
                    "environment",
                    display_name="环境光 · HDR / EXR",
                    options=["-", *files.options(LIGHTS)],
                    default="-",
                    optional=True,
                ),
                io.Float.Input(
                    "glb_floor_percent",
                    display_name="GLB 独立底座高度 % · -1 保留，0 关闭",
                    default=-1.0,
                    min=-1.0,
                    max=25.0,
                    step=0.5,
                    optional=True,
                ),
            ],
            [PROJECT.Output(), strout("项目 JSON")],
            "可分别上传自包含 GLB 2.0 模型和 HDR / EXR 环境光。贴图可连接 ComfyUI 加载图像节点。",
        )

    @classmethod
    def validate_inputs(cls, model="-", environment="-"):
        return inputs().check((model, GLB_FILES), (environment, LIGHTS))

    @classmethod
    def fingerprint_inputs(cls, model, environment="-", **kwargs):
        files = inputs()
        return digest([files.fingerprint(model, GLB_FILES), files.fingerprint(environment, LIGHTS)])

    @classmethod
    def execute(
        cls,
        project,
        preset,
        model,
        palette,
        scale,
        yaw,
        height,
        props,
        texture=None,
        environment="-",
        glb_floor_percent=-1.0,
    ):
        h = local()
        q = deepcopy(project)
        sc = q["scene"]
        if preset != "keep":
            sc["preset"] = preset
        if model != "-":
            sc["model"] = Catalog(h).import_file(q, inputs(h).resolve(model, GLB_FILES), "glb")
            sc["preset"] = "glb"
        if sc["preset"] != "glb" or sc["model"] != project["scene"]["model"] or glb_floor_percent == 0:
            sc.pop("glb_floor_percent", None)
        if glb_floor_percent != -1.0 and glb_floor_percent != 0:
            sc["glb_floor_percent"] = glb_floor_percent
        if environment != "-":
            sc["env"] = Catalog(h).import_file(q, inputs(h).resolve(environment, LIGHTS), "env")
        if palette != "keep":
            a, b, c = PALETTES[palette]
            sc.update(palette=palette, accent=a, backdrop=b, floor=c)
        if texture is not None:
            path = tensor_png(h, texture[0])
            try:
                sc["texture"] = Catalog(h).import_file(q, path, "texture", copy=True)
            finally:
                path.unlink(missing_ok=True)
        sc.update(scale=scale, yaw=yaw, z=height)
        if props.strip():
            sc["props"] = json.loads(props)
        protect(project, q)
        return result(q)


class Camera(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return node(
            "Camera",
            "镜头与运镜",
            [
                link(),
                text("shot_id", "镜头 ID", "S02"),
                choice("move", "运镜", ["keep", "orbit", "dolly", "pull", "zoom", "still"]),
                scalar("angle", "环绕角度", 45.0, -720, 720, 0.5),
                scalar("lens", "起始焦距 · 0 沿用", 0.0, 0.0, 400.0, 0.5),
                scalar("frames", "长度 · 0 沿用", 0, 0, 14400),
                scalar("hold", "停顿 · -1 沿用", -1, -1, 14399),
                choice("ease", "速度曲线", ["keep", "linear", "smooth", "smoother", "ease_in", "ease_out"]),
                text("fields", "更多镜头参数 JSON", "", True),
            ],
            [PROJECT.Output(), strout("项目 JSON")],
        )

    @classmethod
    def execute(cls, project, shot_id, move, angle, lens, frames, hold, ease, fields):
        s = shot(project, shot_id)
        changes = {}
        if frames:
            changes["frames"] = frames
        if hold >= 0:
            changes["hold"] = hold
        if ease != "keep":
            changes["ease"] = ease
        changes.update(camera_inputs(s, move, angle, lens, fields))
        q, _ = patch_sheet(project, [{"id": shot_id, "set": changes}])
        return result(q)


class Director(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return node(
            "Director",
            "编导提议",
            [
                link(),
                choice("provider", "方式", ["rules", "gguf", "zzai", "compatible"]),
                text("brief", "创意", "第二镜向左环绕 45 度，末尾停 8 帧", True),
                text("scope", "镜头 ID，用逗号分隔", "S02"),
                text("model", "模型名 / GGUF 文件名", ""),
                toggle("allow", "确认外发描述并承担模型费用"),
            ],
            [PROPOSAL.Output(display_name="提议"), strout("修改清单")],
            "输出建议，连接「确认提议」后应用。",
        )

    @classmethod
    def execute(cls, project, provider, brief, scope, model, allow):
        h = local()
        if provider in ("zzai", "compatible"):
            ensure_online(h)
        ids = [sid.strip() for sid in scope.split(",") if sid.strip()]
        rec = suggest(h, project, brief, ids, provider, model, checked, allow)
        rec["source"] = digest(project)
        return io.NodeOutput(rec, json.dumps(rec["diff"], ensure_ascii=False))


class Accept(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return node(
            "Apply",
            "确认提议",
            [link(), PROPOSAL.Input("proposal"), toggle("apply", "应用此版本")],
            [PROJECT.Output(), strout("项目 JSON")],
        )

    @classmethod
    def execute(cls, project, proposal, apply):
        if not apply:
            return result(project)
        require(proposal["source"] == digest(project), "工程已变更，请重新生成提议")
        q, _ = patch_sheet(project, proposal["changes"], proposal["revision"])
        return result(q)


class Beats(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return node(
            "Beats",
            "分析音乐与卡点",
            [
                link(),
                scalar("every", "每镜拍数", 4, 1, 32),
                toggle("align", "对齐切点"),
                io.Audio.Input("music", display_name="音乐", optional=True),
            ],
            [PROJECT.Output(), strout("节拍帧"), io.Float.Output(display_name="BPM")],
        )

    @classmethod
    def execute(cls, project, every, align, music=None):
        h = local()
        q = deepcopy(project)
        if music is not None:
            bind_audio(h, q, music)
        data = audio.analyze(h, q, checked)
        q["beats"] = data["beats"]
        if align:
            audio.snap(q, every)
        protect(project, q)
        return io.NodeOutput(validate(q), json.dumps(q["beats"]), float(data["bpm"]))


def params():
    return [
        choice("quality", "质量", ["draft", "preview", "final", "master"]),
        choice("engine", "渲染器", ["cycles", "eevee"]),
        choice("device", "设备", ["AUTO", "CPU", "OPTIX", "CUDA", "HIP", "METAL"]),
        scalar("samples", "采样 · 0 使用质量预设", 0, 0, 1024),
    ]


def produce(p, **kwargs):
    return render_movie(local(), p, progress=progress(), check=checked, **kwargs)


class Storyboard(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return node(
            "Board",
            "预演分镜板",
            [link(), text("shot_id", "留空渲染全部镜头"), *params()],
            [io.Image.Output(display_name="分镜板"), strout("输出目录")],
        )

    @classmethod
    def execute(cls, project, shot_id, **kwargs):
        r = produce(project, mode="boards", ids=[shot_id] if shot_id else None, **kwargs)
        return io.NodeOutput(as_image(r["board"]), r["folder"])


class ReferenceViews(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return node(
            "Views",
            "四向参考图",
            [
                link(),
                choice("order", "视图顺序", ["tripo", "hunyuan"]),
                scalar("size", "方图边长", 1024, 256, 4096, 2),
                scalar("distance", "机距", 8.8, 0.5, 500.0, 0.1),
                scalar("target", "目标高度", 1.4, -100.0, 100.0, 0.05),
                choice("engine", "渲染器", ["cycles", "eevee"]),
                choice("device", "设备", ["AUTO", "CPU", "OPTIX", "CUDA", "HIP", "METAL"]),
                scalar("samples", "采样", 12, 1, 1024),
            ],
            [
                io.Image.Output(display_name="四张原图"),
                io.Image.Output(display_name="四宫格"),
                PROJECT.Output(display_name="四向副本"),
                strout("视图顺序"),
                strout("导出目录"),
            ],
            "本地拍摄，移除展台与环境贴图。Tripo 顺序为正左后右，混元为正左右后。原图批次可连询价节点，默认不联网。",
        )

    @classmethod
    def execute(cls, project, order, size, distance, target, **kwargs):
        q = four_views(project, order, size, distance, target)
        r = produce(q, mode="boards", quality="final", **kwargs)
        images = torch.cat([as_image(s["stills"][0]["path"]) for s in r["shots"]], dim=0)
        labels = " / ".join(s["label"] for s in q["shots"])
        return io.NodeOutput(images, as_image(r["board"]), q, labels, r["folder"])


class Controls(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return node(
            "Controls",
            "首尾帧与控制图",
            [
                link(),
                text("shot_id", "镜头 ID", "S01"),
                choice("position", "控制图帧位", ["first", "middle", "last", "all_three"]),
                *params(),
            ],
            [
                io.Image.Output(display_name="首帧"),
                io.Image.Output(display_name="尾帧"),
                io.Image.Output(display_name="RGB"),
                io.Image.Output(display_name="深度 · 近白"),
                io.Mask.Output(display_name="主体遮罩"),
                io.Image.Output(display_name="法线"),
                strout("原始 EXR 目录"),
            ],
            "all_three 返回首中尾批次，其余返回单帧。",
        )

    @classmethod
    def execute(cls, project, shot_id, position, **kwargs):
        r = produce(project, mode="boards", ids=[shot_id], controls=True, **kwargs)
        item = r["shots"][0]
        frames = item["stills"]
        idx = {"first": [0], "middle": [len(frames) // 2], "last": [-1], "all_three": range(len(frames))}[
            position
        ]
        layers = item["passes"]
        return io.NodeOutput(
            as_image(frames[0]["path"]),
            as_image(frames[-1]["path"]),
            torch.cat([as_image(frames[i]["path"]) for i in idx]),
            torch.cat([as_depth(layers[i]["depth"]) for i in idx]),
            torch.cat([as_mask(layers[i]["mask"]) for i in idx]),
            torch.cat([as_image(layers[i]["normal"]) for i in idx]),
            str(Path(layers[0]["raw"]).parent),
        )


class Motion(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return node(
            "Motion",
            "运动矢量与速度遮罩",
            [
                link(),
                text("shot_id", "镜头 ID", "S01"),
                scalar("frame", "镜头内帧号", 12, 0, 14399),
                scalar("max_speed", "遮罩满值 / 像素每帧", 8.0, 0.01, 8192.0, 0.01),
                *params(),
            ],
            [
                io.Image.Output(display_name="彩色画面"),
                io.Image.Output(display_name="前向运动方向"),
                io.Mask.Output(display_name="前向速度"),
                strout("浮点 NPZ 路径"),
                strout("多层 EXR 路径"),
            ],
            "原始几何运动。NPZ 内 previous 和 next 为 H×W×2 像素位移，向右、向下为正。",
        )

    @classmethod
    def execute(cls, project, shot_id, frame, max_speed, **kwargs):
        from .nano_film.passes import read_exr, motion_fields

        require(0.01 <= max_speed <= 8192, "速度上限有误")
        r = produce(project, mode="frame", ids=[shot_id], frame=frame, controls=True, **kwargs)
        item = r["shots"][0]
        layer = item["passes"][0]
        raw = Path(layer["raw"])
        prev, nxt = motion_fields(read_exr(raw, r["params"]["w"], r["params"]["h"]))
        speed = np.clip(np.linalg.norm(nxt, axis=-1) / max_speed, 0, 1)
        target = raw.with_suffix(".motion.npz")
        np.savez_compressed(target, previous=prev, next=nxt)
        return io.NodeOutput(
            as_image(item["stills"][0]["path"]),
            as_image(layer["motion"]),
            torch.from_numpy(speed.astype(np.float32)).unsqueeze(0),
            str(target),
            str(raw),
        )


class Render(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return node(
            "Render",
            "本地渲染",
            [
                link(),
                text("shot_id", "留空合成全片"),
                *params(),
                scalar("start", "起始帧", 0, 0, 14399),
                scalar("end", "结束帧 · 不含，0 到结尾", 0, 0, 14400),
                toggle("keep_frames", "另存帧序列"),
                toggle("layers", "全段控制图 · 占用较多空间"),
            ],
            [io.Video.Output(display_name="成片"), strout("可编辑工程目录"), strout("质检 JSON")],
            "单镜可选区间。文件型 VIDEO 可直接接 ComfyUI 内置保存视频。",
        )

    @classmethod
    def execute(cls, project, shot_id, start, end, keep_frames, layers, **kwargs):
        require(shot_id or not (start or end), "分段渲染请指定镜头号")
        section = section_for(project, [shot_id] if shot_id else [], "movie", start, end)
        r = produce(
            project,
            ids=[shot_id] if shot_id else None,
            section=section,
            keep_frames=keep_frames,
            controls="all" if layers else False,
            **kwargs,
        )
        return io.NodeOutput(
            InputImpl.VideoFromFile(r["video"]), r["folder"], json.dumps(r["qc"], ensure_ascii=False)
        )


class Replace(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return node(
            "Replace",
            "回填替换片段",
            [
                link(),
                io.Video.Input("video"),
                text("shot_id", "镜头 ID", "S02"),
                choice("fit", "片段时长处理", ["stretch", "trim", "freeze", "loop"]),
                io.Float.Input(
                    "source_in",
                    display_name="素材入点 · 秒",
                    default=0.0,
                    min=0.0,
                    max=86400.0,
                    step=0.001,
                    optional=True,
                ),
                io.Float.Input(
                    "source_out",
                    display_name="出点 · 秒，0 到片尾",
                    default=0.0,
                    min=0.0,
                    max=86400.0,
                    step=0.001,
                    optional=True,
                ),
            ],
            [PROJECT.Output(), strout("项目 JSON")],
            "先按素材秒数截取区间，包含入点、不含出点。再适配镜头长度，保留项目配乐。可串联多个镜头。",
        )

    @classmethod
    def execute(cls, project, video, shot_id, fit, source_in=0.0, source_out=0.0):
        q = deepcopy(project)
        bind_video(local(), q, shot_id, video, fit, source_in, source_out)
        protect(project, q)
        return result(q)


class Edit(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return node(
            "Edit",
            "选片与合成",
            [
                link(),
                text("order", "按 ID 排序，留空沿用", ""),
                scalar("volume", "音乐音量", 0.76, 0, 4, 0.01),
                *params(),
                io.Audio.Input("music", optional=True),
                io.Video.Input("clip_a", optional=True, display_name="第 1 镜视频"),
                io.Video.Input("clip_b", optional=True, display_name="第 2 镜视频"),
                io.Video.Input("clip_c", optional=True, display_name="第 3 镜视频"),
            ],
            [
                io.Video.Output(),
                PROJECT.Output(),
                strout("合成报告"),
                strout("时间码 JSON"),
                strout("成果目录"),
            ],
            "未连接的视频沿用本地镜头或已有替换。",
        )

    @classmethod
    def execute(cls, project, order, volume, music=None, clip_a=None, clip_b=None, clip_c=None, **kwargs):
        q = deepcopy(project)
        h = local()
        if order.strip():
            ids = [v.strip() for v in order.split(",") if v.strip()]
            q["shots"] = [deepcopy(shot(project, sid)) for sid in ids]
            q["comments"] = [c for c in q["comments"] if c["shot"] in ids]
            q["takes"] = {k: v for k, v in q["takes"].items() if k in ids}
        q["volume"] = volume
        if music is not None:
            bind_audio(h, q, music)
        for i, v in enumerate([clip_a, clip_b, clip_c]):
            if v is not None:
                require(i < len(q["shots"]), "缺少对应镜头，请先补充分镜")
                bind_video(h, q, q["shots"][i]["id"], v, "stretch")
        protect(project, q)
        r = produce(validate(q), **kwargs)
        return io.NodeOutput(
            InputImpl.VideoFromFile(r["video"]),
            q,
            json.dumps(r["qc"], ensure_ascii=False),
            (Path(r["folder"]) / "timeline.json").read_text("utf8"),
            r["folder"],
        )


class Export(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return node(
            "Export",
            "导出可编辑工程",
            [
                link(),
                choice("format", "格式", ["nfilm", "json", "blend", "glb", "active", "srt"]),
                text("shot_id", "Blender 镜头 ID · 可留空"),
            ],
            [strout("导出位置")],
            "nfilm 备份全部素材。active 仅打包当前版本的关联原件，去掉候选、批注和手记。srt 导出落版字幕。",
            True,
        )

    @classmethod
    def execute(cls, project, format, shot_id):
        h = local()
        if format in ("blend", "glb"):
            r = produce(
                project,
                mode="scene",
                quality="final",
                ids=[shot_id] if shot_id else None,
                glb=format == "glb",
            )
            return io.NodeOutput(r["folder"], ui=download_ui(r["folder"], folder_paths.get_output_directory()))
        dest = export_file(h, project, h.directory("exports") / key(project["id"]), uid(), format)
        return io.NodeOutput(str(dest), ui=download_ui(dest, folder_paths.get_output_directory()))


class Store(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return node(
            "Library",
            "保存到节点工程库",
            [link(), text("label", "工程副本名称", "")],
            [strout("工程 ID"), strout("新工程 JSON")],
            "供本节点包附带的 Agent 工具独立读取。",
            True,
        )

    @classmethod
    def execute(cls, project, label):
        q = deepcopy(project)
        q.update(id=uid(), revision=0, name=label or q["name"])
        saved = ProjectStore(local()).save(q)
        return io.NodeOutput(
            saved["id"], json.dumps(saved, ensure_ascii=False), ui=ui.PreviewText(saved["id"])
        )


class Quote(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        models = [v for items in MODELS.values() for v in items]
        return node(
            "Quote",
            "云端询价 · 会上传参考素材",
            [
                choice("model", "模型", models),
                text("prompt", "文字描述", "", True),
                scalar("seconds", "视频秒数", 4, 4, 45),
                choice(
                    "resolution", "分辨率", ["auto", "480p", "720p", "1080p", "4k", "1K", "1.5K", "2K", "4K"]
                ),
                choice("ratio", "比例", ["16:9", "9:16", "1:1", "4:3", "3:4"]),
                text("candidate", "候选编号 · 另生成需修改", "v1"),
                toggle("allow_upload", "确认文本和参考素材传出本机 · 生成公网临时链接"),
                io.Image.Input("images", optional=True),
                io.Image.Input("last_frame", optional=True),
                io.Video.Input("reference", optional=True),
            ],
            [QUOTE.Output(), strout("估价信息")],
        )

    @classmethod
    def execute(
        cls,
        model,
        prompt,
        seconds,
        resolution,
        ratio,
        candidate,
        allow_upload,
        images=None,
        last_frame=None,
        reference=None,
    ):
        h = local()
        ensure_online(h)
        require(allow_upload, "先授权素材和提示词外发")
        kind = next(k for k, items in MODELS.items() if model in items)
        paths = []
        garbage = []
        try:
            if reference is not None:
                require(
                    images is None and last_frame is None and model.endswith("-multi"),
                    "视频参考仅接受多模态型号",
                )
                path, tmp = video_path(h, reference)
                paths.append(path)
                if tmp:
                    garbage.append(path)
            else:
                require(images is not None or last_frame is None, "尾帧需要配合首帧")
                for batch in (images, last_frame):
                    if batch is not None:
                        require(len(batch) <= 14, "参考图过多")
                        for img in batch:
                            path = tensor_png(h, img)
                            garbage.append(path)
                            paths.append(path)
            rid = (
                "node-"
                + digest(
                    [candidate, model, prompt, seconds, resolution, ratio, [file_sha(x) for x in paths]]
                )[:30]
            )
            quote = Cloud(h).estimate(
                kind,
                model,
                prompt,
                paths,
                approved=True,
                seconds=seconds,
                ratio=ratio,
                resolution="" if resolution == "auto" else resolution,
                request_id=rid,
            )
            return io.NodeOutput(quote, json.dumps(quote["quote"], ensure_ascii=False))
        finally:
            for path in garbage:
                path.unlink(missing_ok=True)


class Submit(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return node(
            "Submit",
            "云端提交 · 付费",
            [
                QUOTE.Input("quote"),
                scalar("cap", "单次估价上限（元）", 0.0, 0.0, 500.0, 0.01),
                toggle("accept_variable", "允许浮动价格 · 实扣可能高于估价"),
                toggle("confirm", "我确认本次扣费"),
            ],
            [strout("本地请求号"), strout("远端任务号"), strout("状态")],
            "同一候选编号与参数只提交一次。",
        )

    @classmethod
    def execute(cls, quote, cap, accept_variable, confirm):
        h = local()
        ensure_online(h)
        rec = Cloud(h).submit(
            quote["request"],
            cap,
            approved=confirm,
            accept_estimate=accept_variable,
            quote_hash=quote["payload_hash"],
        )
        return io.NodeOutput(rec["request"], rec["task"], rec["state"])


class Query(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return node(
            "Query",
            "云端查询与下载",
            [
                text("request_id", "本地请求号或远端任务号"),
                choice("source", "任务号类型", ["local", "video", "image", "3d"]),
                scalar("timeout", "等待秒数 · 0 只查一次", 600, 0, 3600),
                io.String.Input(
                    "bind_task",
                    display_name="仅恢复不明请求 · 已核实的平台号",
                    optional=True,
                    default="",
                    dynamic_prompts=False,
                ),
            ],
            [strout("状态和账单"), strout("本机结果路径")],
            "不会重复提交。完成后用本机结果路径连接云结果读取节点。常规查询请将恢复栏留空。",
            True,
        )

    @classmethod
    def fingerprint_inputs(cls, **kwargs):
        return float("nan")

    @classmethod
    def execute(cls, request_id, source, timeout, bind_task=""):
        h = local()
        api = Cloud(h)
        if bind_task and bind_task.strip():
            ensure_online(h)
            require(source == "local", "恢复提交时，请选 local 并填入原本地请求号")
            rec = api.get(request_id)
            require(
                rec.get("state") in ("submitting", "uncertain") or rec.get("task") == bind_task.strip(),
                "只可绑定提交结果不确定的原任务",
            )
            api.attach(rec["kind"], bind_task.strip(), request_id)
        rec = api.cached(request_id) if source == "local" else None
        online = h.config.get("cloud_enabled") is True or os.getenv("NANOFILM_ENABLE_CLOUD") == "1"
        if online or not rec:
            ensure_online(h)
            rid = request_id if source == "local" else api.attach(source, request_id)["request"]
            rec = api.wait(rid, seconds=timeout, check=checked) if timeout else api.query(rid, check=checked)
        return io.NodeOutput(
            json.dumps(
                {k: rec.get(k) for k in ("state", "model", "task", "usage", "progress", "error")},
                ensure_ascii=False,
            ),
            rec.get("output", ""),
        )


class Ledger(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return node(
            "Ledger",
            "本机媒体费用",
            [],
            [strout("汇总说明"), strout("汇总 JSON")],
            "只查本节点资料库，不联网、不提交。包括图片、视频和 3D，不含对话、审片和其他安装。",
            True,
        )

    @classmethod
    def fingerprint_inputs(cls, **kwargs):
        return float("nan")

    @classmethod
    def execute(cls):
        h = local()
        report = Cloud(h).ledger("")
        totals, guard = report["all"], report["budget"]
        single = h.config.get("cloud_budget", 0)
        limit = (
            "累计限制关闭"
            if not float(guard["limit"])
            else (
                f"累计上限 ¥{guard['limit']} · "
                + ("暂缓提交，请核账" if guard["blocked"] else f"可用 ¥{guard['remaining']}")
            )
        )
        message = (
            f"本节点资料库 · 人民币已结算 ¥{totals['cny']}（{totals['count']} 笔）\n"
            f"待核对 {totals['pending']} 笔 · 已预留 ¥{guard['reserved']} · 缺少上限 {guard['unresolved']} 笔\n"
            f"其他币种 {totals['other']} 笔 · 冲突 {totals['conflicts']} 笔 · 不可读记录 {report['skipped']} 份\n"
            + (f"单次上限 ¥{single}" if single else "单次限制关闭")
            + " · "
            + limit
            + "\n媒体估价仅供参考。对话与审片另计，请在平台核对实际费用。"
        )
        summary = dict(all=totals, budget=guard, skipped=report["skipped"], single=single)
        return io.NodeOutput(message, json.dumps(summary, ensure_ascii=False), ui=ui.PreviewText(message))


def cloud_result(path, ext):
    p = Path(path).resolve()
    require(
        p.parent == (local().folder("cloud") / "results").resolve()
        and p.suffix.lower() == ext
        and p.is_file(),
        "检查云任务是否下载完成，或结果格式是否正确",
    )
    return p


class CloudImage(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return node(
            "CloudImage", "读取云图片", [io.String.Input("file", force_input=True)], [io.Image.Output()]
        )

    @classmethod
    def execute(cls, file):
        return io.NodeOutput(as_image(cloud_result(file, ".png")))


class CloudVideo(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return node(
            "CloudVideo", "读取云视频", [io.String.Input("file", force_input=True)], [io.Video.Output()]
        )

    @classmethod
    def execute(cls, file):
        return io.NodeOutput(InputImpl.VideoFromFile(str(cloud_result(file, ".mp4"))))


class CloudModel(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return node(
            "Cloud3D", "使用云端 GLB", [link(), io.String.Input("file", force_input=True)], [PROJECT.Output()]
        )

    @classmethod
    def execute(cls, project, file):
        q = deepcopy(project)
        q["scene"].update(
            preset="glb", model=Catalog(local()).import_file(q, cloud_result(file, ".glb"), "glb")
        )
        if q["scene"]["model"] != project["scene"]["model"]:
            q["scene"].pop("glb_floor_percent", None)
        protect(project, q)
        return io.NodeOutput(validate(q))


class Inspect(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return node(
            "Inspect",
            "检查工程与时间码",
            [link()],
            [strout("镜头摘要"), strout("缺件与工具 JSON"), strout("时间码 JSON"), PROJECT.Output()],
            "即使没有 Blender 和模型也能检查分镜。",
            True,
        )

    @classmethod
    def fingerprint_inputs(cls, **kwargs):
        return float("nan")

    @classmethod
    def execute(cls, project):
        validate(project)
        h = local()
        missing = Catalog(h).missing(project)
        info = {
            "missing": {k: project["assets"][k]["name"] for k in missing},
            "tools": {k: bool(h.tool(k, False)) for k in ("blender", "ffmpeg", "ffprobe", "llama")},
        }
        lines = [f"{project['name']} · {total(project)} 帧 · {project['fps']} fps"]
        timecodes = []
        for s, a, b in timeline(project):
            lines.append(f"{s['id']}   {a}–{b - 1}   {s['label']}   {s['move']}   {s['lens']} mm")
            timecodes.append(dict(shot=s["id"], start=a, end_exclusive=b, fps=project["fps"]))
        if missing:
            lines.append("缺少素材 " + ", ".join(info["missing"].values()))
        summary = "\n".join(lines)
        return io.NodeOutput(
            summary,
            json.dumps(info, ensure_ascii=False),
            json.dumps(timecodes),
            project,
            ui=ui.PreviewText(summary),
        )


class LockGroups(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return node(
            "Locks",
            "锁定与解锁",
            [
                link(),
                text("shot_id", "镜头 ID，留空为全部", "S02"),
                choice("group", "锁定组", ["scene", "sequence", "audio", *GROUPS]),
                toggle("locked", "启用锁定", True),
            ],
            [PROJECT.Output(), strout("项目 JSON")],
            "scene / sequence / audio 为全片锁定。显式关闭可解锁。",
        )

    @classmethod
    def execute(cls, project, shot_id, group, locked):
        q = deepcopy(project)
        targets = [q] if group not in GROUPS else ([shot(q, shot_id)] if shot_id else q["shots"])
        for t in targets:
            if locked and group not in t["locks"]:
                t["locks"].append(group)
            if not locked and group in t["locks"]:
                t["locks"].remove(group)
        return result(q)


class Reframe(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return node(
            "Reframe",
            "调整画幅",
            [link(), choice("ratio", "输出比例", ["9:16", "1:1", "4:5", "16:9", "4:3", "original"])],
            [PROJECT.Output(), strout("项目 JSON")],
            "竖版将侧标题移到下方，输出前请先检查构图。",
        )

    @classmethod
    def execute(cls, project, ratio):
        q = resize(project, ratio)
        protect(project, q)
        return result(q)


class Review(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return node(
            "Review",
            "参考图理解与审片",
            [
                io.Image.Input("images"),
                choice("provider", "接口", ["zzai", "compatible"]),
                text("model", "视觉模型 ID · 留空用设置", ""),
                text("prompt", "关注点", "请检查构图、主体遮挡和光线并给出可操作的修改。", True),
                toggle("allow", "同意发送画面与说明，并按 Token 计费"),
            ],
            [strout("建议"), strout("用量 JSON")],
            "每批限 1 至 4 张图片，只请求一次。",
        )

    @classmethod
    def execute(cls, images, provider, model, prompt, allow):
        h = local()
        ensure_online(h)
        require(allow and 1 <= len(images) <= 4, "请授权并选取 1 至 4 张预览图")
        clean_text(model, 180)
        clean_text(prompt, 2000, False)
        files = []
        try:
            for x in images:
                checked()
                files.append(tensor_png(h, x))
            answer, usage = Chat(h, provider).complete(
                "你是摄影指导，用中文审阅这些画面。区分实际观察与猜测。",
                prompt,
                model,
                authorized=allow,
                images=files,
            )
            return io.NodeOutput(answer, json.dumps(usage, ensure_ascii=False))
        finally:
            for f in files:
                f.unlink(missing_ok=True)


class Soundtrack(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return node(
            "Soundtrack",
            "提取项目配乐",
            [link()],
            [io.Audio.Output(display_name="混合音轨"), strout("节拍帧")],
            "输出当前音量、偏移和片长下的 48 kHz 双声道音轨。",
        )

    @classmethod
    def execute(cls, project):
        h = local()
        validate(project)
        data = media.audio_mix(h, project, checked)
        return io.NodeOutput(
            {"waveform": torch.from_numpy(data).unsqueeze(0), "sample_rate": 48000},
            json.dumps(project["beats"]),
        )


class SelectTake(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return node(
            "Take",
            "选用候选镜头",
            [
                link(),
                PROJECT.Input("candidate", display_name="候选工程"),
                text("shot_id", "选取镜头 ID", "S02"),
                toggle("use_candidate", "采用候选"),
            ],
            [PROJECT.Output(), strout("项目 JSON")],
            "对照两条分支，保留原场景、其他镜头和音轨。",
        )

    @classmethod
    def execute(cls, project, candidate, shot_id, use_candidate):
        if not use_candidate:
            return result(project)
        picked = deepcopy(shot(validate(candidate), shot_id))
        q = deepcopy(project)
        old = shot(q, shot_id)
        q["takes"].setdefault(shot_id, []).append(dict(id=uid(), name="选片前", shot=deepcopy(old)))
        picked["locks"] = old["locks"]
        remap_comments(q["comments"], shot_id, old["frames"], picked["frames"])
        q["shots"][q["shots"].index(old)] = picked
        if picked["replacement"]:
            aid = picked["replacement"]
            q["assets"][aid] = candidate["assets"][aid]
        protect(project, q)
        return result(q)


class Timing(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return node(
            "Timing",
            "项目帧率与镜头变时",
            [
                link(),
                scalar("fps", "项目帧率 · 0 保留", 0, 0, 120),
                choice("timing", "修改帧率时", ["duration", "frames"]),
                text("shot_id", "镜头 ID · 可留空", ""),
                scalar("length", "镜头新帧数 · 0 保留", 0, 0, 14400),
                choice("method", "变时方式", ["stretch", "speed"]),
            ],
            [PROJECT.Output(), strout("项目 JSON")],
            "先调帧率，duration 保持片长，frames 保留帧数。单镜长度按新帧率填写。",
        )

    @classmethod
    def execute(cls, project, fps, timing, shot_id, length, method):
        q = conform_fps(project, fps or project["fps"], timing)
        if length:
            require(shot_id, "请指定需要变时的镜头")
            s = shot(q, shot_id)
            if s["frames"] != length:
                q["takes"].setdefault(shot_id, []).append(dict(id=uid(), name="变时前", shot=deepcopy(s)))
                retime(s, length, method, comments=q["comments"])
        protect(project, q)
        return result(q)


class Match(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return node(
            "Match",
            "复用镜头参数",
            [
                link(),
                text("source", "来源镜头", "S01"),
                text("targets", "目标镜头 · 逗号分隔", "S02,S03"),
                toggle("camera", "相机与关键帧"),
                toggle("light", "灯光", True),
                toggle("motion", "主体动作"),
                toggle("titles", "落版文字与位置"),
                toggle("apply", "应用并保留上一版"),
            ],
            [PROJECT.Output(display_name="工程"), strout("差异清单"), strout("项目 JSON")],
            "先看差异，再开启应用。保留每镜时长，等比例换算关键帧。遇到锁定整组取消。",
        )

    @classmethod
    def execute(cls, project, source, targets, camera, light, motion, titles, apply):
        ids = [sid.strip() for sid in targets.replace("，", ",").split(",") if sid.strip()]
        groups = [
            k for k, on in zip(("camera", "light", "object", "titles"), (camera, light, motion, titles)) if on
        ]
        q, diff = match_shots(project, source.strip(), ids, groups, apply=apply)
        return io.NodeOutput(q, json.dumps(diff, ensure_ascii=False), json.dumps(q, ensure_ascii=False))


NODES = [
    Project,
    Import,
    Scene,
    Camera,
    Director,
    Accept,
    Beats,
    Storyboard,
    Controls,
    Render,
    Replace,
    Edit,
    Export,
    Store,
    Quote,
    Submit,
    Query,
    CloudImage,
    CloudVideo,
    CloudModel,
    Inspect,
    LockGroups,
    Reframe,
    Review,
    Soundtrack,
    SelectTake,
    Timing,
    Motion,
    ReferenceViews,
    Match,
    Ledger,
]


class NanoExtension(ComfyExtension):
    async def get_node_list(self) -> list[type[io.ComfyNode]]:
        return NODES
