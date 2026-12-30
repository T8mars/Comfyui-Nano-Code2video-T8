"""Opt-in chat and paid media. Only the backend sees API keys or signed result URLs."""

from __future__ import annotations
import contextlib
import ctypes
from http.client import IncompleteRead
from decimal import Decimal, InvalidOperation
import ipaddress
import json
import math
import mimetypes
import os
from pathlib import Path
import re
import socket
import time
from urllib import request, parse, error
import uuid

from .common import (
    FilmError,
    key,
    uid,
    clean_text,
    numeric,
    safe_error,
    digest,
    write_json,
    read_json,
    write_bytes,
    lock,
    file_sha,
    run,
)
from . import __version__
from .project import enum, require

BASE_URL = "https://api.seedance.nz"
DEFAULT_CHAT = "qwen/qwen3.8-omni-flash"
CONTRACTS = {"image": "/v1/image/generations", "video": "/v1/videos", "3d": "/v1/3d/generations"}
MODELS = {
    "image": [
        "zhenzhen-image-nb-3-lowprice",
        "zhenzhen-image-nb-3",
        "seedream-v5-flash-i2i",
        "seedream-v5-pro-i2i",
        "z-image-t2i",
    ],
    "video": [
        "seedance-2.6-standard-i2v",
        "seedance-2.6-flash-i2v",
        "seedance-2.6-standard-multi",
        "seedance-2.6-standard-t2v",
        "seedance-2.6-flash-t2v",
        "kling-v4.5-preview-i2v",
        "seedance-2.6-flash-multi",
    ],
    "3d": [
        "tripo-h-v3.5-image-to-3d",
        "tripo-h-v3.5-multiview-to-3d",
        "tripo-h-v3.5-text-to-3d",
        "hunyuan3d-v3.6-image-to-3d",
        "hunyuan3d-v3.6-text-to-3d",
    ],
}
TERMINAL = {"complete", "failed", "rejected"}
CNY = ("CNY", "¥", "RMB", "￥")


class _Blob(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("data", ctypes.c_void_p)]


def _dpapi(data, encrypt):
    require(os.name == "nt", "非 Windows 系统请用环境变量配置凭据")
    buf = ctypes.create_string_buffer(data)
    src = _Blob(len(data), ctypes.cast(buf, ctypes.c_void_p))
    dst = _Blob()
    api = ctypes.windll.crypt32
    func = api.CryptProtectData if encrypt else api.CryptUnprotectData
    if not func(ctypes.byref(src), None, None, None, None, 1, ctypes.byref(dst)):
        raise FilmError("无法读写当前 Windows 用户的凭据")
    try:
        return ctypes.string_at(dst.data, dst.size)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(dst.data))


def validate_key(value, alias):
    enum(alias, ("zzai", "compatible"), "凭据")
    require(isinstance(value, str), "密钥格式有误")
    if value:
        require(
            4 <= len(value.strip()) <= 2000 and not re.search(r"[\s\x00-\x1f]", value.strip()), "密钥格式有误"
        )


def set_key(home, value, alias="zzai"):
    validate_key(value, alias)
    path = home.folder("private") / (alias + ".dpapi")
    if value:
        write_bytes(path, _dpapi(value.strip().encode(), True))
    else:
        path.unlink(missing_ok=True)


def get_key(home, alias="zzai"):
    enum(alias, ("zzai", "compatible"), "凭据")
    path = home.folder("private") / (alias + ".dpapi")
    env = "NANOFILM_API_KEY" if alias == "zzai" else "NANOFILM_LLM_KEY"
    value = _dpapi(path.read_bytes(), False).decode() if path.is_file() else os.environ.get(env, "")
    value = value.strip()
    if alias == "zzai":
        value = re.sub(r"(?i)^api[_-]?key:\s*", "", value)
    require(not re.search(r"[\s\x00-\x1f]", value), "凭据格式有误，请只填写密钥")
    return value


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def checked_url(url, local=False):
    u = parse.urlsplit(url)
    require(not u.username and not u.password and u.hostname and "\\" not in url, "无效 URL")
    if local and u.hostname in ("localhost", "127.0.0.1", "::1"):
        require(u.scheme in ("https", "http"), "本地接口协议错误")
        return
    require(u.scheme == "https" and u.port in (443, None), "远程服务仅接受 HTTPS")
    require(u.hostname.lower() not in ("localhost", "metadata.google.internal"), "不允许内网地址")
    # Some Windows clients use a TUN proxy with synthetic DNS addresses.
    # Never follow signed redirects into loopback, private or link-local networks.
    for info in socket.getaddrinfo(u.hostname, 443, type=socket.SOCK_STREAM):
        ip = ipaddress.ip_address(info[4][0])
        require(ip.is_global and not ip.is_multicast, "拒绝非公网下载地址")


class NetworkError(FilmError):
    def __init__(self, message, code=0, task="", uncertain=False):
        super().__init__(message)
        self.code = code
        self.task = task
        self.uncertain = uncertain


class HTTP:
    def __init__(self, token, base=BASE_URL, compatible=False):
        require(base == BASE_URL or compatible, "未授权的服务地址")
        if compatible:
            checked_url(base, local=True)
            require(
                not parse.urlsplit(base).query and not parse.urlsplit(base).fragment, "服务地址请去掉查询参数"
            )
        self.token = token
        self.base = base.rstrip("/")
        self.opener = request.build_opener(NoRedirect())

    def call(self, path, payload=None, max_cost=None, blob=None, timeout=120):
        require(path.startswith("/") and not path.startswith("//"), "无效接口")
        headers = {"Accept": "application/json", "User-Agent": "Nano-Code2video-T8/" + __version__}
        if self.token:
            headers["Authorization"] = "Bearer " + self.token
        data = None
        if max_cost is not None:
            headers["X-Max-Cost"] = format(Decimal(str(max_cost)), "f")
        if payload is not None:
            data = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode()
            headers["Content-Type"] = "application/json"
        if blob is not None:
            ext, content = blob
            boundary = uuid.uuid4().hex
            mime = mimetypes.guess_type("frame." + ext)[0] or "application/octet-stream"
            data = (
                (
                    f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="asset.{ext}"\r\n'
                    f"Content-Type: {mime}\r\n\r\n"
                ).encode()
                + content
                + f"\r\n--{boundary}--\r\n".encode()
            )
            headers["Content-Type"] = "multipart/form-data; boundary=" + boundary
        req = request.Request(self.base + path, data=data, headers=headers)
        task = ""
        try:
            with self.opener.open(req, timeout=timeout) as resp:
                task = resp.headers.get("X-Task-Id", "")
                value = json.loads(resp.read(8 << 20))
                if not isinstance(value, dict):
                    raise ValueError()
                if task and not task_id(value):
                    value["task_id"] = task
                return value
        except error.HTTPError as e:
            task = e.headers.get("X-Task-Id", "")
            details = ""
            try:
                body = json.loads(e.read(8192))
                reason = body.get("error") or body
                if isinstance(reason, dict):
                    details = str(reason.get("message") or reason.get("code") or reason.get("detail") or "")
            except (ValueError, AttributeError):
                pass
            if self.token:
                details = details.replace(self.token, "[隐藏]")
            raise NetworkError(
                f"HTTP {e.code} {safe_error(details)[:300]}", e.code, task, e.code >= 500 or e.code == 408
            ) from None
        except (OSError, ValueError, TimeoutError, error.URLError, IncompleteRead) as e:
            raise NetworkError(
                "网络连接中断或返回内容不完整，请核对任务记录", task=task, uncertain=True
            ) from None

    def upload(self, path):
        p = Path(path)
        ext = p.suffix[1:].lower()
        enum(
            ext,
            ("jpg", "jpeg", "png", "webp", "mp4", "webm", "mov", "mkv", "avi", "mp3", "wav", "flac"),
            "上传文件",
        )
        require(0 < p.stat().st_size <= 50 << 20, "单文件需小于 50 MB")
        content = p.read_bytes()
        if ext == "png" or content.startswith(b"\x89PNG\r\n\x1a\n"):
            from .assets import without_png_file_stamp

            content = without_png_file_stamp(content)
        data = self.call("/v1/files/upload", blob=(ext, content), timeout=180)
        nested = data.get("data")
        url = data.get("url") or (nested.get("url") if isinstance(nested, dict) else None)
        require(isinstance(url, str) and url.startswith("https://"), "上传未返回 HTTPS 链接")
        return url


def download(url, dest, check=None, cap=1 << 30):
    dest = Path(dest)
    temp = dest.with_suffix("." + uid() + ".part")
    dest.parent.mkdir(parents=True, exist_ok=True)
    opener = request.build_opener(NoRedirect())
    try:
        for _ in range(4):
            checked_url(url)
            try:
                resp = opener.open(
                    request.Request(url, headers={"User-Agent": "Nano-Code2video-T8/" + __version__}), timeout=60
                )
            except error.HTTPError as e:
                if e.code in (301, 302, 303, 307, 308) and e.headers.get("Location"):
                    url = parse.urljoin(url, e.headers["Location"])
                    continue
                raise NetworkError(f"下载失败 HTTP {e.code}，可按原任务号重新查询", e.code) from None
            with resp, temp.open("wb") as out:
                expected = int(resp.headers.get("Content-Length", 0))
                require(expected <= cap, "下载结果过大")
                while True:
                    if check:
                        check()
                    chunk = resp.read(512 * 1024)
                    if not chunk:
                        break
                    require(out.tell() + len(chunk) <= cap, "下载结果过大")
                    out.write(chunk)
                if not out.tell() or (expected and expected != out.tell()):
                    raise NetworkError("结果下载中断，请按原任务号续查")
            os.replace(temp, dest)
            return dest
        raise FilmError("结果链接跳转过多")
    finally:
        temp.unlink(missing_ok=True)


def task_id(d):
    data = d.get("data") if isinstance(d.get("data"), dict) else {}
    return d.get("task_id") or d.get("id") or data.get("task_id") or data.get("id") or ""


class Chat:
    def __init__(self, home, provider="zzai", http=None):
        enum(provider, ("zzai", "compatible"), "对话接口")
        self.home = home
        self.provider = provider
        self.http = http

    def complete(self, system, text, model="", authorized=False, limit=1600, images=()):
        require(authorized is True, "请确认将分镜文本或所选预览图发给模型并按 Token 计费")
        remote = self.provider == "zzai"
        if self.http is None:
            token = get_key(self.home, self.provider)
            require(token or not remote, "请配置贞贞凭据")
            self.http = (
                HTTP(token)
                if remote
                else HTTP(token, self.home.config.get("llm_url") or "http://127.0.0.1:11434/v1", True)
            )
        model = model or self.home.config.get("llm_model") or (DEFAULT_CHAT if remote else "")
        require(model.strip() if isinstance(model, str) else False, "请填写兼容服务实际部署的模型 ID")
        model = model.strip()
        clean_text(model, 180, False)
        numeric(limit, 64, 4096, "最大输出 Token 数", True)
        content = text
        if images:
            import base64
            from PIL import Image
            from io import BytesIO

            require(len(images) <= 4, "一次审片最多四张预览图")
            content = [{"type": "text", "text": text}]
            for image in images:
                data = BytesIO()
                with Image.open(image) as im:
                    im.thumbnail((1152, 900))
                    im.convert("RGB").save(data, format="JPEG", quality=85)
                content.append(
                    dict(
                        type="image_url",
                        image_url={
                            "url": "data:image/jpeg;base64," + base64.b64encode(data.getvalue()).decode()
                        },
                    )
                )
        try:
            result = self.http.call(
                "/v1/chat/completions" if remote else "/chat/completions",
                dict(
                    model=model,
                    stream=False,
                    max_tokens=limit,
                    messages=[dict(role="system", content=system), dict(role="user", content=content)],
                ),
                timeout=180,
            )
        except NetworkError as exc:
            if exc.code in (429, 503):
                hint = "当前请求频率受限" if exc.code == 429 else "当前模型或账号分组暂无可用渠道"
                raise NetworkError(
                    f"HTTP {exc.code} · {hint}。请稍后重试或手动换用其他模型，未自动重发。",
                    exc.code,
                    exc.task,
                    exc.uncertain,
                ) from None
            raise
        usage = result.get("usage") if isinstance(result, dict) else None
        stats = {}
        if isinstance(usage, dict):
            for k in ("prompt_tokens", "completion_tokens", "total_tokens"):
                if type(usage.get(k)) is int and 0 <= usage[k] <= 10**10:
                    stats[k] = usage[k]
            if settled(usage) and re.fullmatch(r"[A-Za-z]{3}|[￥¥$€元]", usage["currency"].strip()):
                stats.update(amount=usage["amount"], currency=usage["currency"].strip())
        write_json(
            self.home.folder("usage") / (uid() + ".json"),
            dict(model=model, provider=self.provider, vision=bool(images), usage=stats, created=time.time()),
        )
        try:
            choice = result["choices"][0]
            if choice.get("finish_reason") == "length":
                raise FilmError("回复达到输出上限，未自动重发。请缩小镜头范围或简化要求后再试")
            answer = choice["message"]["content"]
            require(isinstance(answer, str) and answer.strip(), "模型未返回可用文本，请核对输出限制")
        except (TypeError, IndexError, KeyError, AttributeError):
            raise FilmError("模型对话响应格式有误")
        return answer, stats


def build_payload(kind, model, prompt, urls=(), seconds=4, resolution="", ratio="16:9"):
    enum(kind, MODELS, "任务")
    enum(model, MODELS[kind], "模型")
    clean_text(prompt, 5000)
    enum(ratio, ("16:9", "1:1", "9:16", "4:3", "3:4", "4:5", "3:2", "2:3", "21:9"), "比例")
    if kind == "image":
        require(prompt.strip() and len(urls) <= 14, "需要图片描述，参考图最多 14 张")
        if model == "z-image-t2i":
            require(not urls, "Z-Image 只接受文字")
            return dict(model=model, prompt=prompt)
        if model.startswith("seedream-"):
            require(1 <= len(urls) <= 10 and len(prompt.strip()) >= 5, "Seedream 需 1–10 张图和至少 5 个字")
            enum(resolution or "1K", ("1K", "1.5K", "2K") if "flash" in model else ("1K", "2K"), "分辨率")
            return dict(
                model=model,
                prompt=prompt,
                images=list(urls),
                metadata=dict(resolution=(resolution or "1K").lower(), output_format="png"),
            )
        enum(resolution or "1K", ("1K", "2K", "4K"), "分辨率")
        return dict(
            model=model, prompt=prompt, images=list(urls), resolution=resolution or "1K", aspect_ratio=ratio
        )
    if kind == "3d":
        count = len(urls)
        if model.startswith("hunyuan3d-"):
            body = dict(
                model=model,
                generate_type="Normal",
                face_count=100000,
                enable_pbr=True,
                texture_resolution="2k",
                texture_format="jpeg",
            )
            if model.endswith("-text-to-3d"):
                require(
                    not count and 1 <= len(prompt.strip()) <= 1024,
                    "混元文生 3D 需要 1 至 1024 个文字且不带图",
                )
                body["prompt"] = prompt
            else:
                require(1 <= count <= 8, "混元图生 3D 需要 1–8 张参考图，第一张为正面")
                body["images"] = list(urls)
            return body
        if model.endswith("-text-to-3d"):
            require(not count and 1 <= len(prompt.strip()) <= 1024, "文生 3D 需要 1 至 1024 个文字且不带图")
            return dict(model=model, prompt=prompt)
        require(
            (model.endswith("-image-to-3d") and count == 1) or ("-multiview-" in model and 2 <= count <= 4),
            "请选择正确数量的 3D 参考图",
        )
        return dict(
            model=model, images=list(urls), metadata={"texture": True, "pbr": True, "face_limit": 100000}
        )
    if model.startswith("kling-"):
        numeric(seconds, 4, 45, "视频时长", True)
        enum(resolution or "480p", ("480p", "1080p"), "可灵 4.5 分辨率")
        require(prompt.strip(), "请输入可灵描述")
        meta = dict(resolution=resolution or "480p", generation_type="frame")
    else:
        numeric(seconds, 4, 30, "视频时长", True)
        enum(
            resolution or "720p",
            ("480p", "720p", "1080p") if "flash" in model else ("720p", "1080p", "4k"),
            "Seedance 分辨率",
        )
        meta = dict(resolution=resolution or "720p")
    body = dict(model=model, prompt=prompt, metadata=meta, seconds=str(seconds))
    if model.endswith("-i2v"):
        require(1 <= len(urls) <= 2, "图生视频需要首帧，以及可选的尾帧")
        body["images"] = list(urls)
    elif model.endswith("-multi"):
        require(len(urls) == 1 and prompt.strip(), "参考生视频需一段预演视频与描述")
        meta["content"] = [dict(type="video_url", video_url=dict(url=urls[0]))]
    else:
        require(prompt.strip() and not urls, "文生视频只接受文本")
        meta["ratio"] = ratio
    return body


def task_key(v):
    require(
        isinstance(v, str) and re.fullmatch(r"[a-zA-Z0-9_.:-]{1,180}", v) and v not in (".", ".."),
        "无效的云任务标识",
    )
    return v


def money(value):
    """Parse settlement values without rounding or treating bool as a number."""
    if type(value) not in (int, float, str) or len(str(value)) > 40:
        return None
    try:
        amount = Decimal(str(value))
    except InvalidOperation:
        return None
    if not amount.is_finite() or amount < 0 or amount > 10**10 or amount.as_tuple().exponent < -14:
        return None
    return amount.copy_abs()


def settled(usage):
    return (
        isinstance(usage, dict)
        and money(usage.get("amount")) is not None
        and isinstance(usage.get("currency"), str)
        and bool(usage["currency"].strip())
    )


def final_usage(record):
    # Older libraries may contain provisional fees on in-progress tasks.
    return record.get("usage", {}) if record.get("state") in ("complete", "failed") else {}


def _task_groups(records):
    groups = {}
    for rec in records:
        if rec["state"] in ("quoted", "rejected"):
            continue
        ident = ("remote", rec["task"]) if rec.get("task") else ("unknown", rec["request"])
        groups.setdefault(ident, []).append(rec)
    return groups.values()


def statement(records, project=None):
    """Count a remote task once even when a second local entry was attached."""
    amount = Decimal(0)
    count = pending = other = conflicts = 0
    for group in _task_groups(records):
        if project is not None and not any(r.get("project") == project for r in group):
            continue
        charges = set()
        for rec in group:
            bill = final_usage(rec)
            if settled(bill):
                cur = bill["currency"].strip().upper()
                charges.add(("CNY" if cur in CNY else cur, money(bill["amount"])))
        if not charges:
            pending += 1
        elif len(charges) != 1:
            conflicts += 1
        else:
            cur, value = next(iter(charges))
            if cur == "CNY":
                amount += value
                count += 1
            else:
                other += 1
    return dict(cny=format(amount, "f"), count=count, pending=pending, other=other, conflicts=conflicts)


def budget_status(records, limit, skipped=0):
    """A local estimated-spend guard. Never infer a charge from a wallet balance."""
    limit = money(limit)
    require(limit is not None and limit <= 100000, "累计预估上限无效")
    billed = statement(records)
    paid = Decimal(billed["cny"])
    reserve = Decimal(0)
    unresolved = 0
    for group in _task_groups(records):
        if any(settled(final_usage(rec)) for rec in group):
            continue
        caps = [money(rec.get("cap")) for rec in group]
        held = max((n for n in caps if n and n <= 100000), default=None)
        if held is None:
            unresolved += 1
        else:
            reserve += held
    blockers = skipped + billed["other"] + billed["conflicts"] + unresolved
    remaining = max(Decimal(0), limit - paid - reserve)
    return dict(
        limit=format(limit, "f"),
        settled=billed["cny"],
        reserved=format(reserve, "f"),
        unresolved=unresolved,
        blocked=blockers,
        remaining=format(remaining, "f") if limit and not blockers else None,
    )


def unpack_status(kind, body):
    require(isinstance(body, dict), "任务响应不完整，请按原任务号重查")
    if kind == "video":
        state = body.get("status")
        meta = body.get("metadata")
        url = meta.get("url") if isinstance(meta, dict) else None
        usage = body.get("usage") or {}
        progress = body.get("progress", 0)
    else:
        data = body.get("data") or {}
        require(isinstance(data, dict), "任务响应不完整，请按原任务号重查")
        state = data.get("status")
        url = data.get("result_url")
        if not url and kind == "3d" and isinstance(data.get("data"), dict):
            content = data["data"].get("content")
            if isinstance(content, dict):
                url = content.get("file_url")
                if not url and isinstance(content.get("files"), list):
                    url = next(
                        (
                            f.get("url")
                            for f in content["files"]
                            if isinstance(f, dict) and f.get("type") == "modelUrl" and f.get("url")
                        ),
                        None,
                    )
        usage = data.get("usage") or {}
        progress = data.get("progress", 0)
    if isinstance(url, list):
        url = url[0] if url else None
    state = state.strip().lower() if isinstance(state, str) else ""
    if state in ("success", "complete", "completed", "succeeded"):
        state = "complete"
    elif state in ("failed", "failure", "error", "cancelled", "canceled"):
        state = "failed"
    elif state:
        state = "pending"
    else:
        raise FilmError("任务响应没有状态，保留任务号待查询")
    charge = {}
    if isinstance(usage, dict):
        if money(usage.get("amount")) is not None:
            charge["amount"] = usage["amount"]
        if isinstance(usage.get("currency"), str) and usage["currency"].strip():
            charge["currency"] = usage["currency"].strip()[:12]
    if isinstance(progress, str) and re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]{1,8})?%?", progress.strip()):
        progress = float(progress.strip().rstrip("%"))
    if state == "complete":
        progress = 100
    elif type(progress) not in (float, int) or not 0 <= progress <= 100:
        progress = 0
    return state, url, charge, progress


def failure_reason(body, kind):
    """Surface a useful reason without persisting the vendor's raw request or secrets."""
    data = body if kind == "video" else body.get("data", {})
    details = data.get("data") if isinstance(data.get("data"), dict) else {}
    err = data.get("error") or details.get("error") or body.get("error")
    code = err.get("code") if isinstance(err, dict) else ""
    message = (err.get("message") if isinstance(err, dict) else err) or data.get("fail_reason")
    reason = str(message or "").lower()
    if code == "provider_error" or "upstream service" in reason:
        return "上游生成服务未完成任务。请先核对结算，再决定是否更换素材或模型。"
    if code in ("content_policy_violation", "content_filter", "sensitive_content") or "moderation" in reason:
        return "素材或描述未通过服务端审核，请在平台核对提示。"
    if code in ("invalid_request_error", "invalid_parameter") or "invalid parameter" in reason:
        return "服务端未接受输入参数，请核对模型、素材规格和时长。"
    if "timeout" in reason or "timed out" in reason:
        return "服务端生成超时，请先核对原任务状态和结算。"
    return "云端生成失败，未自动重投。请凭任务号核对平台记录与结算。"


class Cloud:
    def __init__(self, home, http=None, fetch=download):
        self.home = home
        self.root = home.folder("cloud")
        self._http = http
        self.fetch = fetch
        self._bodies = {}

    @property
    def http(self):
        if self._http is None:
            token = get_key(self.home)
            require(token, "请在设置中配置贞贞密钥")
            self._http = HTTP(token)
        return self._http

    def path(self, rid):
        return self.root / (key(rid) + ".json")

    def get(self, rid):
        row = read_json(self.path(rid))
        row["usage"] = final_usage(row)
        if row.get("state") == "complete":
            row["progress"] = 100
        return row

    def history(self):
        return self.records()[0]

    def records(self):
        records = []
        skipped = 0
        for path in self.root.glob("*.json"):
            try:
                item = read_json(path, limit=1 << 20)
                require(
                    key(item["request"]) == path.stem
                    and item["kind"] in MODELS
                    and item["state"] in TERMINAL | {"quoted", "submitting", "uncertain", "pending"}
                    and type(item["created"]) in (int, float)
                    and math.isfinite(item["created"]),
                    "无效任务",
                )
                if item.get("task"):
                    task_key(item["task"])
                json.dumps(item, allow_nan=False)
                item["usage"] = final_usage(item)
                if item["state"] == "complete":
                    item["progress"] = 100
                records.append(item)
            except (ValueError, KeyError, TypeError, OSError, OverflowError, RecursionError):
                skipped += 1
        return sorted(records, key=lambda x: x["created"], reverse=True), skipped

    def ledger(self, pid):
        rows, skipped = self.records()
        return dict(
            all=statement(rows),
            project=statement(rows, pid),
            skipped=skipped,
            budget=budget_status(rows, self.home.config.get("cloud_total", 0), skipped),
            records=[dict(r, settled=settled(r.get("usage"))) for r in rows],
        )

    def save(self, record):
        with lock(self.root / ".ledger.lock", timeout=60):
            write_json(self.path(record["request"]), record)
        return record

    def _reserve(self, rec, amount, cap):
        # Publish the reservation before releasing the common lock. Never hold it
        # across a network call. A crash leaves a visible, non-retriable reservation.
        with lock(self.root / ".ledger.lock", timeout=60):
            disk = read_json(self.home.settings_path, {})
            self.home._check_settings(disk)
            if self.home.config.get("cloud_enabled") and disk.get("cloud_enabled") is not True:
                raise FilmError("另一窗口已关闭网络设置，请刷新配置")

            def stricter(name):
                return min((v[name] for v in (self.home.config, disk) if v.get(name)), default=0)

            limit = stricter("cloud_budget")
            if limit:
                require(amount <= Decimal(str(limit)), "超过本机预估上限")
                cap = min(limit, cap)
            total = stricter("cloud_total")
            if total:
                rows, skipped = self.records()
                state = budget_status(rows, total, skipped)
                require(
                    not state["blocked"],
                    "累计预估上限已开启，有无法预留金额、币种异常、损坏或冲突的记录，请先核账",
                )
                available = Decimal(state["remaining"])
                require(
                    available >= amount and available >= Decimal("0.000001"),
                    "超出本资料库累计预估上限，可用 " + state["remaining"] + " 元",
                )
                if available < Decimal(str(cap)):
                    cap = float(available)
                    if Decimal(str(cap)) > available:
                        cap = math.nextafter(cap, 0.0)
                require(Decimal(str(cap)) >= amount, "可用上限精度不足，请核对报价")
            rec.update(state="submitting", cap=cap)
            write_json(self.path(rec["request"]), rec)
            return cap

    def estimate(
        self,
        kind,
        model,
        prompt,
        files=(),
        *,
        approved=False,
        seconds=4,
        resolution="",
        ratio="16:9",
        request_id=None,
        project="",
        sid="",
    ):
        require(approved is True, "询价需确认外发文字及选定的参考文件")
        rid = key(request_id or uid())
        files = [Path(f).resolve() for f in files]
        args = (seconds, resolution, ratio)
        build_payload(kind, model, prompt, ["pending"] * len(files), *args)
        for index, f in enumerate(files):
            video = model.endswith("-multi")
            ext = f.suffix.lower()
            require(
                ext in ((".mp4", ".mov", ".mkv", ".avi") if video else (".jpg", ".jpeg", ".png", ".webp")),
                "文件类型与模型不匹配",
            )
            hunyuan = model.startswith("hunyuan3d-")
            limit = (
                10
                if hunyuan or model.endswith("lowprice") or model == "seedream-v5-pro-i2i"
                else 50
                if video
                else 20
                if kind == "3d"
                else 30
            )
            require(f.stat().st_size <= limit << 20, f"{f.name} 超过 {limit} MB")
            if hunyuan:
                from PIL import Image

                with Image.open(f) as im:
                    require(
                        im.format in (("PNG", "JPEG") if index else ("PNG", "JPEG", "WEBP")),
                        "混元正面参考图可用 JPG、PNG、WebP，其他角度只支持 JPG 或 PNG",
                    )
                    require(
                        min(im.size) >= 128 and max(im.size) <= 5000, "混元 3D 参考图每边须为 128–5000 像素"
                    )
                    im.verify()
        fingerprint = digest([kind, model, prompt, [file_sha(x) for x in files], args, project, sid])
        with lock(self.root / (rid + ".lock"), timeout=240):
            if self.path(rid).exists():
                current = self.get(rid)
                require(current["fingerprint"] == fingerprint, "请求编号已存在且内容不同，请使用新编号")
                return current
            urls = [self.http.upload(x) for x in files]
            body = build_payload(kind, model, prompt, urls, *args)
            # The documented estimate endpoint uses the compatibility route for video.
            route = "/v1/video/generations/estimate" if kind == "video" else CONTRACTS[kind] + "/estimate"
            result = self.http.call(route, body)
            quote = {
                k: result[k]
                for k in (
                    "model",
                    "amount",
                    "currency",
                    "approximate",
                    "confidence",
                    "basis",
                    "estimate_available",
                    "range",
                )
                if k in result
            }
            if quote.get("model"):
                require(quote["model"] == model, "估价模型与请求不一致")
            rec = dict(
                request=rid,
                kind=kind,
                model=model,
                state="quoted",
                quote=quote,
                usage={},
                task="",
                fingerprint=fingerprint,
                created=time.time(),
                files=len(files),
                project=project,
                sid=sid,
                payload_hash=digest(body),
            )
            self._bodies[rid] = body
            if os.name == "nt":
                write_bytes(self.root / (rid + ".dpapi"), _dpapi(json.dumps(body).encode(), True))
            return self.save(rec)

    def submit(self, rid, cap, *, approved=False, accept_estimate=False, quote_hash=None):
        require(approved is True, "付费生成需要单独确认")
        numeric(cap, 0.000001, 100000, "单次估价上限")
        with lock(self.root / (key(rid) + ".lock"), timeout=200):
            rec = self.get(rid)
            if rec["state"] != "quoted":
                return rec
            quote = rec["quote"]
            require(not quote_hash or rec["payload_hash"] == quote_hash, "估价内容已变化")
            require(
                0 <= time.time() - rec["created"] <= 3600,
                "询价已过期，请重新确认素材和价格。节点用户请更换候选编号后重新询价",
            )
            require(
                quote.get("estimate_available") is True and quote.get("currency") in CNY,
                "无法确定人民币价格，已停止提交",
            )
            amount = money(quote.get("amount"))
            require(amount is not None and amount <= 100000, "预估金额无效，已停止提交")
            require(
                quote.get("approximate") is False or accept_estimate is True,
                "当前价格为估算值，未授权浮动扣费",
            )
            require(amount <= Decimal(str(cap)), "超过单次预估上限")
            body = self._bodies.get(rid)
            if body is None and os.name == "nt":
                body = json.loads(_dpapi((self.root / (rid + ".dpapi")).read_bytes(), False))
            require(body and rec["payload_hash"] == digest(body), "询价上下文缺失，请重新询价")
            http = self.http
            cap = self._reserve(rec, amount, cap)
            try:
                data = http.call(CONTRACTS[rec["kind"]], body, max_cost=cap)
                remote = task_id(data)
                if not remote:
                    rec["state"] = "uncertain"
                else:
                    rec.update(state="pending", task=task_key(remote))
            except NetworkError as e:
                if e.task:
                    try:
                        rec.update(state="pending", task=task_key(e.task))
                    except FilmError:
                        rec.update(state="uncertain", error="返回的任务号无效，请在平台上核对")
                else:
                    rec.update(state="uncertain" if e.uncertain else "rejected", error=safe_error(e))
                self.save(rec)
                if rec["state"] == "rejected":
                    raise
            except Exception:
                rec.update(state="uncertain", error="提交响应异常，请在平台上核对任务，禁止重复提交")
            finally:
                self.save(rec)
                self._bodies.pop(rid, None)
                with contextlib.suppress(OSError):
                    (self.root / (rid + ".dpapi")).unlink(missing_ok=True)
            return rec

    def attach(self, kind, remote, request_id=None):
        enum(kind, MODELS, "任务类型")
        remote = task_key(remote)
        rid = key(request_id or "external-" + digest([kind, remote])[:24])
        with lock(self.root / (rid + ".lock")):
            if self.path(rid).exists():
                rec = self.get(rid)
                require(
                    rec["kind"] == kind
                    and (rec["task"] == remote or rec["state"] in ("uncertain", "submitting")),
                    "该请求已绑定其他任务",
                )
            else:
                rec = dict(
                    request=rid,
                    kind=kind,
                    model="",
                    usage={},
                    quote={},
                    created=time.time(),
                    task="",
                    sid="",
                    project="",
                )
            if not rec["task"]:
                rec.update(task=remote, state="pending")
            return self.save(rec)

    def cached(self, rid):
        rec = self.get(rid)
        dest = (
            self.root / "results" / (rid + "." + {"video": "mp4", "image": "png", "3d": "glb"}[rec["kind"]])
        )
        if (
            rec["state"] == "complete"
            and rec.get("output")
            and dest.is_file()
            and dest.resolve().is_relative_to((self.root / "results").resolve())
            and rec.get("sha")
            and file_sha(dest) == rec["sha"]
        ):
            rec["output"] = str(dest)
            return rec
        return None

    def query(self, rid, *, save_result=True, check=None):
        with lock(self.root / (key(rid) + ".lock"), timeout=240, check=check):
            rec = self.get(rid)
            cached = self.cached(rid) if rec.get("output") else None
            if cached and rec["output"] != cached["output"]:
                rec = self.save(cached)
            if rec.get("output") and not cached:
                for k in ("output", "sha", "geometry", "media"):
                    rec.pop(k, None)
                self.save(rec)
            if rec["state"] == "complete" and settled(rec.get("usage")) and rec.get("output"):
                return rec
            require(rec.get("task"), "还没有任务号。提交超时请核对平台记录，禁止自动重投")
            path = CONTRACTS[rec["kind"]] + "/" + task_key(rec["task"])
            result = self.http.call(path)
            state, url, charge, progress = unpack_status(rec["kind"], result)
            if rec["state"] in ("complete", "failed") and state == "pending":
                return rec
            if rec["state"] == "complete" and state != "complete":
                return rec
            if rec["state"] != state:
                rec["usage"] = {}
            rec.update(state=state, progress=progress)
            if state == "failed":
                rec["error"] = failure_reason(result, rec["kind"])
            elif state == "complete":
                rec.pop("error", None)
            if charge and state in ("complete", "failed"):
                rec["usage"] = {**rec.get("usage", {}), **charge}
            self.save(rec)
            if state == "complete" and save_result and not rec.get("output"):
                require(
                    isinstance(url, str) and url.startswith("https://"), "未找到结果文件，请按原任务号续查"
                )
                ext = {"video": "mp4", "image": "png", "3d": "glb"}[rec["kind"]]
                output = self.root / "results" / (rid + "." + ext)
                temp = output.with_name(".incoming-" + uid() + "." + ext)
                try:
                    try:
                        self.fetch(url, temp, check)
                    except (
                        socket.gaierror,
                        TimeoutError,
                        ConnectionError,
                        error.URLError,
                        IncompleteRead,
                        NetworkError,
                    ) as exc:
                        rec["error"] = "生成已完成，文件下载中断。请用原任务号继续查询和下载，不用再次生成。"
                        self.save(rec)
                        raise NetworkError(rec["error"], getattr(exc, "code", 0)) from None
                    if rec["kind"] == "image":
                        from PIL import Image

                        with Image.open(temp) as im:
                            im.verify()
                        with Image.open(temp) as im:
                            im.load()
                            if im.format != "PNG":
                                data = im.convert("RGBA" if "A" in im.getbands() else "RGB")
                            else:
                                data = None
                        if data is not None:
                            data.save(temp, "PNG")
                    elif rec["kind"] == "3d":
                        from .assets import glb_info

                        rec["geometry"] = glb_info(temp)
                    else:
                        from .media import probe

                        rec["media"] = probe(self.home, temp, check)
                        require(
                            rec["media"]["width"] > 0 and rec["media"]["duration"] > 0, "视频未通过媒体校验"
                        )
                        run(
                            [
                                self.home.tool("ffmpeg"),
                                "-nostdin",
                                "-v",
                                "error",
                                "-xerror",
                                "-i",
                                temp,
                                "-map",
                                "0:v:0",
                                "-map",
                                "0:a:0?",
                                "-f",
                                "null",
                                "-",
                            ],
                            check=check,
                            timeout=600,
                        )
                    os.replace(temp, output)
                finally:
                    temp.unlink(missing_ok=True)
                rec["output"] = str(output)
                rec["sha"] = file_sha(output)
                self.save(rec)
            return rec

    def wait(self, rid, *, seconds=1800, check=None, progress=None):
        end = time.monotonic() + seconds
        delay = 4
        while time.monotonic() < end:
            if check:
                check()
            try:
                rec = self.query(rid, check=check)
                if progress:
                    progress(rec)
                if rec["state"] in TERMINAL:
                    return rec
                delay = 4
            except NetworkError as exc:
                if exc.code not in (0, 408, 429, 500, 502, 503, 504):
                    raise
                delay = min(45, delay * 2)
            until = min(end, time.monotonic() + delay)
            while time.monotonic() < until:
                if check:
                    check()
                time.sleep(0.2)
        return self.get(rid)
