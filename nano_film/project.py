"""Versioned, portable shot sheet. No executable code or machine paths in a project."""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import math
import re
from pathlib import Path
from .common import (
    FilmError,
    RevisionConflict,
    clean_text,
    numeric,
    inside,
    digest,
    read_json,
    write_json,
    key,
    uid,
    lock,
)

SCHEMA = 1
CAMERA = {
    "move",
    "az",
    "end_az",
    "elevation",
    "end_elevation",
    "distance",
    "end_distance",
    "lens",
    "end_lens",
    "target",
    "end_target",
    "shift",
    "shift_y",
    "roll",
    "end_roll",
    "ease",
    "hold",
    "focus",
    "end_focus",
    "aperture",
    "keys",
    "rail",
    "aim",
    "curve_end",
}
LIGHT = {"lighting", "light_level", "light_angle", "rim", "hue", "end_light_angle"}
OBJECT = {"spin", "spin_end", "lift", "lift_end", "object_track"}
CUT = {
    "frames",
    "label",
    "note",
    "title",
    "subtitle",
    "title_pos",
    "title_from",
    "title_to",
    "intentional_hold",
}
SOURCE = {"replacement", "fit", "source_in", "source_out"}
GROUPS = {"camera": CAMERA, "light": LIGHT, "object": OBJECT, "edit": CUT, "source": SOURCE}
CONTROLS = set().union(*GROUPS.values())
ASSET_KINDS = {
    "glb": ("glb",),
    "texture": ("jpeg", "jpg", "png", "webp"),
    "env": ("hdr", "exr"),
    "audio": ("wav", "mp3", "ogg", "flac", "m4a", "aac", "opus"),
    "video": ("mp4", "webm", "mov", "avi", "mkv", "m4v"),
}
PRESETS = ("headphones", "gallery", "sculpture", "primitives", "glb")
SHAPES = ("cube", "bead", "ring", "rod", "disc", "cone", "arch", "glb")
PALETTES = {
    "pearl": ("#f3a6a8", "#f8e7dc", "#a76063"),
    "ink": ("#69d2e7", "#2a405a", "#10172a"),
    "sand": ("#e6a65b", "#f5e1c8", "#9a6044"),
    "iris": ("#ce91ff", "#332454", "#161329"),
    "mint": ("#83ddc3", "#d6efdf", "#347d76"),
}
COLOR = re.compile("^#[0-9a-fA-F]{6}$")
CAM_KEYS = {"f", "az", "elevation", "distance", "lens", "target", "roll", "focus"}
POSE_KEYS = {"f", "location", "rotation", "scale"}
SAFE_NAME = re.compile(r'^[^/\\:\x00-\x1f*?"<>|]{1,140}$')


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def make_shot(sid="S01", frames=96, **overrides):
    result = dict(
        id=sid,
        label="产品全景",
        frames=frames,
        move="dolly",
        az=-22.0,
        end_az=-10.0,
        elevation=11.0,
        end_elevation=5.0,
        distance=7.3,
        end_distance=5.9,
        lens=49.0,
        end_lens=49.0,
        target=1.39,
        end_target=1.39,
        shift=0.0,
        shift_y=0.0,
        roll=0.0,
        end_roll=0.0,
        ease="smooth",
        hold=0,
        focus=0.0,
        end_focus=0.0,
        aperture=0.0,
        keys=[],
        rail=[],
        aim=[],
        lighting="soft",
        light_level=1.0,
        light_angle=-38.0,
        end_light_angle=-38.0,
        rim=1.0,
        hue="#fff0e6",
        spin=0.0,
        spin_end=0.0,
        lift=0.0,
        lift_end=0.0,
        object_track=[],
        title="",
        subtitle="",
        title_pos="right",
        title_from=0,
        title_to=0,
        note="",
        intentional_hold=False,
        locks=[],
        replacement="",
        fit="stretch",
    )
    return {**result, **overrides}


def template(kind="product", *, name=None, fps=24, width=1280, height=720, pid=None):
    if kind not in ("product", "music", "walk", "blank"):
        raise FilmError("未知模板")
    names = dict(
        product="声场 · 耳机发布片", music="引力 · 节拍雕塑", walk="光廊 · 空间漫游", blank="未命名影片"
    )
    size = fps * 4
    shots = [
        make_shot(
            frames=size,
            label="逆光入场",
            az=-42,
            end_az=-16,
            distance=9.7,
            end_distance=7.35,
            elevation=16,
            end_elevation=6,
            lighting="edge",
            rim=1.65,
            light_angle=115,
            end_light_angle=42,
            note="从轮廓推到全貌，音乐起拍时露出侧面。",
        ),
        make_shot(
            "S02",
            size,
            label="环绕细节",
            move="orbit",
            az=27,
            end_az=102,
            elevation=4,
            end_elevation=15,
            lens=62,
            end_lens=62,
            distance=5.9,
            end_distance=5.55,
            target=0.85,
            end_target=0.57,
            light_angle=-28,
            end_light_angle=55,
            note="沿耳罩弧线缓缓绕行，露出拉丝金属。",
        ),
        make_shot(
            "S03",
            size,
            label="品牌定格",
            move="pull",
            az=-15,
            end_az=-2,
            distance=7.4,
            end_distance=8.3,
            elevation=9,
            end_elevation=2,
            shift=0.202,
            hold=min(16, size - 1),
            title="AURA",
            subtitle="SOUND  /  IN MOTION",
            title_from=fps // 2,
            note="右侧留白，落版后停住。",
        ),
    ]
    preset, palette = "headphones", "pearl"
    if kind == "music":
        preset, palette = "sculpture", "iris"
        shots = [
            make_shot(
                f"S{i + 1:02}",
                fps * 2,
                label=title,
                move="orbit",
                az=a,
                end_az=b,
                distance=d,
                end_distance=d * 0.88,
                elevation=el,
                end_elevation=el + 12,
                target=1.5,
                end_target=1.5,
                ease="linear",
                spin=20 * i,
                spin_end=20 * i + 65,
                light_angle=-55 + i * 40,
                end_light_angle=i * 40,
                rim=1.8,
                lighting="neon",
            )
            for i, (title, a, b, d, el) in enumerate(
                [
                    ("苏醒", -10, 35, 8, 8),
                    ("旋转", 45, 130, 5, 20),
                    ("漂浮", 160, 205, 7, -6),
                    ("近听", 125, 10, 4.4, 1),
                    ("回旋", 200, 315, 5.9, 29),
                    ("归位", 330, 360, 9, 6),
                ]
            )
        ]
    if kind == "walk":
        preset, palette = "gallery", "sand"
        shots = [
            make_shot(
                f"S{i + 1:02}",
                size,
                label=title,
                move="path",
                rail=path,
                aim=aim,
                lens=27,
                end_lens=27,
                lighting="sun",
                ease="linear",
                light_level=1.4,
            )
            for i, (title, path, aim) in enumerate(
                [
                    ("进入", [[0.1, -8, 1.4], [0.1, -4.5, 1.7]], [[0, 0, 1.65], [0, 0, 1.45]]),
                    ("侧移", [[-2, -2.4, 1.15], [-2.3, 0, 1.4], [-1.5, 2, 1.75]], [[0, 0, 1.5], [0, 0, 1.5]]),
                    ("回望", [[1.5, 3, 1.8], [0, 6.6, 1.55]], [[0, 0, 1.65], [0, 0, 1.55]]),
                ]
            )
        ]
    if kind == "blank":
        preset, palette = "primitives", "mint"
        shots = [make_shot(frames=size)]
    accent, backdrop, floor = PALETTES[palette]
    scene = dict(
        preset=preset,
        palette=palette,
        accent=accent,
        backdrop=backdrop,
        floor=floor,
        scale=1.0,
        yaw=0.0,
        x=0.0,
        y=0.0,
        z=0.0,
        model="",
        texture="",
        env="",
        props=[],
        roughness=0.32,
        seed=31,
        show_stage=True,
        color="AgX",
    )
    length = sum(x["frames"] for x in shots)
    p = dict(
        schema=SCHEMA,
        id=pid or uid(),
        revision=0,
        name=name or names[kind],
        fps=fps,
        width=width,
        height=height,
        scene=scene,
        shots=shots,
        assets={},
        audio="builtin",
        volume=0.76,
        audio_offset=0.0,
        beats=sorted(
            {round(i * fps / 2) for i in range(math.ceil(length * 2 / fps)) if round(i * fps / 2) < length}
        ),
        comments=[],
        takes={},
        locks=[],
        updated=stamp(),
    )
    validate(p)
    return p


def four_views(p, order="tripo", size=1024, distance=8.8, target=1.4):
    """Fork a local four-camera study with clean backgrounds and provider-specific ordering."""
    validate(p)
    enum(order, ("tripo", "hunyuan"), "多视图顺序")
    numeric(size, 256, 4096, "单张像素", True)
    require(size % 2 == 0, "单张尺寸必须为偶数")
    numeric(distance, 0.5, 500, "四向机距")
    numeric(target, -100, 100, "四向目标高度")
    q = template("blank", name=p["name"][:87] + " · 四向参考", fps=p["fps"], width=size, height=size)
    scene = q["scene"] = deepcopy(p["scene"])
    scene.update(show_stage=False, env="", backdrop="#eeeeee")
    assets = {scene["texture"], scene["model"]}
    for prop in scene["props"]:
        if prop["shape"] == "glb":
            assets.add(prop["model"])
    q["assets"] = {k: deepcopy(p["assets"][k]) for k in sorted(assets) if k}
    sides = [("Front", "正面", 0), ("Left", "左侧", -90), ("Back", "背面", 180), ("Right", "右侧", 90)]
    if order == "hunyuan":
        sides[2], sides[3] = sides[3], sides[2]
    q["shots"] = [
        make_shot(
            sid,
            1,
            label=label,
            move="still",
            az=az,
            end_az=az,
            distance=distance,
            end_distance=distance,
            target=target,
            end_target=target,
            elevation=2,
            end_elevation=2,
            lens=80,
            end_lens=80,
            light_level=0.92,
            intentional_hold=True,
        )
        for sid, label, az in sides
    ]
    q.update(beats=[], audio="", comments=[], takes={}, locks=[])
    return validate(q)


def require(test, error):
    if not test:
        raise FilmError(error)


def vector(v, length=3, bound=1000):
    require(isinstance(v, list) and len(v) == length, "坐标长度有误")
    for x in v:
        numeric(x, -bound, bound, "坐标")


def enum(x, options, label):
    require(x in options, f"不支持的{label} {str(x)[:70]}")


def ref(p, aid, kind, optional=True):
    if not aid and optional and aid == "":
        return
    require(aid in p["assets"] and p["assets"][aid]["kind"] == kind, f"缺少 {kind} 资源 {aid}")


def check_track(track, frames, camera=False):
    require(isinstance(track, list) and len(track) <= 256, "关键帧超过上限")
    last = -1
    for item in track:
        require(isinstance(item, dict) and set(item) <= (CAM_KEYS if camera else POSE_KEYS), "关键帧格式错误")
        last = numeric(item["f"], last + 1, frames - 1, "关键帧序号", True)
        for k, v in item.items():
            if k in ("location", "rotation"):
                vector(v)
            elif k in ("distance", "scale", "lens"):
                numeric(v, 0.01, 500, k)
            elif k != "f":
                numeric(v, -2000, 2000, k)


def source_range(s):
    """Source time in seconds, independent of project fps. Zero out means native end."""
    a = numeric(s.get("source_in", 0), 0, 86400, "视频入点")
    b = numeric(s.get("source_out", 0), 0, 86400, "视频出点")
    require(not b or b > a, "视频出点必须晚于入点，出点填 0 表示直到片尾")
    require(s.get("replacement") or not (a or b), "请先指定替换视频，再选择素材区间")
    return a, b


def check_shot(p, s):
    key(s["id"])
    for k in ("label", "note", "title", "subtitle"):
        clean_text(s[k], 800 if k == "note" else 120)
    n = numeric(s["frames"], 1, 14400, "镜头帧数", True)
    numeric(s["hold"], 0, n - 1, "停顿帧", True)
    numeric(s.get("curve_end", 1), 0.000000001, 1, "运动曲线区间")
    numeric(s["title_from"], 0, n - 1, "标题开始", True)
    numeric(s["title_to"], 0, n, "标题结束", True)
    require(not s["title_to"] or s["title_to"] > s["title_from"], "标题区间错误")
    require(type(s["intentional_hold"]) is bool, "定格格式有误")
    require(isinstance(s["locks"], list) and set(s["locks"]) <= set(GROUPS), "未知锁定组")
    require(bool(COLOR.fullmatch(s["hue"])), "请使用十六进制灯光颜色")
    enum(s["move"], ("dolly", "orbit", "pull", "still", "path", "zoom", "custom"), "运镜")
    enum(s["ease"], ("linear", "smooth", "ease_in", "ease_out", "smoother"), "速度曲线")
    enum(s["lighting"], ("edge", "soft", "sun", "neon", "low"), "灯光")
    enum(s["title_pos"], ("left", "right", "center", "bottom"), "标题位置")
    enum(s["fit"], ("trim", "freeze", "stretch", "loop"), "替换方式")
    source_range(s)
    for names, lo, hi in [
        ("az end_az spin spin_end roll end_roll light_angle end_light_angle", -3600, 3600),
        ("distance end_distance", 0.05, 500),
        ("lens end_lens", 8, 400),
        ("elevation end_elevation", -89, 89),
        ("shift shift_y", -1, 1),
        ("light_level rim", 0, 30),
        ("target end_target lift lift_end", -100, 100),
        ("aperture", 0, 64),
        ("focus end_focus", -100, 100),
    ]:
        for k in names.split():
            numeric(s[k], lo, hi, k)
    check_track(s["keys"], n, True)
    check_track(s["object_track"], n)
    for k in ("rail", "aim"):
        require(isinstance(s[k], list) and len(s[k]) <= 100, "路径点过多")
        for v in s[k]:
            vector(v)
    if s["move"] == "path":
        require(len(s["rail"]) >= 2 and s["aim"], "轨道镜头至少需要两个路径点和一个目标")
    ref(p, s["replacement"], "video")


def check_project(p):
    require(type(p) is dict and p.get("schema") == SCHEMA, "工程格式不兼容，请使用对应版本，原文件已保留")
    key(p["id"])
    clean_text(p["name"], 100, False)
    numeric(p["revision"], 0, 100000000, "版本", True)
    numeric(p["fps"], 1, 120, "帧率", True)
    for k in ("width", "height"):
        numeric(p[k], 64, 8192, k, True)
        require(not p[k] % 2, "宽高必须为偶数")
    require(p["width"] * p["height"] <= 33554432, "画幅过大")
    require(type(p["assets"]) is dict and len(p["assets"]) <= 1000, "素材清单有误")
    for aid, item in p["assets"].items():
        key(aid)
        require(set(item) == {"name", "sha", "kind", "ext"}, "资源字段有误")
        require(bool(SAFE_NAME.fullmatch(item["name"])) and item["name"] not in (".", ".."), "素材名不合规")
        require(re.fullmatch("[a-f0-9]{64}", item["sha"]), "资源指纹错误")
        enum(item["kind"], ASSET_KINDS, "资源类型")
        enum(item["ext"], ASSET_KINDS[item["kind"]], "后缀")
    if p["audio"] not in ("", "builtin"):
        ref(p, p["audio"], "audio", False)
    numeric(p["volume"], 0, 4, "音量")
    numeric(p["audio_offset"], -86400, 86400, "音轨偏移")
    scene = p["scene"]
    enum(scene["preset"], PRESETS, "主体")
    require(type(scene["show_stage"]) is bool and type(scene["palette"]) is str, "场景设置格式有误")
    enum(scene["color"], ("AgX", "Standard", "Filmic"), "色彩")
    for k in ("accent", "backdrop", "floor"):
        require(bool(COLOR.fullmatch(scene[k])), "颜色格式错误")
    numeric(scene["seed"], 0, 2147483647, "种子", True)
    numeric(scene["roughness"], 0, 1, "粗糙度")
    numeric(scene["scale"], 0.001, 100, "比例")
    cutoff = numeric(scene.get("glb_floor_percent", 0), 0, 25, "GLB 独立底座高度百分比")
    require(not cutoff or scene["preset"] == "glb", "仅 GLB 主体可清除独立底座")
    for k in ("x", "y", "z", "yaw"):
        numeric(scene[k], -3600, 3600, k)
    ref(p, scene["model"], "glb", scene["preset"] != "glb")
    ref(p, scene["texture"], "texture")
    ref(p, scene["env"], "env")
    require(isinstance(scene["props"], list) and len(scene["props"]) <= 128, "道具过多")
    for prop in scene["props"]:
        enum(prop["shape"], SHAPES, "几何体")
        vector(prop["location"])
        vector(prop["rotation"])
        vector(prop["size"], 3, 100)
        require(min(prop["size"]) > 0 and COLOR.fullmatch(prop["color"]), "道具尺寸或颜色异常")
        if prop["shape"] == "glb":
            ref(p, prop["model"], "glb", False)
        check_track(prop.get("track", []), 14400)
    require(isinstance(p["shots"], list) and 1 <= len(p["shots"]) <= 120, "请保留 1 至 120 个镜头")
    seen = set()
    for s in p["shots"]:
        check_shot(p, s)
        require(s["id"].casefold() not in seen, "镜头 ID 重复")
        seen.add(s["id"].casefold())
    require(total(p) <= 216000, "项目总帧数过大")
    require(isinstance(p["beats"], list) and p["beats"] == sorted(set(p["beats"])), "节拍标记须递增")
    for f in p["beats"]:
        numeric(f, 0, 216000, "节拍", True)
    require(
        isinstance(p["locks"], list) and set(p["locks"]) <= {"scene", "audio", "sequence"}, "全局锁定有误"
    )
    require(isinstance(p["takes"], dict) and len(p["takes"]) <= 120, "候选组有误")
    for sid, items in p["takes"].items():
        key(sid)
        require(isinstance(items, list), "候选版本必须是列表")
        require(len(items) <= 200, "单镜版本超过 200")
        take_ids = set()
        for item in items:
            require(item["shot"]["id"] == sid, "候选镜头 ID 错误")
            clean_text(item["name"], 100)
            key(item["id"])
            require(item["id"] not in take_ids, "候选版本 ID 重复")
            take_ids.add(item["id"])
            check_shot(p, item["shot"])
    require(isinstance(p["comments"], list) and len(p["comments"]) <= 5000, "批注过多")
    for c in p["comments"]:
        key(c["shot"])
        numeric(c["f"], 0, 14399, "批注位置", True)
        clean_text(c["text"], 800)
    import json

    data = json.dumps(p, ensure_ascii=False, allow_nan=False)
    clean_text(data, 8000000)
    if len(data) > 500000:
        require(
            len(json.dumps(p, ensure_ascii=False, allow_nan=False, indent=2).encode("utf8")) <= 8 << 20,
            "项目清单超过 8 MiB，请减少候选版本或拆分工程",
        )
    require(
        not re.search(
            r'(?i)https?://|[a-z]:\\\\|[a-z]:/|"(?:password|api_?key|access_token|authorization)"\s*:', data
        ),
        "项目清单不允许包含外部链接、绝对文件路径或密钥",
    )

    # Unknown extension fields are preserved when exchanging projects. Apply the
    # same path restrictions to their raw text, before JSON slash escaping.
    def inspect(x):
        if isinstance(x, dict):
            for k, v in x.items():
                inspect(k)
                inspect(v)
        elif isinstance(x, list):
            for v in x:
                inspect(v)
        elif isinstance(x, str):
            require(
                not re.search(
                    r'(?i)file:/{1,3}|\\\\[^\\\s]+\\|(?:^|[\s="])//[^\s/]+/|(?:^|[\s="])/[^\s/]+/[^\s/]', x
                ),
                "项目中不能携带本机或共享目录的绝对路径",
            )

    inspect(p)
    return p


def validate(p):
    try:
        return check_project(p)
    except FilmError:
        raise
    except (TypeError, KeyError, ValueError, IndexError, AttributeError, OverflowError, RecursionError) as e:
        raise FilmError(f"工程数据有误 {e}") from e


def total(p):
    return sum(s["frames"] for s in p["shots"])


def shot(p, sid):
    for s in p["shots"]:
        if s["id"] == sid:
            return s
    raise FilmError(f"找不到镜头 {sid}")


def timeline(p):
    at = 0
    for s in p["shots"]:
        yield s, at, at + s["frames"]
        at += s["frames"]


def changed(before, after):
    return sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))


def protect(before, after):
    for k in before["locks"]:
        names = {"scene": ["scene"], "audio": ["audio", "audio_offset", "volume", "beats"], "sequence": []}[k]
        if k == "sequence":
            require(
                before["fps"] == after["fps"]
                and [(s["id"], s["frames"]) for s in before["shots"]]
                == [(s["id"], s["frames"]) for s in after["shots"]],
                "镜头顺序和长度已锁定",
            )
        require(not any(before[x] != after[x] for x in names), f"{k} 已锁定")
    for aid, item in before["assets"].items():
        require(after["assets"].get(aid) == item, "素材 ID 不可重绑定")
    other = {s["id"]: s for s in after["shots"]}
    for s in before["shots"]:
        if not s["locks"]:
            continue
        require(s["id"] in other, "锁定的镜头不能删除")
        diff = set(changed(s, other[s["id"]]))
        for group in s["locks"]:
            require(not diff.intersection(GROUPS[group]), f"{s['id']} 的 {group} 已锁定")


def curve_progress(u, mode):
    if mode == "smooth":
        return u * u * (3 - 2 * u)
    if mode == "smoother":
        return u * u * u * (u * (u * 6 - 15) + 10)
    if mode == "ease_in":
        return u * u
    if mode == "ease_out":
        return (2 - u) * u
    return u


def camera_values(s, frame):
    """Same keyed interpolation as Blender. A held tail samples its last moving frame."""
    end = s["frames"] - s["hold"] - 1
    f = min(end, numeric(frame, 0, s["frames"] - 1, "镜头帧", True))
    phase = s.get("curve_end", 1.0)
    t = (
        0.0
        if not end or s["move"] == "still"
        else curve_progress(f / end * phase, s["ease"]) / curve_progress(phase, s["ease"])
    )
    values = {}
    for k in ("az", "elevation", "distance", "target", "lens", "roll", "focus"):
        if s["move"] == "path" and k in ("az", "elevation", "distance", "target"):
            continue
        track = [(row["f"], row[k]) for row in s["keys"] if k in row]
        value = s[k] + (s["end_" + k] - s[k]) * t
        if track:
            value = track[0][1] if f <= track[0][0] else track[-1][1]
            for (a, left), (b, right) in zip(track, track[1:]):
                if a <= f <= b:
                    value = left + (right - left) * (f - a) / (b - a)
                    break
        values[k] = value
    return dict(frame=f, end=end, values=values)


def camera_key(s, frame, values=None):
    """Modify named channels only. Anchor unkeyed channels at the original endpoints."""
    require("camera" not in s["locks"], "相机已锁定")
    data = camera_values(s, frame)
    keys = {item["f"]: dict(item) for item in s["keys"]}
    if values is None:
        require(frame in keys, "此帧没有关键帧")
        del keys[frame]
    else:
        require(data["frame"] == frame, "请在尾部停顿之前设置关键帧")
        require(
            type(values) is dict and values and set(values) <= set(data["values"]), "请选择可调节的相机参数"
        )
        for k, v in values.items():
            if not any(k in point for point in s["keys"]):
                for f in {0, data["end"]}:
                    keys.setdefault(f, {"f": f})[k] = camera_values(s, f)["values"][k]
            keys.setdefault(frame, {"f": frame})[k] = v
    rows = [keys[f] for f in sorted(keys)]
    check_track(rows, s["frames"], True)
    s["keys"] = rows
    return s


def remap_points(track, ratio, last):
    points = {}
    for point in track:
        f = min(last, round(point["f"] * ratio))
        # Merge different keyed channels when two points round to one frame.
        if last == 0:
            points[f] = {**point, **points.get(f, {}), "f": f}
        else:
            points[f] = {**points.get(f, {}), **point, "f": f}
    return list(points.values())


def remap_comments(comments, sid, old, n, mode="stretch"):
    for c in comments:
        if c["shot"] == sid:
            f = c["f"] if mode == "speed" else round(c["f"] * (n - 1) / max(1, old - 1))
            c["f"] = min(n - 1, f)


def retime(s, n, mode="stretch", *, comments=()):
    old = s["frames"]
    enum(mode, ("speed", "stretch"), "变时模式")
    numeric(n, 1, 14400, "帧数", True)
    if old == n:
        return
    ratio = (n - 1) / max(1, old - 1)
    if mode == "speed":
        motion = max(1, old - 1 - s["hold"])
        if n >= old - s["hold"]:
            s["hold"] = n - (old - s["hold"])
        else:
            require(
                not s["keys"] and not s["object_track"] and s["move"] != "path", "裁短复杂镜头请用拉伸模式"
            )
            phase = s.get("curve_end", 1.0)
            stop = phase * (n - 1) / motion
            t = curve_progress(stop, s["ease"]) / curve_progress(phase, s["ease"])
            if stop > 0:
                s["curve_end"] = stop
            else:
                s.pop("curve_end", None)
            for a, b in [
                ("az", "end_az"),
                ("elevation", "end_elevation"),
                ("lens", "end_lens"),
                ("target", "end_target"),
                ("roll", "end_roll"),
                ("distance", "end_distance"),
                ("focus", "end_focus"),
                ("spin", "spin_end"),
                ("lift", "lift_end"),
                ("light_angle", "end_light_angle"),
            ]:
                s[b] = s[a] + (s[b] - s[a]) * t
            s["hold"] = 0
        ratio = 1
    else:
        s["hold"] = min(n - 1, round(s["hold"] * ratio))
    for name in ("keys", "object_track"):
        s[name] = remap_points(s[name], ratio, n - 1)
    s["title_from"] = min(n - 1, round(s["title_from"] * ratio))
    if s["title_to"]:
        end = round(s["title_to"] * n / old) if mode == "stretch" else s["title_to"]
        s["title_to"] = max(s["title_from"] + 1, min(n, end))
    remap_comments(comments, s["id"], old, n, mode)
    s["frames"] = n


def conform_fps(p, fps, mode="duration"):
    """Change the time base once, rounding cumulative cut points, not each shot."""
    validate(p)
    numeric(fps, 1, 120, "新帧率", True)
    enum(mode, ("duration", "frames"), "时间基准")
    q = deepcopy(p)
    if p["fps"] == fps:
        return q
    q["fps"] = fps
    require("sequence" not in p["locks"], "镜头顺序和时长已锁定")
    factor = fps / p["fps"]
    if mode == "duration":
        prev = 0
        for s, (_, a, b) in zip(q["shots"], timeline(p)):
            end = round(b * factor)
            require(end > prev, f"新帧率下 {s['id']} 不足一帧，请提高帧率或先加长该镜")
            retime(s, end - prev, comments=q["comments"])
            prev = end
        for variants in q["takes"].values():
            for v in variants:
                retime(v["shot"], max(1, round(v["shot"]["frames"] * factor)))
        for prop in q["scene"]["props"]:
            if prop.get("track"):
                require(round(prop["track"][-1]["f"] * factor) < 14400, "道具关键帧超出范围")
                prop["track"] = remap_points(prop["track"], factor, 14399)
    # Beat markers always follow physical time. Drop those outside a shorter film.
    q["beats"] = sorted({round(f * factor) for f in p["beats"] if round(f * factor) < total(q)})
    validate(q)
    protect(p, q)
    return q


def patch_sheet(p, changes, expected=None, name="修改前", save_take=True):
    validate(p)
    require(expected is None or p["revision"] == expected, "工程版本已变化，请重新读取差异")
    q = deepcopy(p)
    require(isinstance(changes, list) and 1 <= len(changes) <= 120, "需要 1 至 120 条镜头修改")
    diffs = []
    seen = set()
    for op in changes:
        require(isinstance(op, dict) and set(op) == {"id", "set"}, "修改项须包含 id 和 set")
        sid = op["id"]
        s = shot(q, sid)
        require(sid not in seen, "同镜修改应合并为一条")
        seen.add(sid)
        fields = op["set"]
        require(isinstance(fields, dict) and set(fields) <= CONTROLS, "包含不允许修改的字段")
        if "frames" in fields:
            retime(s, fields["frames"], comments=q["comments"])
        if "replacement" in fields and s["replacement"] != fields["replacement"]:
            s.pop("source_in", None)
            s.pop("source_out", None)
        s.update(deepcopy(fields))
        orig = shot(p, sid)
        diff = changed(orig, s)
        if diff:
            diffs.append(
                dict(
                    id=sid,
                    fields={k: {"from": orig.get(k), "to": s.get(k)} for k in diff},
                    render_frames=s["frames"] if set(diff) & (CAMERA | LIGHT | OBJECT | {"frames"}) else 0,
                )
            )
            if save_take:
                q["takes"].setdefault(sid, []).append(dict(id=uid(), shot=deepcopy(orig), name=name))
    validate(q)
    protect(p, q)
    return q, diffs


class ProjectStore:
    def __init__(self, home):
        self.home = home
        self.root = home.folder("projects")

    def path(self, pid):
        return inside(self.root, key(pid))

    def load(self, pid, revision=None):
        base = self.path(pid)
        path = base / "project.json" if revision is None else base / "history" / f"v{int(revision):06d}.json"
        p = validate(read_json(path))
        require(p["id"] == pid, "工程标识不匹配")
        require(revision is None or p["revision"] == int(revision), "修订号与文件不符")
        return p

    def recoverable(self, known=None):
        """Find the newest intact revision for projects whose head cannot open."""
        if known is None:
            known = self.list()
        good = {x["id"] for x in known}
        result = []
        for base in self.root.glob("*/history"):
            pid = base.parent.name
            if pid in good:
                continue
            for f in sorted(base.glob("v*.json"), reverse=True):
                try:
                    r = self.load(pid, int(f.stem[1:]))
                    result.append(
                        dict(id=pid, name=r["name"], revision=r["revision"], updated=r.get("updated", ""))
                    )
                    break
                except (OSError, ValueError, KeyError, RecursionError):
                    continue
        return result

    def recover_copy(self, pid, revision):
        p = self.load(pid, revision)
        p.update(id=uid(), revision=0, name=p["name"][:79] + " · 恢复 v" + str(revision))
        return self.save(p)

    def list(self):
        out = []
        for path in self.root.glob("*/project.json"):
            try:
                p = self.load(path.parent.name)
                out.append(
                    {k: p[k] for k in ("id", "name", "revision", "updated", "width", "height", "fps")}
                    | dict(frames=total(p), count=len(p["shots"]))
                )
            except (OSError, ValueError, KeyError, RecursionError):
                continue
        return sorted(out, key=lambda x: str(x["updated"]), reverse=True)

    def save(self, p, *, restore=False):
        p = validate(deepcopy(p))
        base = self.path(p["id"])
        with lock(base / ".save.lock"):
            path = base / "project.json"
            old = read_json(path, {})
            if old.get("revision", 0) != p["revision"]:
                raise RevisionConflict("工程已由其他窗口或 Agent 更新，请先刷新")
            if old and not restore:
                protect(old, p)
            if p == old:
                return p
            p["revision"] += 1
            p["updated"] = stamp()
            validate(p)
            write_json(base / "history" / f"v{p['revision']:06d}.json", p)
            write_json(path, p)
        return p

    def restore(self, pid, revision, expected):
        p = self.load(pid, revision)
        p["revision"] = expected
        return self.save(p, restore=True)
