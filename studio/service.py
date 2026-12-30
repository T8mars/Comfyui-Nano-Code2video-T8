"""Desktop use cases. The window and all native dialogs stay on the Qt thread."""

from __future__ import annotations
from copy import copy, deepcopy
import hashlib
from contextlib import ExitStack
import json
from pathlib import Path
import threading

from . import VERSION, motion, updates
from .jobs import check_record, check_report, output_stamp, previous_results, reusable_result
from nano_film import audio, media, director
from nano_film.common import (
    Home,
    uid,
    key,
    read_json,
    write_json,
    clean_text,
    safe_error,
    inside,
    FilmError,
    Cancelled,
    digest,
    numeric,
    lock,
)
from nano_film.project import (
    ProjectStore,
    PALETTES,
    GROUPS,
    stamp,
    template,
    validate,
    total,
    shot,
    protect,
    patch_sheet,
    retime,
    conform_fps,
    require,
    enum,
    camera_values,
    camera_key,
    four_views,
)
from nano_film.assets import Catalog, glb_info
from nano_film.editing import active_copy, export_file, title_cues, match_changes
from nano_film.production import render_movie, resize, validate_request
from nano_film.cloud import Cloud, Chat, DEFAULT_CHAT, MODELS, get_key, set_key, validate_key

HERE = Path(__file__).resolve().parent
CONFIG_FIELDS = {
    "models",
    "assets",
    "exports",
    "cache",
    "device",
    "engine",
    "font",
    "llm_url",
    "llm_model",
    "local_gguf",
    "cloud_enabled",
    "cloud_budget",
    "cloud_total",
    "agent_max_frames",
    "blender",
    "llama",
    "ffmpeg",
    "ffprobe",
}


def validate_report_shot(shot):
    """Reject broken ranges before the viewer indexes or unpacks them."""
    key(shot["id"])
    frames = shot["frames"]
    require(isinstance(frames, list) and len(frames) == 2, "镜头帧区间损坏")
    first, end = frames
    length = shot.get("length", end)
    require(all(type(i) is int for i in (first, end, length)) and 0 <= first < end <= length,
            "镜头帧区间损坏")
    for field in ("stills", "passes"):
        previous = first - 1
        for image in shot[field]:
            index = image.get("frame", image.get("index"))
            require(type(index) is int and previous < index < end, "镜头图片帧号损坏")
            previous = index
    require(isinstance(shot["engine"], dict), "渲染引擎信息损坏")
    warnings = shot["warnings"]
    require(isinstance(warnings, dict) and isinstance(warnings.get("first", []), list)
            and all(isinstance(item, dict) for item in warnings.get("first", [])), "镜头检查信息损坏")


def compact_report(r):
    """Keep a few stills in the UI even for 4K image sequences."""
    out = {k: v for k, v in r.items() if k != "shots"}
    out["shots"] = []
    for s in r["shots"]:
        item = {
            k: s[k]
            for k in (
                "id",
                "frames",
                "length",
                "source",
                "proxy",
                "blend",
                "clip",
                "elapsed",
                "rendered",
                "reused",
                "controls_rendered",
                "controls_reused",
            )
            if k in s
        }
        item["warnings"] = s.get("meta", {}).get("warnings", {})
        item["engine"] = s.get("meta", {}).get("engine", {})
        for k in ("stills", "passes"):
            xs = s.get(k, [])
            item[k] = [xs[i] for i in sorted({0, len(xs) // 2, len(xs) - 1})] if xs else []
        out["shots"].append(item)
    return out


def compatible_report(p):
    fields = template()
    # The editor preserves unrecognised metadata; it cannot execute project content.
    unknown = [k for k in p if k not in fields]
    unknown.extend("scene." + k for k in p["scene"] if k not in fields["scene"] and k != "glb_floor_percent")
    unknown.extend(
        s["id"] + "." + k
        for s in p["shots"]
        for k in s
        if k not in fields["shots"][0] and k not in ("curve_end", "source_in", "source_out")
    )
    return unknown[:100]


class Studio:
    def __init__(self, home=None):
        self.home = home or Home()
        self.db = ProjectStore(self.home)
        self.cat = Catalog(self.home)
        self.cloud = Cloud(self.home)
        self.pickers = {}
        self._jobs = {}
        self._leases = {}
        self._mut = threading.Lock()
        self._admission = threading.Lock()

    def allow(self, path):
        """Issue a per-session handle for a native picker selection."""
        ticket = uid()
        self.pickers[ticket] = str(Path(path).resolve())
        return dict(ticket=ticket, path=self.pickers[ticket], name=Path(path).name)

    def choice(self, ticket):
        require(ticket in self.pickers, "文件选择已过期，请重新选择")
        return Path(self.pickers[ticket])

    def config(self):
        home = self.home
        conf = {k: v for k, v in home.config.items() if k in CONFIG_FIELDS}
        flags = {}
        for k in ("zzai", "compatible"):
            try:
                flags[k] = bool(get_key(home, k))
            except FilmError:
                flags[k] = False
        return dict(
            values=conf,
            keys=flags,
            base=str(home.base),
            home=str(home.root),
            warning=home.config_issue,
            model_link=bool(home.config.get("local_gguf_id")),
            snapshot=digest({k: v for k, v in home.config.items() if k != "last_project"}),
            tools={k: home.tool(k, False) for k in ("blender", "ffmpeg", "ffprobe", "llama")},
            paths={k: str(home.directory(k)) for k in ("exports", "cache")},
            roots={k: list(map(str, home.roots(k))) for k in ("assets", "models")},
        )

    def model_preview(self, roots, check):
        # Inspect tentative model folders without changing the live search path.
        self.home._check_settings({"models": roots})
        allowed = set(self.home.config.get("models", ())) | set(self.pickers.values())
        require(all(r in allowed for r in roots), "请用浏览按钮指定模型目录")
        home = copy(self.home)
        home.config = dict(home.config, models=roots)
        rows = list(Catalog(home).scan(check=check))
        return dict(items=rows, missing=[r for r in roots if not Path(r).is_dir()])

    @staticmethod
    def model_identity(path, check):
        fingerprint = hashlib.sha256()
        before = path.stat()
        with path.open("rb") as stream:
            while block := stream.read(4 << 20):
                check()
                fingerprint.update(block)
        after = path.stat()
        require(
            (before.st_size, before.st_mtime_ns) == (after.st_size, after.st_mtime_ns),
            "模型正在写入，请等文件准备好再试",
        )
        return f"{after.st_size}:{fingerprint.hexdigest()}"

    def configure(self, d, check=lambda: None):
        conf = dict(d["values"])
        require(set(conf) <= CONFIG_FIELDS, "未知设置")
        for k in ("blender", "ffmpeg", "ffprobe", "llama", "font", "cache", "exports"):
            if not conf.get(k):
                continue
            p = Path(conf[k])
            require(p.is_absolute(), "请选择完整路径")
            if k in ("exports", "cache"):
                require(p.is_dir(), "请选择存在的目录")
            elif k == "font":
                require(p.is_file() and p.suffix.lower() in (".ttf", ".ttc", ".otf"), "请选择字体")
            else:
                require(p.is_file() and p.suffix.lower() == ".exe", "请选择本机工具程序")
            require(
                str(p) in self.pickers.values() or self.home.config.get(k) == str(p),
                "请通过浏览按钮选择本机文件",
            )
        for k, v in d.get("credentials", {}).items():
            validate_key(v, k)
        chosen = conf.get("local_gguf", self.home.config.get("local_gguf", ""))
        old_path = self.home.config.get("local_gguf", "")
        if old_path and chosen == old_path and "models" in conf and conf["models"] != self.home.config.get("models", []):
            self.home._check_settings({"models": conf["models"]})
            candidate = copy(self.home)
            candidate.config = dict(self.home.config, models=conf["models"])
            selected = Path(chosen)
            if any(selected.is_relative_to(root) for root in self.home.roots("models")):
                require(
                    any(selected.is_relative_to(root) for root in candidate.roots("models")),
                    "已移除固定 GGUF 所在目录，请重新选择文件、添加目录或改为自动查找后再保存",
                )
        if chosen and (chosen != self.home.config.get("local_gguf") or d.get("pin_model")):
            rows = self.model_preview(conf.get("models", self.home.config.get("models", [])), check)["items"]
            require(
                any(x["path"] == chosen and x["compatible"] for x in rows),
                "所选文件不可用，请重新选择 GGUF 或切换自动查找",
            )
            conf["local_gguf_id"] = self.model_identity(Path(chosen), check)
        check()
        self.home.settings(conf, expected=d.get("snapshot"))
        for k, v in d.get("credentials", {}).items():
            set_key(self.home, v, k)
        self.cloud = Cloud(self.home)
        return self.config()

    def local_path(self, base, manifest, value):
        """Rebase old absolute paths only when the stored entry belongs to this export."""
        original = Path(manifest["folder"])
        relative = Path(value).relative_to(original)
        return inside(base, relative)

    def report(self, folder, pid):
        r = read_json(folder / "render.local.json", limit=64 << 20)
        require(r["project"] == pid and key(r["job"]) == folder.name, "批次与项目不符")
        check_report(r)
        out = compact_report(r)
        out.update(folder=str(folder), needs_proxy=False, missing_files=[])

        def export_path(item, k):
            if not item.get(k):
                return
            expected = self.local_path(folder, r, item[k])
            if expected.is_file():
                item[k] = str(expected)
            else:
                if len(out["missing_files"]) < 12:
                    out["missing_files"].append(expected.relative_to(folder).as_posix())
                item.pop(k, None)

        def proxy(item, source):
            export_path(item, source)
            if not item.get(source):
                item.pop("proxy", None)
                return
            path = item.get("proxy")
            if path:
                current = inside(self.home.directory("cache"), "proxies", Path(path).name)
                if current.suffix == ".webm" and current.is_file() and current.stat().st_size:
                    item["proxy"] = str(current)
                    return
            item.pop("proxy", None)
            out["needs_proxy"] = True

        export_path(out, "board")
        proxy(out, "video")
        for s in out["shots"]:
            validate_report_shot(s)
            proxy(s, "clip")
            export_path(s, "blend")
            for entry in s["passes"]:
                for k in ("depth", "normal", "mask", "motion", "raw"):
                    export_path(entry, k)
            for entry in s["stills"]:
                export_path(entry, "path")
            s["stills"] = [entry for entry in s["stills"] if entry.get("path")]
        json.dumps(out, allow_nan=False)
        return out

    def restore_preview(self, pid, job, check):
        folder = inside(self.home.directory("exports"), key(pid), key(job))
        with lock(folder / ".preview.lock", timeout=3600, check=check):
            path = folder / "render.local.json"
            report = read_json(path, limit=64 << 20)
            require(
                report["project"] == pid
                and report["job"] == job
                and report["state"] == "done"
                and report["mode"] == "movie",
                "请使用已完成的影片批次",
            )
            tasks = [(report, "video")] + [(s, "clip") for s in report["shots"]]
            rebuilt = 0
            for item, name in tasks:
                check()
                if not item.get(name):
                    continue
                source = self.local_path(folder, report, item[name])
                if source.is_file() and source.suffix.lower() == ".mp4":
                    item["proxy"] = media.proxy(self.home, source, check)
                    rebuilt += 1
                else:
                    item.pop("proxy", None)
            require(rebuilt, "找不到原始 MP4，请先恢复已导出的文件")
            write_json(path, report)
            return self.report(folder, pid)

    def reports(self, pid):
        base = inside(self.home.directory("exports"), key(pid))
        out = []
        manifests = []
        for path in base.glob("*/render.local.json"):
            try:
                manifests.append((path.stat().st_mtime_ns, path))
            except OSError:
                continue
        for _, path in sorted(manifests, reverse=True):
            try:
                out.append(self.report(inside(base, path.parent.name), pid))
            except (ValueError, OSError, KeyError, TypeError, AttributeError, RecursionError):
                continue
            if len(out) >= 40:
                break
        return out

    def activate(self, p):
        if self.home.config.get("last_project") != p["id"]:
            self.home.settings({"last_project": p["id"]})
        return dict(
            project=p,
            reports=self.reports(p["id"]),
            projects=self.db.list(),
            unknown=compatible_report(p),
            missing=self.cat.missing(p),
        )

    def boot(self):
        projects = self.db.list()
        if not projects:
            p = self.db.save(template())
        else:
            pid = self.home.config.get("last_project")
            p = self.db.load(pid if pid in [x["id"] for x in projects] else projects[0]["id"])
        active = self.activate(p)
        return dict(
            **active,
            version=VERSION,
            updates=updates.status(self.home.base),
            config=self.config(),
            palette=PALETTES,
            recoverable=self.db.recoverable(active["projects"]),
            groups={k: list(v) for k, v in GROUPS.items()},
            models=MODELS,
            default_chat=DEFAULT_CHAT,
            presets={k: template(k) for k in ("product", "music", "walk", "blank")},
            practice=(self.home.base / "sample/AURA.nfilm").is_file(),
            alternate=read_json(HERE / "media/S02b.json", {}),
            movies=[k for k in ("music", "walk", "blank") if (HERE / "media" / (k + ".webm")).is_file()],
            score=read_json(HERE / "media/score.json"),
        )

    def project(self, d):
        p = self.db.load(d["project"])
        require(p["revision"] == d["revision"], "项目已更新，请从项目列表重新打开")
        return p

    def authorize(self):
        require(self.home.config.get("cloud_enabled") is True, "网络功能已关闭。需要时可从设置手动开启。")
        live = read_json(self.home.settings_path, {})
        self.home._check_settings(live)
        require(
            live.get("cloud_enabled") is True
            and all(
                self.home.config.get(k) == live.get(k)
                for k in ("llm_url", "llm_model", "cloud_budget", "cloud_total")
            ),
            "联网设置已在其他窗口更改，请重新打开设置并确认",
        )

    def material(self, p, d, *, current=False):
        if d.get("ticket"):
            return self.choice(d["ticket"])
        if d.get("asset"):
            return self.cat.resolve(p, d["asset"])
        if d.get("cloud"):
            return self.cloud_file(d["cloud"])
        if d.get("demo"):
            s = key(d["sid"])
            enum(s, ("S01", "S02", "S03"), "示例镜头")
            return (
                HERE
                / "media"
                / ("product-" + s + "-" + str(numeric(d["index"], 0, 2, "帧序号", True)) + ".webp")
            )
        path = inside(self.home.directory("exports"), p["id"], key(d["job"]))
        manifest = read_json(path / "render.local.json", limit=64 << 20)
        if current:
            require(
                manifest.get("state") == "done" and manifest.get("revision") == p["revision"],
                "请选择当前修订已完成的成果，或手动选择要发送的旧文件",
            )
        s = next((x for x in manifest["shots"] if x["id"] == d["sid"]), None)
        require(s, "镜头不在该批次")
        tag = d["tag"]
        if tag == "clip":
            result = s["clip"]
        else:
            enum(tag, ("stills", "normal", "depth", "mask", "motion"), "画面类型")
            xs = s["stills" if tag == "stills" else "passes"]
            item = next(x for x in xs if x.get("frame", x.get("index")) == d["index"])
            result = item["path" if tag == "stills" else tag]
        require(manifest["project"] == p["id"] and manifest["job"] == d["job"], "成果记录与当前项目不匹配")
        return self.local_path(path, manifest, result)

    def cloud_file(self, rid):
        r = self.cloud.cached(rid)
        require(r, "未下载或文件已改变，请按原任务号查询并下载")
        return Path(r["output"])

    def job_file(self, jid):
        return inside(self.home.folder("desktop_jobs"), key(jid) + ".json")

    def job_list(self, pid):
        base = self.home.folder("desktop_jobs")
        out = []
        paths = []
        for path in base.glob("*.json"):
            try:
                paths.append((path.stat().st_mtime_ns, path))
            except OSError:
                continue
        for _, path in sorted(paths, reverse=True):
            try:
                record = read_json(path, limit=1 << 20)
                if record["project"] != pid:
                    continue
                check_record(record, pid, path.stem)
                if record["state"] in ("running", "queued") and record["id"] not in self._jobs:
                    try:
                        with lock(path.with_suffix(".lock"), timeout=0):
                            record = read_json(path, limit=1 << 20)
                            check_record(record, pid, path.stem)
                            if record["state"] in ("running", "queued"):
                                record["state"] = "interrupted"
                    except FilmError:
                        record["external"] = True
                        check_record(record, pid, path.stem)
                json.dumps(record, allow_nan=False)
                out.append(record)
            except (ValueError, KeyError, OSError, TypeError, RecursionError):
                continue
            if len(out) >= 100:
                break
        return out

    def history(self, pid):
        base = self.db.path(pid) / "history"
        versions = []
        for entry in sorted(base.glob("v*.json"), reverse=True)[:200]:
            try:
                p = read_json(entry)
                require(p["id"] == pid and p["revision"] == int(entry.stem[1:]), "修订文件不匹配")
                versions.append(
                    {k: p[k] for k in ("revision", "name", "updated")}
                    | dict(frames=total(p), shots=len(p["shots"]))
                )
            except (OSError, ValueError, TypeError, KeyError, RecursionError):
                continue
        return versions

    def agent_config(self, d):
        from nano_film.clients import launch_config

        return launch_config(
            self.home, d.get("write"), d.get("render"), d["project"] if d.get("restrict") else ""
        )

    def operate(self, action, d, check=lambda: None, progress=lambda e: None):
        check()
        if action == "boot":
            return self.boot()
        if action == "studioUpdate":
            return updates.request(self.home.base, d["command"], check)
        if action == "projects":
            return self.db.list()
        if action == "recoverable":
            return self.db.recoverable()
        if action == "recover":
            return self.activate(self.db.recover_copy(d["project"], d["revision"]))
        if action == "open":
            return self.activate(self.db.load(d["project"]))
        if action == "new":
            p = template(
                d["kind"],
                name=d.get("name") or None,
                width=d.get("width", 1280),
                height=d.get("height", 720),
                fps=d.get("fps", 24),
            )
            return self.activate(self.db.save(p))
        if action == "save":
            return self.db.save(d["data"])
        if action in ("validateDraft", "retimeDraft", "forkDraft"):
            draft = validate(deepcopy(d["data"]))
            require(draft["id"] == d["project"] and draft["revision"] == d["revision"], "草稿与项目不符")
            if action == "retimeDraft":
                retime(shot(draft, d["sid"]), d["frames"], d["method"], comments=draft["comments"])
                validate(draft)
            protect(self.db.load(draft["id"], draft["revision"]), draft)
            if action != "forkDraft":
                return draft
            draft.update(id=uid(), revision=0, name=draft["name"][:91] + " · 本机修改")
            return self.activate(self.db.save(draft))
        if action == "import":
            return self.activate(self.db.save(self.cat.unpack(self.choice(d["ticket"]))))
        if action == "practice":
            return self.activate(self.db.save(self.cat.unpack(self.home.base / "sample/AURA.nfilm")))
        if action == "history":
            return self.history(d["project"])
        if action == "restore":
            return self.activate(self.db.restore(d["project"], d["target"], d["revision"]))
        if action == "settings":
            return self.configure(d, check)
        if action == "model_preview":
            return self.model_preview(d["models"], check)
        if action == "choose_model":
            f = self.choice(d["ticket"])
            require(f.is_file() and f.suffix.lower() == ".gguf", "请选择 .gguf 文件")
            self.allow(f.parent)
            return dict(path=str(f), parent=str(f.parent))
        if action == "find_model":
            ref = self.home.config.get("local_gguf_id", "")
            require(ref, "原模型还没有指纹，请先选定文件并保存设置")
            rows = self.model_preview(d["models"], check)["items"]
            for row in rows:
                if not row["compatible"] or row["size"] != int(ref.split(":")[0]):
                    continue
                try:
                    if self.model_identity(Path(row["path"]), check) == ref:
                        return row
                except OSError:
                    continue
            raise FilmError("当前模型目录没有找到相同内容，请添加移动后的目录再试")
        if action == "index":
            items = list(self.cat.scan(d["kind"], check=check))
            if d["kind"] == "assets":
                for item in items:
                    item.update(self.allow(item["path"]))
            return items
        if action == "config":
            current = Home(self.home.root, self.home.base)
            self.home.config, self.home.config_issue = current.config, current.config_issue
            self.cloud = Cloud(self.home)
            return self.config()
        if action == "agent":
            return self.agent_config(d)
        if action == "reports":
            return self.reports(d["project"])
        if action == "report":
            folder = inside(self.home.directory("exports"), key(d["project"]), key(d["job"]))
            try:
                report = self.report(folder, d["project"])
            except (ValueError, OSError, KeyError, TypeError, AttributeError, RecursionError) as exc:
                raise FilmError("成果已移走或记录损坏，请检查成果目录") from exc
            require(report["state"] == "done", "该画幅尚未完成")
            return report
        if action == "restore_preview":
            return self.restore_preview(d["project"], d["job"], check)
        if action == "live_asset":
            # A slider save can change the revision while the mesh is loading.
            # Bind this read-only conversion to the project's asset digest instead.
            from .live_assets import preview_asset

            return preview_asset(self.cat, self.db.load(d["project"]), d, check)
        if action == "jobs":
            return self.job_list(d["project"])
        if action == "cloud_history":
            return self.cloud.history()
        if action == "cloud_ledger":
            return self.cloud.ledger(d["project"])
        if action.startswith("cloud_"):
            self.authorize()
            rid = d.get("request")
            if action == "cloud_attach":
                return self.cloud.attach(d["kind"], d["task"], rid)
            if action == "cloud_query":
                return self.cloud.query(rid, check=check)
            if action == "cloud_wait":
                return self.cloud.wait(
                    rid, check=check, progress=lambda x: progress({"stage": "cloud", "record": x})
                )
            if action == "cloud_submit":
                return self.cloud.submit(
                    rid,
                    d["cap"],
                    approved=d["approved"],
                    accept_estimate=d["approximate"],
                    quote_hash=d["hash"],
                )
        p = self.project(d)
        if action == "four_views":
            views = four_views(p, d["order"], d["size"], d["distance"], d["target"])
            return self.activate(self.db.save(views))
        if action == "copy":
            p.update(revision=0, id=uid(), name=(d.get("name") or p["name"] + " · 副本")[:100])
            return self.activate(self.db.save(p))
        if action == "handoff":
            q = active_copy(p)
            return dict(
                active=list(q["assets"]),
                titles=title_cues(p),
                revision=p["revision"],
                project=p["id"],
                missing=self.cat.missing(p),
                unknown=compatible_report(q),
            )
        if action == "match":
            changes = match_changes(p, d["source"], d["targets"], d["groups"])
            _, diff = patch_sheet(p, changes, p["revision"], save_take=False)
            return dict(
                project=p["id"], revision=p["revision"], source=d["source"], diff=diff, changes=changes
            )
        if action == "export":
            folder = self.home.directory("exports") / p["id"] / ("package-" + uid()[:8])
            stem = "project" if d["format"] == "json" else p["id"]
            return str(export_file(self.home, p, folder, stem, d["format"]))
        if action == "inspect":
            return dict(missing=self.cat.missing(p), unknown=compatible_report(p))
        if action == "proposals":
            proposals = []
            folder = self.db.path(p["id"]) / "proposals"
            for path in sorted(folder.glob("*.json"), key=lambda f: f.stat().st_mtime, reverse=True)[:100]:
                try:
                    rec = read_json(path)
                    if rec["revision"] == p["revision"]:
                        _, diffs = patch_sheet(p, rec["changes"], p["revision"], save_take=False)
                        proposals.append(
                            dict(
                                id=key(path.stem),
                                changes=rec["changes"],
                                revision=p["revision"],
                                diff=diffs,
                                created=path.stat().st_mtime,
                                provider="agent",
                            )
                        )
                except (ValueError, KeyError, OSError, TypeError, AttributeError, RecursionError):
                    continue
            return proposals
        if action == "list_chat":
            self.authorize()
            from nano_film.cloud import HTTP

            require(d["approved"] is True, "要读取模型目录，请先确认联网")
            token = get_key(self.home)
            require(token, "请先设置贞贞密钥")
            entries = HTTP(token).call("/v1/models", timeout=25).get("data", [])
            return sorted({v["id"] for v in entries if isinstance(v, dict) and isinstance(v.get("id"), str)})[
                :4000
            ]
        if action == "render_shot":
            path = inside(self.home.directory("exports"), p["id"], key(d["job"]), "source.json")
            src = validate(read_json(path))
            s = shot(src, d["sid"])
            if s["replacement"]:
                require(s["replacement"] in p["assets"], "请先从原项目导入替换视频")
            return s
        if action == "media":
            for item in d["items"]:
                self.cat.import_file(p, self.material(p, item), copy=d.get("copy", False))
            return self.db.save(p)
        if action == "asset":
            f = self.cat.resolve(p, d["id"])
            meta = p["assets"][d["id"]]
            kind = meta["kind"]
            if kind == "glb":
                return dict(info=glb_info(f), path=str(f))
            if kind == "video":
                return dict(
                    info=media.probe(self.home, f, check), path=str(f), proxy=media.proxy(self.home, f, check)
                )
            if kind == "texture":
                from PIL import Image

                with Image.open(f) as im:
                    return dict(info=dict(width=im.width, height=im.height), image=str(f), path=str(f))
            return dict(path=str(f))
        if action == "analyze":
            return audio.analyze(self.home, p, check)
        if action in ("snap", "analyze_sound"):
            q = deepcopy(p)
            if "sound" in d:
                sound = d["sound"]
                require(
                    isinstance(sound, dict) and set(sound) == {"audio", "audio_offset", "volume", "beats"},
                    "音乐参数无效",
                )
                q.update(sound)
            validate(q)
            if action == "analyze_sound":
                protect(p, q)
                analysis = audio.analyze(self.home, q, check)
                q["beats"] = analysis["beats"]
                protect(p, q)
                return dict(data=validate(q), analysis=analysis)
            q = validate(audio.snap(q, d["every"]))
            protect(p, q)
            return q
        if action == "retime":
            retime(shot(p, d["sid"]), d["frames"], d["method"], comments=p["comments"])
            return validate(p)
        if action == "conform":
            return conform_fps(p, d["fps"], d["timing"])
        if action == "camera_at":
            return camera_values(shot(p, d["sid"]), d["frame"])
        if action == "motion_preview":
            return motion.preview(shot(p, d["sid"]), d["frame"], check)
        if action == "camera_key":
            camera_key(shot(p, d["sid"]), d["frame"], d["values"])
            return validate(p)
        if action == "move":
            s = shot(p, d["sid"])
            s.update(director.move_fields(s, d["move"], d.get("angle", 55)))
            return validate(p)
        if action == "propose":
            if d["provider"] in ("zzai", "compatible"):
                self.authorize()
            if d["provider"] == "json":
                changes = json.loads(d["text"])
                q, diffs = patch_sheet(p, changes, d["revision"], save_take=False)
                return dict(diff=diffs, changes=changes, revision=p["revision"])
            return director.suggest(
                self.home,
                p,
                d["text"],
                d.get("ids"),
                d["provider"],
                d.get("model", ""),
                check,
                authorized=d.get("approved", False),
            )
        if action == "apply":
            name = "复用 " + key(d["source"]) + " 前" if d.get("source") else "编导修改前"
            q, diffs = patch_sheet(p, d["changes"], d["revision"], name)
            return self.db.save(q)
        if action == "review":
            self.authorize()
            enum(d["provider"], ("zzai", "compatible"), "审片服务")
            files = [self.material(p, x) for x in d["files"]]
            require(1 <= len(files) <= 4, "请选择 1–4 张参考画面")
            return Chat(self.home, d["provider"]).complete(
                "用中文审阅给定预演帧，逐条指出构图、遮挡、主体一致性和可操作的摄影建议。静帧无法判断的运动不要猜测。",
                clean_text(d["text"], 2000),
                d["model"],
                authorized=d["approved"],
                images=files,
            )
        if action == "cloud_estimate":
            s = shot(p, d["sid"])
            return self.cloud.estimate(
                d["kind"],
                d["model"],
                d["prompt"],
                [self.material(p, x, current=True) for x in d["files"]],
                approved=d["approved"],
                seconds=d["seconds"],
                resolution=d["resolution"],
                ratio=d["ratio"],
                project=p["id"],
                sid=s["id"],
                request_id=d["request"],
            )
        raise FilmError("未知动作")

    def enqueue(self, d):
        if d.get("retry"):
            path = self.job_file(d["retry"])
            with lock(path.with_suffix(".lock"), timeout=0):
                r = read_json(path)
                check_record(r, r["project"], d["retry"])
                require(r["id"] == d["retry"] and r["state"] != "done", "该任务已完成或记录有误")
                require(not r.get("continued"), "该任务已经续渲，请刷新队列并查看最新任务")
                opts = r["options"]
                require(
                    opts["project"] == r["project"] == d.get("project", r["project"])
                    and opts["revision"] == r["revision"],
                    "续渲任务与当前项目不匹配",
                )
                return self._queue(opts, self.db.load(opts["project"], opts["revision"]), r)
        return self._queue(d, self.project(d))

    def _queue(self, d, p, parent=None):
        require(
            set(d)
            <= {
                "project",
                "revision",
                "mode",
                "quality",
                "ids",
                "engine",
                "device",
                "samples",
                "frame",
                "controls",
                "glb",
                "keep_frames",
                "ratios",
                "section",
            },
            "任务参数有误",
        )
        ratios = d.get("ratios", ["original"])
        require(
            isinstance(ratios, list)
            and 1 <= len(ratios) <= 6
            and all(type(v) is str for v in ratios)
            and len(set(ratios)) == len(ratios),
            "请选择 1–6 种不同的画幅",
        )
        opts = {k: v for k, v in d.items() if k not in ("ratios", "project", "revision")}
        validate_request(self.home, p, **opts)
        for ratio in ratios:
            if ratio != "original":
                resize(p, ratio)
        jid = uid()
        job = {
            "id": jid,
            "state": "queued",
            "project": p["id"],
            "revision": p["revision"],
            "created": stamp(),
            "options": d,
            "results": [],
            "name": p["name"],
        }
        # File locks, fsync and replace retries must never hold up the Stop button.
        with self._admission, ExitStack() as pending:
            with self._mut:
                require(len(self._jobs) < 12, "队列已满")
            path = self.job_file(jid)
            pending.enter_context(lock(path.with_suffix(".lock"), timeout=0))
            require(not path.exists(), "任务编号冲突，请重新提交")
            if parent:
                job["resumed_from"] = parent["id"]
                job["previous"] = previous_results(parent)
                if isinstance(parent.get("stamps"), dict):
                    job["stamps"] = dict(parent["stamps"])
            write_json(path, job)
            if parent:
                try:
                    write_json(self.job_file(parent["id"]), dict(parent, continued=jid))
                except Exception:
                    # This admission has not been published. Keep the parent retryable.
                    path.unlink(missing_ok=True)
                    raise
            with self._mut:
                self._leases[jid] = pending.pop_all()
                self._jobs[jid] = threading.Event()
        return job

    def release(self, jid):
        with self._mut:
            self._jobs.pop(jid, None)
            lease = self._leases.pop(jid, None)
        if lease:
            lease.close()

    def stop(self, jid=None):
        with self._mut:
            for ident, event in self._jobs.items():
                if not jid or jid == ident:
                    event.set()

    def produce(self, job, progress):
        jid = job["id"]

        def save():
            write_json(self.job_file(jid), job)

        def check():
            if self._jobs[jid].is_set():
                raise Cancelled("已停止，完成帧保留在缓存中")

        try:
            job["state"] = "running"
            save()
            check()
            p = self.db.load(job["project"], job["revision"])
            opts = {k: v for k, v in job["options"].items() if k not in ("ratios", "project", "revision")}
            ratios = job["options"].get("ratios") or ["original"]
            # Take one settings snapshot. Editing tool paths must not change an in-flight render.
            home = Home(self.home.root, self.home.base)
            batch = dict(count=len(ratios), retained=0, rendered=0, reused=0)
            for index, ratio in enumerate(ratios):
                check()
                progress(dict(stage="ratio", ratio=ratio, index=index + 1, num_ratios=len(ratios)))
                project = resize(p, ratio)
                expected = job.get("stamps", {}).get(ratio)
                result = reusable_result(
                    home, project, opts, job.get("previous", {}).get(ratio), check, expected
                )
                if result is None:
                    result = render_movie(home, project, **opts, web=True, progress=progress, check=check)
                    if len(ratios) > 1:
                        job.setdefault("stamps", {})[ratio] = output_stamp(
                            result, check, glb=opts.get("glb")
                        )
                    for name in ("rendered", "reused"):
                        batch[name] += result.get(name, 0)
                else:
                    job.setdefault("retained", []).append(ratio)
                    batch["retained"] += 1
                job["results"].append(result["job"])
                save()
            job["state"] = "done"
            return dict(compact_report(result), batch=batch)
        except Cancelled as e:
            job.update(state="cancelled", error=safe_error(e))
            raise
        except Exception as e:
            job.update(state="failed", error=safe_error(e))
            raise
        finally:
            job["finished"] = stamp()
            try:
                save()
            finally:
                self.release(jid)
