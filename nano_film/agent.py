"""Local project tools. Stdio, no app process and no network listener required."""

from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from . import __version__
from .common import (
    BASE,
    Home,
    FilmError,
    Cancelled,
    key,
    uid,
    read_json,
    write_json,
    safe_error,
    subprocess_env,
    NO_WINDOW,
    lock,
)
from .project import (
    template,
    require,
    shot,
    validate,
    patch_sheet,
    ProjectStore,
    enum,
    total,
    GROUPS,
    protect,
    stamp,
    four_views,
)
from .assets import Catalog
from .editing import MATCH_GROUPS, DELIVERIES, match_changes, export_file, section_for
from .director import suggest


def field(kind, desc="", **schema):
    return dict(type=kind, description=desc, **schema)


STR = field("string")
REV = field("integer", "从 read_project 获取", minimum=1)
PROJECT = field("string", "工程 ID")
EDIT = {
    "type": "object",
    "additionalProperties": False,
    "properties": {"id": STR, "set": field("object", "要修改的镜头字段值")},
    "required": ["id", "set"],
}
SPECS = {
    "capabilities": ("本机可用的渲染工具、编导和配额", {}, []),
    "list_projects": ("已授权的工程清单", {}, []),
    "create_project": (
        "从内置模板建立新工程",
        {"name": STR, "template": field("string", enum=["product", "walk", "music", "blank"])},
        ["name"],
    ),
    "create_views": (
        "复制主体到新的四向参考项目，原项目不变。使用 produce 的 boards 模式拍摄",
        {
            "project": PROJECT,
            "revision": REV,
            "order": field("string", enum=["tripo", "hunyuan"]),
            "size": field("integer", "正方形边长，须为偶数", minimum=256, maximum=4096),
        },
        ["project", "revision"],
    ),
    "read_project": ("读取镜头表、版本和锁定项", {"project": PROJECT}, ["project"]),
    "validate_project": ("检查镜头表和资源缺失", {"project": PROJECT}, ["project"]),
    "propose": (
        "预览差异。传 changes 或中文指令，或同时传 match_from、targets、groups 复用镜头参数，不会提交",
        {
            "project": PROJECT,
            "revision": REV,
            "match_from": field("string", "来源镜头 ID，复用时必填"),
            "targets": field("array", "目标镜头 ID，保留时长", items=STR, minItems=1, maxItems=119),
            "groups": field(
                "array",
                "要复用的参数组",
                items=field("string", enum=list(MATCH_GROUPS)),
                minItems=1,
                maxItems=4,
            ),
            "changes": field("array", items=EDIT, minItems=1, maxItems=120),
            "instruction": STR,
        },
        ["project", "revision"],
    ),
    "apply_proposal": (
        "确认并将差异保存为新修订，过期提议会被拒绝",
        {"project": PROJECT, "revision": REV, "proposal": STR, "approved": field("boolean", "已获用户确认")},
        ["project", "revision", "proposal", "approved"],
    ),
    "produce": (
        "异步执行本地试拍、渲染或导出工程。不会调用云服务",
        {
            "project": PROJECT,
            "revision": REV,
            "shots": field("array", items=STR),
            "mode": field("string", enum=["frame", "boards", "movie", "scene"]),
            "quality": field("string", enum=["draft", "preview", "final", "master"]),
            "frame": field("integer", minimum=0),
            "start": field("integer", "单镜 movie 起始帧", minimum=0, maximum=14399),
            "end": field("integer", "不含的结束帧，0 到镜尾", minimum=0, maximum=14400),
            "controls": field("boolean"),
        },
        ["project", "revision"],
    ),
    "status": ("查询本地任务、质检和文件位置", {"job": STR}, ["job"]),
    "cancel": ("取消本地任务，保留完成帧", {"job": STR}, ["job"]),
    "resume": ("恢复中断的同一版本本地任务", {"job": STR}, ["job"]),
    "export_project": (
        "nfilm 完整备份，active 仅当前剪辑所需素材，json 镜头表，srt 落版字幕",
        {
            "project": PROJECT,
            "revision": REV,
            "format": field("string", enum=list(DELIVERIES)),
            "approved": field("boolean"),
        },
        ["project", "revision", "approved"],
    ),
}
WRITE = {"create_project", "create_views", "apply_proposal", "export_project"}


def schema(name):
    _, props, needed = SPECS[name]
    return dict(type="object", properties=props, required=needed, additionalProperties=False)


def result_summary(result, home):
    info = {
        k: result[k] for k in ("job", "state", "rendered", "reused", "seconds", "mode", "qc") if k in result
    }
    info["files"] = []
    out = Path(result["folder"])
    for path in sorted(out.rglob("*")):
        if path.is_file() and path.suffix.lower() in (".blend", ".jpg", ".mp4", ".png", ".exr", ".glb"):
            info["files"].append(str(path.relative_to(home.directory("exports"))))
        if len(info["files"]) >= 128:
            info["truncated"] = True
            break
    return info


def job_path(home, jid):
    from .common import inside

    return inside(home.folder("jobs"), key(jid))


def job_status(folder):
    """Distinguish a long render from an abandoned worker after client or OS failure."""
    path = folder / "status.json"
    current = read_json(path)
    if current["state"] not in ("running", "queued") or time.time() - current["updated"] <= 20:
        return current
    try:
        with lock(folder / "worker.lock", timeout=0):
            latest = read_json(path)
            if latest["state"] in ("running", "queued") and time.time() - latest["updated"] > 20:
                latest.update(
                    state="interrupted", error="渲染进程已退出，可以用 resume 恢复原修订", updated=time.time()
                )
                write_json(path, latest)
            return latest
    except FilmError:
        # A worker that owns the lock may still be compiling shaders or encoding.
        return current


def worker(home, jid):
    from .production import render_movie

    folder = job_path(home, jid)
    params = read_json(folder / "request.json")
    status = folder / "status.json"

    def update(data):
        write_json(status, {"job": jid, "updated": time.time(), **data})

    def check():
        if (folder / "cancel").exists():
            raise Cancelled("用户中断")

    def progress(e):
        update(dict(state="running", progress={k: v for k, v in e.items() if k != "image"}))

    with lock(folder / "worker.lock", timeout=0.1):
        if read_json(status)["state"] != "queued":
            return
        try:
            check()
            update(dict(state="running"))
            p = ProjectStore(home).load(params.pop("project"), params.pop("revision"))
            res = render_movie(
                home,
                p,
                progress=progress,
                check=check,
                web=(BASE / "studio" / "index.html").is_file() and params["mode"] == "movie",
                **params,
            )
            update(dict(state="done", result=result_summary(res, home)))
        except Cancelled:
            update(dict(state="cancelled"))
        except Exception as e:
            update(dict(state="failed", error=safe_error(e)))


class Tools:
    def __init__(self, home, write=False, full=False, only=None):
        self.home = home
        self.projects = ProjectStore(home)
        self.write = write
        self.full = full
        self.only = only

    def allowed(self, pid):
        require(not self.only or pid == self.only, "此工程超出授权范围")
        return key(pid)

    def exposed(self):
        return {
            n: v
            for n, v in SPECS.items()
            if (self.write or n not in WRITE)
            and (n not in ("create_project", "create_views") or not self.only)
        }

    def list_tools(self):
        return [dict(name=k, description=v[0], inputSchema=schema(k)) for k, v in self.exposed().items()]

    def call(self, name, params):
        require(name in self.exposed(), "工具不可用或没有写入权限")
        _, fields, required = SPECS[name]
        require(
            isinstance(params, dict) and set(required) <= set(params) <= set(fields),
            "参数不完整或包含多余字段",
        )
        for k, v in params.items():
            rule = fields[k]
            allowed = {"integer": int, "string": str, "array": list, "boolean": bool}
            require(
                type(v) is allowed[rule["type"]] and ("enum" not in rule or v in rule["enum"]),
                f"参数 {k} 类型有误",
            )
        h = self.home
        if name == "capabilities":
            return dict(
                version=__version__,
                available={k: bool(h.tool(k, False)) for k in ("blender", "ffmpeg", "ffprobe", "llama")},
                write=self.write,
                full_render=self.full,
                mode="local",
                max_frames=h.config.get("agent_max_frames", 720),
                fields={k: sorted(v) for k, v in GROUPS.items()},
                export_base=str(h.directory("exports")),
            )
        if name == "list_projects":
            return {"projects": [v for v in self.projects.list() if not self.only or v["id"] == self.only]}
        if name == "create_project":
            return self.projects.save(template(params.get("template", "product"), name=params["name"]))
        if name == "create_views":
            source = self.projects.load(self.allowed(params["project"]))
            require(source["revision"] == params["revision"], "项目版本已变化，请重新读取")
            return self.projects.save(
                four_views(source, params.get("order", "tripo"), params.get("size", 1024))
            )
        if name in ("cancel", "status", "resume"):
            folder = job_path(h, params["job"])
            req = read_json(folder / "request.json")
            self.allowed(req["project"])
            status = job_status(folder)
            if name == "status":
                return status
            if name == "cancel":
                if status["state"] in ("queued", "running"):
                    (folder / "cancel").touch()
                    return {"state": "cancelling", "job": params["job"]}
                return status
            require(status["state"] != "done", "任务已经完成")
            require(status["state"] not in ("queued", "running"), "任务仍在执行")
            with lock(folder / "resume.lock"):
                link = folder / "resumed.json"
                if link.exists():
                    follow = job_path(h, read_json(link)["job"])
                    child = read_json(follow / "request.json")
                    require(
                        req["project"] == child["project"] and req["revision"] == child["revision"],
                        "恢复记录有误",
                    )
                    return job_status(follow)
                p = self.projects.load(req["project"], req["revision"])
                return self.produce(p, req, resume_link=link)
        pid = self.allowed(params["project"])
        p = self.projects.load(pid)
        if "revision" in params:
            require(p["revision"] == params["revision"], "提议版本已过期，请重新读取工程")
        if name == "read_project":
            return {k: v for k, v in p.items() if k not in ("takes",)}
        if name == "validate_project":
            return dict(valid=True, missing=Catalog(h).missing(p), frames=total(p), revision=p["revision"])
        if name == "propose":
            match = {"match_from", "targets", "groups"}
            if match.intersection(params):
                require(
                    match <= set(params) and not {"changes", "instruction"}.intersection(params),
                    "复用镜头需要来源、目标和参数组，不可同时传其他修改方式",
                )
                params = dict(
                    params,
                    changes=match_changes(p, params["match_from"], params["targets"], params["groups"]),
                )
            changes = params.get("changes")
            if not changes:
                changes = suggest(h, p, params.get("instruction", ""))["changes"]
            _, diff = patch_sheet(p, changes, p["revision"], save_take=False)
            tid = uid()
            write_json(
                self.projects.path(pid) / "proposals" / (tid + ".json"),
                dict(revision=p["revision"], changes=changes),
            )
            return dict(project=pid, revision=p["revision"], proposal=tid, changes=changes, diff=diff)
        if name == "apply_proposal":
            require(params["approved"] is True, "需要明确批准")
            rec = read_json(self.projects.path(pid) / "proposals" / (key(params["proposal"]) + ".json"))
            q, diff = patch_sheet(p, rec["changes"], rec["revision"], name="Agent 修改前")
            require(diff, "提议未产生差异")
            saved = self.projects.save(q)
            return dict(revision=saved["revision"], diff=diff)
        if name == "export_project":
            require(params["approved"] is True, "导出素材前请明确确认")
            root = h.directory("exports")
            dest = export_file(h, p, root / pid, uid(), params.get("format", "nfilm"))
            return dict(file=str(dest.relative_to(root)))
        if name == "produce":
            data = {**params, "ids": params.get("shots", []) or None}
            data.pop("shots", None)
            return self.produce(p, data)
        raise FilmError("未知操作")

    def produce(self, p, data, resume_link=None):
        mode = data.get("mode", "boards")
        quality = data.get("quality", "draft")
        if not self.full:
            require(
                mode in ("boards", "frame") and quality in ("preview", "draft"), "完整渲染需启用 --render"
            )
        chosen = data.get("ids") or [v["id"] for v in p["shots"]]
        require(all(type(s) is str for s in chosen), "请用镜头 ID 字符串指定镜头")
        require(len(chosen) == len(set(chosen)), "重复镜头")
        start, end = data.get("section") or (data.get("start", 0), data.get("end", 0))
        section = section_for(p, chosen, mode, start, end)
        lengths = [shot(p, sid)["frames"] for sid in chosen]
        if mode == "frame":
            require(0 <= data.get("frame", 0) < min(lengths), "帧号不属于所选镜头")
        frames = (
            section[1] - section[0]
            if section
            else sum(n if mode == "movie" else min(n, 3) if mode == "boards" else 1 for n in lengths)
        )
        require(frames <= self.home.config.get("agent_max_frames", 720), "超过本机 Agent 帧数限制")
        require(self.home.tool("blender", False), "找不到渲染器")
        req = dict(
            project=p["id"],
            revision=p["revision"],
            mode=mode,
            ids=chosen,
            quality=quality,
            controls=data.get("controls", False),
            frame=data.get("frame", 0),
        )
        if section:
            req["section"] = section
        jid = uid()
        folder = job_path(self.home, jid)
        write_json(folder / "request.json", req)
        status = dict(job=jid, state="queued", updated=time.time(), frame_budget=frames)
        write_json(folder / "status.json", status)
        if resume_link is not None:
            write_json(resume_link, {"job": jid})
        cmd = [
            sys.executable,
            "-B",
            "-X",
            "utf8",
            str(BASE / "agent.py"),
            "--home",
            str(self.home.root),
            "worker",
            jid,
        ]
        try:
            subprocess.Popen(
                cmd,
                creationflags=NO_WINDOW,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                env=subprocess_env(),
                cwd=BASE,
            )
        except OSError as e:
            status.update(state="failed", error=safe_error(e), updated=time.time())
            write_json(folder / "status.json", status)
            raise
        return status


def rpc(tools, msg):
    method = msg.get("method")
    if "id" not in msg:
        return None
    response = {"jsonrpc": "2.0", "id": msg["id"]}
    params = msg.get("params", {})
    if method == "initialize":
        ver = params.get("protocolVersion")
        supported = ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25")
        response["result"] = {
            "protocolVersion": ver if ver in supported else supported[-1],
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "nano-code2video-t8", "version": __version__},
            "instructions": "本地分镜工具。先读取工程和版本，propose 后向用户展示 diff。确认后才可应用。",
        }
    elif method == "ping":
        response["result"] = {}
    elif method == "tools/list":
        response["result"] = {"tools": tools.list_tools()}
    elif method == "tools/call":
        try:
            data = tools.call(params.get("name"), params.get("arguments", {}))
            response["result"] = {
                "content": [dict(type="text", text=json.dumps(data, ensure_ascii=False))],
                "structuredContent": data,
                "isError": False,
            }
        except Exception as exc:
            response["result"] = {"content": [dict(type="text", text=safe_error(exc))], "isError": True}
    else:
        response["error"] = {"code": -32601, "message": "Method not found"}
    return response


def main(argv=None):
    parser = argparse.ArgumentParser(description="Nano-Code2video T8 · 本地镜头工具")
    parser.add_argument("--home", help="本端工程资料库")
    parser.add_argument("--write", action="store_true", help="允许创建工程和确认后应用提议")
    parser.add_argument("--render", action="store_true", help="允许完整渲染")
    parser.add_argument("--project", help="仅授权指定工程 ID")
    parser.add_argument("operation", choices=["mcp", "tools", "config", "worker", *SPECS])
    parser.add_argument("args", nargs="?", default="{}", help="JSON 参数、@本地文件 或 - 从 stdin 读取")
    opts = parser.parse_args(argv)
    node = (BASE / "nodes_t8.py").is_file() and not (BASE / "start.py").is_file()
    root = opts.home or ((os.environ.get("NANOFILM_NODE_HOME") or BASE / "Library") if node else None)
    home = Home(root)
    tools = Tools(home, opts.write, opts.render, opts.project)

    def output(obj):
        sys.stdout.buffer.write((json.dumps(obj, ensure_ascii=False, allow_nan=False) + "\n").encode())
        sys.stdout.buffer.flush()

    if opts.operation == "mcp":
        for line in sys.stdin.buffer:
            try:
                require(len(line) < 8 << 20, "request too large")
                result = rpc(tools, json.loads(line))
                if result is not None:
                    output(result)
            except Exception:
                output(
                    {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Invalid request"}}
                )
        return
    if opts.operation == "worker":
        return worker(home, opts.args)
    if opts.operation == "tools":
        return output(tools.list_tools())
    if opts.operation == "config":
        from .clients import launch_config

        examples = launch_config(home, opts.write, opts.render, opts.project)
        if opts.args in examples:
            sys.stdout.buffer.write((examples[opts.args] + "\n").encode())
            return
        return output(examples)
    try:
        args = (
            read_json(opts.args[1:])
            if opts.args.startswith("@")
            else (json.load(sys.stdin.buffer) if opts.args == "-" else json.loads(opts.args))
        )
        output(tools.call(opts.operation, args))
    except Exception as e:
        output(dict(error=safe_error(e)))
        raise SystemExit(1)
