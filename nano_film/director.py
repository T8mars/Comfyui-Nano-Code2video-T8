"""Constrained shot authoring, shared by the native host and desktop."""

from __future__ import annotations
from copy import deepcopy
import json
import re
import tempfile
import unicodedata
from pathlib import Path
from .common import FilmError, run, write_json, clean_text, numeric
from .project import patch_sheet, validate, shot, require, GROUPS, enum, CAMERA
from .assets import Catalog

MOVES = ("dolly", "pull", "orbit", "zoom", "still")
LABELS = {"dolly": "推近", "pull": "拉远", "orbit": "环绕", "zoom": "变焦", "still": "定格"}


def move_fields(s, move, angle=55, *, lens=None, overrides=None):
    """Resolve the starting lens before calculating the target of a zoom."""
    enum(move, MOVES, "运镜")
    if overrides is None:
        overrides = {}
    require(isinstance(overrides, dict), "更多镜头参数必须是 JSON 对象")
    start_lens = s["lens"] if lens is None else lens
    numeric(start_lens, 8, 400, "起始焦距")
    numeric(s["distance"], 0.05, 500, "起始距离")
    numeric(s["az"], -3600, 3600, "起始方位")
    fields = dict(
        move=move, keys=[], rail=[], aim=[], end_az=s["az"], end_elevation=s["elevation"],
        end_lens=start_lens, end_distance=s["distance"], end_roll=s["roll"], end_target=s["target"],
    )
    if lens is not None:
        fields["lens"] = lens
    if "curve_end" in s:
        fields["curve_end"] = 1.0
    if move == "dolly":
        require(s["distance"] > 0.05 or "end_distance" in overrides, "起始距离已是最小值 0.05 米，请增大后再推近")
        fields["end_distance"] = max(0.05, s["distance"] * 0.76)
    elif move == "pull":
        require(s["distance"] < 500 or "end_distance" in overrides, "起始距离已是最大值 500 米，请减小后再拉远")
        fields["end_distance"] = min(500.0, s["distance"] * 1.3)
    elif move == "orbit":
        fields["end_az"] = s["az"] + angle
    elif move == "zoom":
        require(start_lens < 400 or "end_lens" in overrides, "起始焦距已达 400 mm，请先减小焦距再变焦")
        fields["end_lens"] = min(400, start_lens * 1.35)
    fields.update(overrides)
    return fields


def camera_inputs(s, move, angle, lens, fields):
    """Translate the public Camera node's optional lens and JSON into one edit."""
    extra = json.loads(fields) if fields.strip() else {}
    require(isinstance(extra, dict), "更多镜头参数必须是 JSON 对象")
    if move == "keep":
        values = dict(lens=lens, end_lens=lens) if lens else {}
        return {**values, **extra}
    base = {**s, **extra}
    return move_fields(base, move, angle, lens=extra.get("lens", lens or None), overrides=extra)


def explicit(s, text):
    """Exact numeric instructions take precedence over stylistic suggestions."""
    out = {}
    focal = re.search(r"(\d+(?:\.\d+)?)\s*(?:mm|毫米)", text, re.I)
    lens = float(focal[1]) if focal else None
    if re.search(
        r"(?:不要|不能|别|禁止|避免|取消|不再)\s*(?:向?[左右]绕|环绕|绕到|绕拍|推进|推近|拉远|后拉|变焦|固定|静止|停|定格)",
        text,
    ):
        raise FilmError("请直接说明想要的运镜，例如「第二镜固定机位」")
    for word, move in [
        ("左绕", "orbit"),
        ("右绕", "orbit"),
        ("环绕", "orbit"),
        ("绕到", "orbit"),
        ("绕拍", "orbit"),
        ("orbit", "orbit"),
        ("推进", "dolly"),
        ("推近", "dolly"),
        ("拉远", "pull"),
        ("后拉", "pull"),
        ("变焦", "zoom"),
        ("固定机位", "still"),
        ("固定镜头", "still"),
        ("静止", "still"),
    ]:
        if word in text.lower():
            angle = re.search(r"(-?\d+(?:\.\d+)?)\s*(?:°|度|deg)", text)
            a = float(angle[1]) if angle else 180 if "背面" in text else 55
            if any(t in text.lower() for t in ("左", "逆时针", "left")):
                a = -abs(a)
            out.update(move_fields(s, move, a, lens=lens))
            break
    hold = re.search(r"(?:停|留|定格|hold)\D{0,6}(\d+)\s*(?:帧|frames?)", text, re.I)
    if hold:
        out["hold"] = int(hold[1])
    if lens is not None and "move" not in out:
        out.update(lens=lens, end_lens=lens)
    if "匀速" in text:
        out["ease"] = "linear"
    if "缓入缓出" in text:
        out["ease"] = "smoother"
    return out


def ordinal(n):
    if n.isdecimal():
        return int(n)
    numbers = "零一二三四五六七八九"

    def spell(i):
        if i < 10:
            return numbers[i]
        if i < 100:
            return (numbers[i // 10] if i >= 20 else "") + "十" + (numbers[i % 10] if i % 10 else "")
        return "一百" + ("" if i == 100 else ("零" if i < 110 else "一" if i < 120 else "") + spell(i - 100))

    return next((i for i in range(1, 121) if spell(i) == n.replace("两", "二")), 0)


def instruction_scope(p, text, ids):
    """Resolve mentions within the user's selection before contacting a model."""
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(r"(?<!第)镜头\s*([0-9]+)(?![0-9]|\s*(?:mm|毫米|度|°|帧|秒))", r"第\1镜", text, flags=re.I)
    text = re.sub(r"(?:别|不要|不)(?:动|改|修改|调整)(?:其他|其它|剩下|其余)(?:的)?镜头", "", text)
    text = re.sub(r"(?:其他|其它|剩下|其余)(?:的)?镜头(?:保持原样|保持不变|不变|不动|别动|不改)", "", text)
    order = [s["id"] for s in p["shots"]]
    allowed = list(ids or order)
    require(
        all(sid in order for sid in allowed) and len(set(allowed)) == len(allowed), "所选镜头不存在或重复"
    )
    names = {sid.lower(): sid for sid in order}
    # The ASCII boundary keeps Chinese words adjacent to a shot ID valid.
    refs = re.compile(
        r"(?<![a-z0-9_-])("
        + "|".join(re.escape(sid) for sid in order)
        + r"|s[0-9]+)(?![a-z0-9_-])|第\s*([0-9]+|[零一二两三四五六七八九十百]+)\s*个?\s*镜头?",
        re.I | re.ASCII,
    )

    def resolve(m):
        if m[2]:
            n = ordinal(m[2])
            require(1 <= n <= len(order), "镜头序号超出范围")
            return order[n - 1]
        name = m[1].lower()
        if name not in names:
            name = f"s{int(name[1:]):02d}"
        require(name in names, "找不到镜头 " + m[1])
        return names[name]

    clauses = {}
    active = []
    excluded = set()
    intro = []
    for part in re.split(r"[，,。；;\n]+", text):
        if not part.strip():
            continue
        require(
            not re.search(r"(?i)\bs[0-9]+\s*[-~至到]\s*s?[0-9]+", part, re.ASCII),
            "请逐个列出镜头 ID，例如 S01、S02、S03",
        )
        targets = list(dict.fromkeys(resolve(m) for m in refs.finditer(part)))
        if re.search(r"不(?:要)?(?:改|动|变|调整|修改)|别(?:改|动|调整|修改)|保持原样|保持不变", part):
            excluded.update(targets)
            if not targets:
                require(active, "请明确写出要修改的镜头和运镜")
                excluded.update(active)
            active = []
            continue
        if targets:
            active = targets
        if active:
            for sid in active:
                clauses.setdefault(sid, []).append(part)
        else:
            intro.append(part)
    if not clauses:
        require(not excluded and intro, "请明确写出要修改的镜头")
        return {sid: "，".join(intro) for sid in allowed}
    require(not excluded.intersection(clauses), "同一镜头被要求修改和保留，请分开说明")
    require(all(sid in allowed for sid in clauses), "指令超出所选镜头，请检查作用范围")
    return {sid: "，".join(intro + clauses[sid]) for sid in allowed if sid in clauses}


def llm_schema(count):
    fields = {
        "label": {"type": "string"},
        "note": {"type": "string"},
        "move": {"type": "string", "enum": list(MOVES)},
        "lighting": {"type": "string", "enum": ["soft", "edge", "neon", "sun", "low"]},
        "ease": {"type": "string", "enum": ["smooth", "smoother", "ease_out", "ease_in", "linear"]},
    }
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "shots": {
                "type": "array",
                "minItems": count,
                "maxItems": count,
                "items": {
                    "type": "object",
                    "properties": fields,
                    "required": list(fields),
                    "additionalProperties": False,
                },
            }
        },
        "required": ["shots"],
    }


def model_path(home, selected=""):
    selected = selected or home.config.get("local_gguf", "")
    choices = [item for item in Catalog(home).scan() if item["compatible"]]
    if not choices:
        raise FilmError("未找到 GGUF，请设置模型路径并刷新")
    if selected:
        paths = [Path(item["path"]) for item in choices if selected in (item["name"], item["path"])]
        require(len(paths) == 1, "模型路径已变化或同名，请重新选择完整路径")
        return paths[0]
    return Path(next((item for item in choices if "qwen3-1.7b" in item["name"].lower()), choices[0])["path"])


def local_reply(home, system, text, schema, selected="", check=None):
    model = model_path(home, selected)
    with tempfile.TemporaryDirectory(dir=home.root) as td:
        root = Path(td)
        text = text.replace("<|", "‹|")
        prompt = (
            "<|im_start|>system\n"
            + system
            + "<|im_end|>\n<|im_start|>user\n"
            + text
            + "\n/no_think<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"
        )
        (root / "prompt.txt").write_text(prompt, "utf-8")
        write_json(root / "shape.json", schema)
        args = [
            home.tool("llama"),
            "-m",
            model,
            "--file",
            root / "prompt.txt",
            "--json-schema-file",
            root / "shape.json",
            "-c",
            "8192",
            "-n",
            "2600",
            "-t",
            "8",
            "--no-conversation",
            "--no-display-prompt",
            "--no-warmup",
            "--simple-io",
            "--temp",
            "0.42",
            "--seed",
            "152",
            "--no-perf",
        ]
        output = run(args, check=check, timeout=480, cwd=root, stdout_only=True)
    return output


def parse_reply(raw):
    try:
        raw = re.sub(r"<think>.*?</think>", "", raw, flags=re.S).strip()
        start = raw.index("{")
        obj, _ = json.JSONDecoder().raw_decode(raw[start:])
        require(isinstance(obj, dict) and isinstance(obj.get("shots"), list), "编导返回格式错误")
        return obj["shots"]
    except (ValueError, TypeError, KeyError):
        raise FilmError("编导未返回可用镜头表，原项目已保留，请重试或改用手动操作")


def suggest(home, p, text, ids=None, provider="rules", model="", check=None, authorized=False, client=None):
    validate(p)
    clean_text(text, 2000, False)
    enum(provider, ("rules", "gguf", "zzai", "compatible"), "编导方式")
    scope = instruction_scope(p, text, ids)
    require(1 <= len(scope) <= 12, "每次请选 1 到 12 个镜头")
    shots = [shot(p, sid) for sid in scope]
    usage = None
    proposed = []
    if provider != "rules":
        system = (
            "你是中文摄影指导。给每个镜头规划一个可实拍的动作。按输入顺序只返回严格 JSON。"
            "label 用八字内的中文标题，note 用不超过35字的中文描述画面、节奏和切点。"
            "move 可选 dolly 推近、pull 拉远、orbit 环绕、zoom 变焦、still 静止。"
            "lighting 可选 soft 柔光、edge 轮廓光、neon 霓虹、sun 日光、low 暗调。"
            "ease 可选 smooth、smoother、ease_out、ease_in、linear。"
            '示例 {"shots":[{"label":"擦肩","note":"镜头沿边缘行进，在亮光处切出。",'
            '"move":"orbit","lighting":"edge","ease":"smooth"}]}'
        )
        brief = json.dumps(
            dict(
                要求=text,
                主体=p["scene"]["preset"],
                镜头总数=len(shots),
                镜头=[
                    {
                        "镜号": s["id"],
                        "时长秒": round(s["frames"] / p["fps"], 2),
                        "名称": s["label"],
                        "机位": s["move"],
                    }
                    for s in shots
                ],
            ),
            ensure_ascii=False,
        )
        if provider == "gguf":
            raw = local_reply(home, system, brief, llm_schema(len(shots)), model, check)
        else:
            if client is None:
                from .cloud import Chat

                client = Chat(home, provider)
            raw, usage = client.complete(system, brief, model, authorized=authorized)
        proposed = parse_reply(raw)
        require(len(proposed) == len(shots), "编导返回的镜头数量与选择不符，未应用")
    ops = []
    for i, s in enumerate(shots):
        direct = explicit(s, scope[s["id"]])
        if proposed:
            v = proposed[i]
            require(
                type(v) is dict and set(v) == {"label", "note", "move", "lighting", "ease"}, "编导字段不匹配"
            )
            enum(v["move"], MOVES, "运镜")
            fields = dict(v)
            if "camera" not in s["locks"] and "move" not in direct:
                fields.update(move_fields(s, v["move"], lens=direct.get("lens")))
                if v["move"] == "zoom" and "lens" in direct:
                    direct.pop("end_lens", None)
            for group in s["locks"]:
                for field in GROUPS[group]:
                    fields.pop(field, None)
            fields.update(direct)
        elif direct:
            fields = direct
        else:
            raise FilmError(
                "快速指令支持推近、拉远、环绕角度、变焦、停顿帧和焦距。自由创意请选本地模型或贞贞。"
            )
        ops.append({"id": s["id"], "set": fields})
    _, diffs = patch_sheet(p, ops, expected=p["revision"], save_take=False)
    return {"revision": p["revision"], "changes": ops, "diff": diffs, "usage": usage, "provider": provider}
