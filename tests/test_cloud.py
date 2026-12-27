"""No tests in this file connect to a paid service."""

from pathlib import Path
import os, time, json, socket
import threading
from concurrent.futures import ThreadPoolExecutor
import pytest
from PIL import Image
from nano_film.common import Home, FilmError, Cancelled, safe_error, subprocess_env
from nano_film.cloud import (
    Cloud,
    Chat,
    HTTP,
    build_payload,
    NetworkError,
    task_id,
    checked_url,
    set_key,
    get_key,
    unpack_status,
    MODELS,
)
from studio.service import Studio


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.delenv("NANOFILM_API_KEY", raising=False)
    monkeypatch.delenv("NANOFILM_LLM_KEY", raising=False)

    def offline(*a, **k):
        raise AssertionError("network request during offline tests")

    monkeypatch.setattr(socket, "create_connection", offline)
    return Home(tmp_path / "云 测试", base=tmp_path / "base")


class Stub:
    def __init__(self):
        self.posts = []
        self.files = []
        self.polls = 0
        self.raise_submission = None
        self.available = True
        self.approx = False
        self.cost = 0.1
        self.currency = "CNY"
        self.chat_reply = "OK"

    def upload(self, path):
        self.files.append(path)
        return "https://example.invalid/private?token=hidden"

    def call(self, path, payload=None, max_cost=None, **kw):
        if path.endswith("estimate"):
            return dict(
                model=payload["model"],
                amount=self.cost,
                estimate_available=self.available,
                currency=self.currency,
                approximate=self.approx,
            )
        if path.endswith("chat/completions"):
            return {
                "choices": [{"message": {"content": self.chat_reply}}],
                "usage": {
                    "prompt_tokens": 24,
                    "completion_tokens": 5,
                    "total_tokens": 29,
                    "private_field": "hidden",
                },
            }
        if payload is None:
            self.polls += 1
            return dict(
                data=dict(
                    status="success",
                    result_url="https://example.invalid/result?token=hidden",
                    usage=dict(amount=0.13, currency="CNY", private="DRY"),
                )
            )
        self.posts.append((path, max_cost))
        if self.raise_submission:
            raise self.raise_submission
        return dict(data=dict(task_id="remote-test"))


def fake_download(url, output, check):
    output.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (4, 4), (128, 10, 30)).save(output, "PNG")


def estimate(api):
    return api.estimate("image", "z-image-t2i", "一枚蓝色玻璃珠", approved=True, request_id="A")


@pytest.mark.parametrize(
    "address",
    [
        "https://u:p@example.invalid/v1",
        "https://example.invalid?auth=demo",
        "https://example.invalid#token",
        "http://example.invalid/v1",
        "file:///temp",
        "https://example.invalid:8443/v1",
        "http://localhost:bad/v1",
        "http://localhost:0/v1",
    ],
)
def test_no_credentials_in_settings(home, address):
    with pytest.raises(FilmError):
        home.settings({"llm_url": address})
    assert not home.settings_path.exists()
    home.settings({"llm_url": "http://127.0.0.1:8877/v1"})


def test_provider_prefix(home, monkeypatch):
    monkeypatch.setenv("NANOFILM_API_KEY", "apikey:mock-value")
    assert get_key(home) == "mock-value"
    monkeypatch.setenv("NANOFILM_LLM_KEY", "apikey:other")
    assert get_key(home, "compatible") == "apikey:other"


def test_default_offline(home):
    with pytest.raises(FilmError):
        Cloud(home).http
    with pytest.raises(FilmError):
        Studio(home).operate("cloud_query", {"request": "A"})
    with pytest.raises(FilmError):
        Chat(home).complete("system", "private")
    stub = Stub()
    with pytest.raises(FilmError):
        Cloud(home, stub).estimate("image", "z-image-t2i", "word")
    assert not stub.files and not stub.posts


@pytest.mark.parametrize(
    "value", [True, False, "", None, "nan", "1e9999", "1e-400", "-9", "0.10000000000001", "oops", [], {}]
)
def test_price_never_rounded_down_or_guessed(home, value):
    stub = Stub()
    stub.cost = value
    api = Cloud(home, stub)
    estimate(api)
    with pytest.raises(FilmError):
        api.submit("A", 0.1, approved=True)
    assert not stub.posts


@pytest.mark.parametrize("value", ["false", "true", 1, {}])
def test_estimate_requires_boolean(home, value):
    stub = Stub()
    stub.available = value
    api = Cloud(home, stub)
    estimate(api)
    with pytest.raises(FilmError):
        api.submit("A", 0.1, approved=True)
    assert not stub.posts


@pytest.mark.parametrize(
    "reason", [ValueError("bad"), NetworkError("Timeout", task="bad/task"), OSError("failed")]
)
def test_malformed_submission_remains_recoverable(home, reason):
    stub = Stub()
    stub.raise_submission = reason
    api = Cloud(home, stub)
    estimate(api)
    assert api.submit("A", 1, approved=True)["state"] == "uncertain"
    assert api.submit("A", 1, approved=True)["state"] == "uncertain"
    assert len(stub.posts) == 1
    assert api.attach("image", "original", "A")["task"] == "original"


@pytest.mark.parametrize("legacy", [False, True])
def test_provisional_charges_never_settle_or_fill_a_final_receipt(home, legacy):
    stub = Stub()
    api = Cloud(home, stub, fetch=fake_download)
    estimate(api)
    rec = api.submit("A", 1, approved=True)
    provisional = {"amount": "0.91", "currency": "CNY"}
    if legacy:
        api.save(dict(rec, usage=provisional))
    else:
        stub.call = lambda *a: dict(data=dict(status="running", usage=provisional))
        assert api.query("A")["state"] == "pending"
    row = api.ledger("p")
    assert row["all"]["pending"] == 1 and not row["records"][0]["settled"]
    assert not api.get("A")["usage"]
    entries = iter([{"currency": "CNY"}, {"amount": "0.08"}])
    stub.call = lambda *a: dict(
        data=dict(status="complete", result_url="https://example.invalid/x", usage=next(entries))
    )
    first = api.query("A")
    assert first["usage"] == {"currency": "CNY"} and first["output"]
    assert api.ledger("p")["all"]["pending"] == 1
    assert api.query("A")["usage"] == {"currency": "CNY", "amount": "0.08"}
    assert api.ledger("p")["all"]["cny"] == "0.08"


def test_terminal_status_does_not_regress_when_refreshing_a_bill(home):
    stub = Stub()
    api = Cloud(home, stub, fetch=fake_download)
    estimate(api)
    api.submit("A", 1, approved=True)
    responses = iter(
        [
            dict(status="failed", usage={"currency": "CNY"}),
            dict(status="processing", usage={"amount": "0.50"}),
            dict(status="failed", usage={"amount": "0"}),
        ]
    )
    stub.call = lambda *a: dict(data=next(responses))
    first = api.query("A")
    assert api.query("A") == first
    assert api.query("A")["usage"] == dict(amount="0", currency="CNY")
    assert api.ledger("p")["all"]["cny"] == "0"


def test_partial_bill_filled_without_redownloading(home):
    stub = Stub()
    api = Cloud(home, stub, fetch=fake_download)
    estimate(api)
    api.submit("A", 1, approved=True)
    bills = iter([{"currency": "CNY"}, {"amount": "0.000025"}])
    stub.call = lambda *a: dict(
        data=dict(status="complete", result_url="https://example.invalid/image", usage=next(bills))
    )
    first = api.query("A")
    assert first["output"] and api.ledger("p")["all"]["pending"] == 1
    api.fetch = lambda *a: pytest.fail("redownload")
    second = api.query("A")
    assert second["usage"] == dict(currency="CNY", amount="0.000025")
    assert api.query("A") == second
    assert api.ledger("p")["all"]["cny"] == "0.000025"


def test_local_ledger_counts_remote_once_and_discloses_skips(home):
    app = Studio(home)
    api = app.cloud
    for rid, remote, amt, cur, project in [
        ("A", "one", ".1", "CNY", "P"),
        ("B", "one", ".1", "元", ""),
        ("C", "two", ".2", "RMB", "P"),
        ("D", "three", ".03", "USD", "T"),
        ("E", "four", None, "CNY", "T"),
        ("F", "five", ".2", "CNY", "T"),
        ("G", "five", ".3", "CNY", "T"),
    ]:
        item = api.attach("image", remote, rid)
        item.update(
            usage=dict(amount=amt, currency="¥" if cur == "元" else cur), project=project, state="complete"
        )
        api.save(item)
    api.path("broken").write_text("{", encoding="utf8")
    api.path("broken2").write_text("null", encoding="utf8")
    rows = app.operate("cloud_ledger", {"project": "P"})
    assert rows["project"] == dict(cny="0.3", count=2, pending=0, other=0, conflicts=0)
    assert rows["all"] == dict(cny="0.3", count=2, pending=1, other=1, conflicts=1)
    assert len(rows["records"]) == 7 and rows["skipped"] == 2
    assert rows["records"][0]["settled"]


def test_move_library_cached_output(home, tmp_path):
    import shutil

    stub = Stub()
    api = Cloud(home, stub, fetch=fake_download)
    estimate(api)
    api.submit("A", 1, approved=True)
    first = api.query("A")
    new = Home(tmp_path / "new")
    shutil.copytree(home.folder("cloud"), new.folder("cloud"), dirs_exist_ok=True)
    cached = Cloud(new).query("A")
    assert cached["sha"] == first["sha"] and cached["output"] != first["output"]
    assert Path(cached["output"]).is_relative_to(new.root)
    assert Studio(new).cloud_file("A") == Path(cached["output"])


@pytest.mark.skipif(os.name != "nt", reason="Windows API")
def test_os_secret_and_process_isolation(home, monkeypatch):
    value = "testing-only-" + "1" * 25
    set_key(home, value)
    assert get_key(home) == value
    assert value.encode() not in (home.folder("private") / "zzai.dpapi").read_bytes()
    assert get_key(home, "compatible") == ""
    set_key(home, "")
    assert not get_key(home)
    monkeypatch.setenv("NANOFILM_API_KEY", value)
    assert get_key(home) == value
    assert "NANOFILM_API_KEY" not in subprocess_env()


@pytest.mark.parametrize(
    "mode",
    ["expired", "unavailable", "wrongcurrency", "high", "locallimit", "unauthorized", "variable", "hash"],
)
def test_fail_closed(home, mode):
    stub = Stub()
    if mode == "variable":
        stub.approx = True
    if mode == "unavailable":
        stub.available = False
    if mode == "wrongcurrency":
        stub.currency = "USD"
    if mode == "high":
        stub.cost = 12
    if mode == "locallimit":
        home.settings({"cloud_budget": 0.01})
    api = Cloud(home, stub)
    rec = estimate(api)
    if mode == "expired":
        rec["created"] -= 4000
        api.save(rec)
    with pytest.raises(FilmError):
        api.submit(
            "A",
            1,
            approved=mode != "unauthorized",
            quote_hash="wrong" if mode == "hash" else rec["payload_hash"],
        )
    assert not stub.posts


def test_retry_after_restart_and_independent_bill(home):
    stub = Stub()
    api = Cloud(home, stub, fetch=fake_download)
    rec = estimate(api)
    assert estimate(api) == rec
    assert api.submit("A", 0.2, approved=True)["state"] == "pending"
    fresh = Cloud(home, stub, fetch=fake_download)
    assert fresh.submit("A", 1, approved=True)["task"] == "remote-test"
    result = fresh.wait("A", seconds=2)
    assert result["quote"]["amount"] == 0.1 and result["usage"]["amount"] == 0.13
    assert set(result["usage"]) == {"amount", "currency"}
    assert result["state"] == "complete" and Path(result["output"]).is_file()
    assert fresh.query("A") == result and stub.polls == 1
    assert stub.posts == [("/v1/image/generations", 0.2)]
    contents = api.path("A").read_text("utf8")
    for value in ["hidden", "DRY", "玻璃珠", "https"]:
        assert value not in contents


@pytest.mark.skipif(os.name != "nt", reason="Windows API")
def test_quote_persists_private_reference_on_windows(home, tmp_path):
    stub = Stub()
    api = Cloud(home, stub)
    img = tmp_path / "参考.png"
    Image.new("RGB", (4, 4), "pink").save(img)
    data = api.estimate(
        "video", "seedance-2.6-standard-i2v", "轻推", files=[img], approved=True, request_id="cam"
    )
    assert len(stub.files) == 1
    for f in home.folder("cloud").glob("cam.*"):
        assert b"example.invalid" not in f.read_bytes()
    rec = Cloud(home, stub).submit("cam", 1, approved=True)
    assert rec["state"] == "pending" and len(stub.posts) == 1
    assert stub.posts[0][0] == "/v1/videos"


def test_concurrent_submission(home):
    stub = Stub()
    api = Cloud(home, stub)
    estimate(api)
    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(lambda _: api.submit("A", 2, approved=True), range(5)))
    assert len(stub.posts) == 1
    assert all(r["task"] == "remote-test" for r in results)


@pytest.mark.parametrize("task", ["remote-original", ""])
def test_timeout_no_duplicate(home, task):
    stub = Stub()
    stub.raise_submission = NetworkError("Timeout", task=task, uncertain=True)
    api = Cloud(home, stub, fetch=fake_download)
    estimate(api)
    r = api.submit("A", 1, approved=True)
    assert r["state"] == ("pending" if task else "uncertain")
    assert api.submit("A", 1, approved=True) == r and len(stub.posts) == 1
    if not task:
        with pytest.raises(FilmError):
            api.query("A")
        api.attach("image", "remote-recovered", "A")
    assert api.query("A")["state"] == "complete"
    assert len(stub.posts) == 1


def test_rejected_no_resubmit(home):
    stub = Stub()
    stub.raise_submission = NetworkError("No", code=400)
    api = Cloud(home, stub)
    estimate(api)
    with pytest.raises(NetworkError):
        api.submit("A", 1, approved=True)
    assert api.submit("A", 1, approved=True)["state"] == "rejected"
    assert len(stub.posts) == 1


def test_expired_result_requery(home):
    stub = Stub()

    def expired(*args):
        raise FilmError("Expired")

    api = Cloud(home, stub, fetch=expired)
    estimate(api)
    api.submit("A", 1, approved=True)
    with pytest.raises(FilmError):
        api.query("A")
    api.fetch = fake_download
    assert api.query("A")["output"].endswith(".png")
    assert len(stub.posts) == 1 and stub.polls == 2


@pytest.mark.parametrize(
    "failure", [socket.gaierror(11001, "signed-url"), ConnectionResetError("closed"), TimeoutError()]
)
def test_network_interrupted_after_settlement(home, failure):
    def offline(*args):
        raise failure

    stub = Stub()
    api = Cloud(home, stub, fetch=offline)
    estimate(api)
    api.submit("A", 1, approved=True)
    with pytest.raises(NetworkError, match="下载中断"):
        api.query("A")
    rec = api.get("A")
    assert rec["state"] == "complete" and "output" not in rec and "signed-url" not in str(rec)
    assert rec["usage"]["amount"] == 0.13 and "下载中断" in rec["error"]
    again = Cloud(home, stub, fetch=fake_download).wait("A", seconds=1)
    assert again["output"] and "error" not in again
    assert len(stub.posts) == 1 and stub.polls == 2


def test_wait_can_recover_dns_without_duplicate_submission(home, monkeypatch):
    import nano_film.cloud as vendor

    stub = Stub()

    def reconnect(url, temp, check):
        if stub.polls == 1:
            raise socket.gaierror(11001, "unavailable")
        fake_download(url, temp, check)

    api = Cloud(home, stub, fetch=reconnect)
    estimate(api)
    api.submit("A", 1, approved=True)

    class Clock:
        now = 0

        def monotonic(self):
            return self.now

        def sleep(self, t):
            self.now += t

    monkeypatch.setattr(vendor, "time", Clock())
    assert api.wait("A", seconds=30)["output"]
    assert stub.polls == 2 and len(stub.posts) == 1


def test_recover_local_damage_without_resubmitting(home):
    stub = Stub()
    api = Cloud(home, stub, fetch=fake_download)
    estimate(api)
    api.submit("A", 1, approved=True)
    first = api.query("A")
    path = Path(first["output"])
    path.write_bytes(b"corrupted")
    assert api.query("A")["sha"] == first["sha"]
    with Image.open(path) as im:
        im.verify()
    assert len(stub.posts) == 1 and stub.polls == 2


def test_unreadable_media_never_published(home):
    def invalid(url, path, check):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"error response")

    stub = Stub()
    api = Cloud(home, stub, fetch=invalid)
    estimate(api)
    api.submit("A", 1, approved=True)
    with pytest.raises(OSError):
        api.query("A")
    assert not list((home.folder("cloud") / "results").iterdir())
    assert "output" not in api.get("A")
    api.fetch = fake_download
    assert api.query("A")["output"].endswith(".png")
    assert len(stub.posts) == 1


def test_local_cancel_does_not_repost(home):
    stub = Stub()
    api = Cloud(home, stub)
    estimate(api)
    api.submit("A", 1, approved=True)

    def stop():
        raise Cancelled("stop")

    with pytest.raises(Cancelled):
        api.wait("A", check=stop)
    assert len(stub.posts) == 1 and api.get("A")["state"] == "pending"


def test_chat_records_only_usage(home):
    chat = Chat(home, "compatible", Stub())
    answer, usage = chat.complete("不记录对话", "仅保留用量", model="local-test", authorized=True)
    assert answer == "OK" and usage["total_tokens"] == 29
    log = next(home.folder("usage").glob("*.json")).read_text("utf8")
    for value in ["不记录对话", "仅保留用量", "private_field", "hidden"]:
        assert value not in log


def test_compatible_needs_its_own_model_id(home):
    with pytest.raises(FilmError, match="模型 ID"):
        Chat(home, "compatible", Stub()).complete("不发送", "本地", authorized=True)


@pytest.mark.parametrize("code", [429, 503])
def test_no_unapproved_chat_fallback_or_retry(home, code):
    stub = Stub()
    calls = []

    def unavailable(path, body, **kwargs):
        calls.append(body["model"])
        raise NetworkError("some upstream details", code)

    stub.call = unavailable
    with pytest.raises(NetworkError, match="未自动重发") as err:
        Chat(home, "zzai", stub).complete("测试", "只申请一次", authorized=True)
    assert err.value.code == code
    assert calls == ["qwen/qwen3.8-omni-flash"]


@pytest.mark.parametrize(
    "usage",
    [None, [], {"currency": "LEAK-ME", "amount": "001", "prompt_tokens": "LEAK-ME", "completion_tokens": -7}],
)
def test_unknown_usage_does_not_discard_chat_or_log_strings(home, usage):
    stub = Stub()
    stub.call = lambda *a, **kw: dict(choices=[{"message": {"content": "OK"}}], usage=usage)
    assert Chat(home, "zzai", stub).complete("s", "p", authorized=True) == ("OK", {})
    assert "LEAK-ME" not in next(home.folder("usage").glob("*.json")).read_text("utf8")


def test_chat_truncation_is_reported(home):
    stub = Stub()
    stub.call = lambda *a, **kw: dict(choices=[dict(message=dict(content="half"), finish_reason="length")])
    with pytest.raises(FilmError, match="输出上限"):
        Chat(home, "zzai", stub).complete("s", "p", authorized=True)


@pytest.mark.parametrize("model", [m for v in MODELS.values() for m in v])
def test_known_model_payload(model):
    kind = next(k for k, v in MODELS.items() if model in v)
    count = (
        2
        if "multiview" in model or model.endswith("-i2v")
        else 1
        if ("-i2i" in model or model.endswith(("image-to-3d", "-multi")) or "-nb-" in model)
        else 0
    )
    d = build_payload(kind, model, "白瓷茶具的高光变化", ["sample"] * count)
    assert d["model"] == model
    assert "enhance" not in str(d)


@pytest.mark.parametrize(
    "model,refs,n",
    [
        ("seedance-2.6-standard-i2v", [], 4),
        ("seedance-2.6-standard-t2v", ["x"], 4),
        ("seedance-2.6-standard-multi", ["x"], 2),
        ("kling-v4.5-preview-i2v", ["x"], 70),
    ],
)
def test_invalid_role(model, refs, n):
    with pytest.raises(FilmError):
        build_payload("video", model, "这是一件商品", refs, n)


def test_seedream_size_and_format_in_documented_metadata():
    d = build_payload(
        "image", "seedream-v5-flash-i2i", "保留耳罩，背景换成雾蓝。", ["image"], resolution="1.5K"
    )
    assert d["metadata"] == dict(resolution="1.5k", output_format="png") and "resolution" not in d
    with pytest.raises(FilmError):
        build_payload(
            "image", "seedream-v5-pro-i2i", "保留耳罩，背景换成雾蓝。", ["image"], resolution="1.5K"
        )


def test_flash_multimodal_uses_reference_video():
    d = build_payload("video", "seedance-2.6-flash-multi", "参考视频节拍，缓慢推近", ["x"], resolution="480p")
    assert d["metadata"]["content"] == [{"type": "video_url", "video_url": {"url": "x"}}]
    assert "images" not in d


@pytest.mark.parametrize("n", [1, 3, 8])
def test_hunyuan_shapes(n):
    image = build_payload("3d", "hunyuan3d-v3.6-image-to-3d", "not sent", ["im"] * n)
    assert image["images"] == ["im"] * n and image["face_count"] == 100000
    assert image["enable_pbr"] and "prompt" not in image
    text = build_payload("3d", "hunyuan3d-v3.6-text-to-3d", "a sailboat")
    assert text["prompt"] == "a sailboat" and "images" not in text
    assert text["generate_type"] == "Normal" and text["texture_resolution"] == "2k"
    with pytest.raises(FilmError):
        build_payload("3d", "hunyuan3d-v3.6-image-to-3d", "", ["im"] * 9)


def test_reject_bad_view_before_first_upload(home, tmp_path):
    f = tmp_path / "first.png"
    g = tmp_path / "too-small.png"
    Image.new("RGB", (128, 128)).save(f)
    Image.new("RGB", (125, 128)).save(g)
    stub = Stub()
    with pytest.raises(FilmError, match="128"):
        Cloud(home, stub).estimate("3d", "hunyuan3d-v3.6-image-to-3d", "", [f, g], approved=True)
    assert not stub.files


def test_completed_without_progress_and_alternate_download():
    body = {"data": dict(status="SUCCESS", progress="0%", data=dict(content={"file_url": "model"}))}
    assert unpack_status("3d", body) == ("complete", "model", {}, 100)
    body["data"]["data"]["content"] = {
        "files": [dict(type="renderedImageUrl", url="png"), dict(type="modelUrl", url="glb")]
    }
    assert unpack_status("3d", body) == ("complete", "glb", {}, 100)


def test_vendor_fail_reason_without_signed_url_or_request_data(home):
    stub = Stub()
    api = Cloud(home, stub)
    api.attach("3d", "some-task", "task")
    stub.call = lambda *a, **kw: dict(
        data=dict(
            status="FAILURE",
            fail_reason="Upstream service failed https://x.invalid/secret",
            usage={"amount": 0, "currency": "¥"},
            request_data={"prompt": "private note"},
        )
    )
    r = api.query("task")
    assert r["state"] == "failed" and r["usage"]["amount"] == 0 and "上游" in r["error"]
    assert all(x not in api.path("task").read_text("utf8") for x in ("private note", "secret", "https://"))


def test_legacy_complete_0_percent_in_ledger(home):
    api = Cloud(home, Stub())
    api.save(dict(api.attach("image", "one", "One"), state="complete", progress=0))
    assert api.get("One")["progress"] == 100
    assert api.ledger("")["records"][0]["progress"] == 100


@pytest.mark.parametrize(
    "url",
    [
        "http://example.invalid",
        "https://user@example.invalid",
        "https://127.0.0.1",
        "https://[::1]",
        "file://localhost/a",
    ],
)
def test_signed_link_boundaries(url):
    with pytest.raises(FilmError):
        checked_url(url)
    checked_url("http://127.0.0.1:11434/v1", local=True)


def test_public_response_states():
    assert task_id({"data": {"id": "a"}}) == "a"
    for s in ("completed", "succeeded", "success"):
        state, url, bill, percent = unpack_status(
            "video", dict(status=s, metadata={"url": "x"}, usage={"amount": 4})
        )
        assert (state, url, bill) == ("complete", "x", {"amount": 4})
    with pytest.raises(FilmError):
        unpack_status("video", {})
    assert "abcd" not in safe_error("https://example.invalid?token=abcd")


@pytest.mark.parametrize("local,explicit,expected", [(0.15, 0.99, 0.15), (0.55, 0.2, 0.2), (0, 0.2, 0.2)])
def test_stricter_estimate_cap_is_forwarded(home, local, explicit, expected):
    home.settings({"cloud_budget": local})
    stub = Stub()
    api = Cloud(home, stub)
    estimate(api)
    rec = api.submit("A", explicit, approved=True)
    assert stub.posts == [("/v1/image/generations", expected)]
    assert rec["cap"] == expected


@pytest.mark.parametrize(
    "value,progress",
    [
        (" 24% ", 24),
        ("28.5", 28.5),
        ("100%", 100),
        ("999%", 0),
        ("-2%", 0),
        ("nan", 0),
        ("3% done", 0),
        (True, 0),
    ],
)
def test_poll_progress_accepts_plain_percent_strings_only(value, progress):
    for kind in ("image", "video", "3d"):
        data = dict(status="pending", progress=value)
        assert unpack_status(kind, data if kind == "video" else dict(data=data))[-1] == progress
        data["status"] = "completed"
        assert unpack_status(kind, data if kind == "video" else dict(data=data))[-1] == 100


def budget_quote(api, rid):
    return api.estimate("image", "z-image-t2i", "静物和窗边的光", approved=True, request_id=rid)


def test_cumulative_across_windows(home):
    home.settings({"cloud_total": 0.15})
    stubs = [Stub() for i in range(2)]
    clients = [Cloud(Home(home.root), x) for x in stubs]
    for n, c in enumerate(clients):
        budget_quote(c, "rq" + str(n))
    gate = threading.Barrier(2)

    def submit(n):
        gate.wait(timeout=5)
        try:
            return clients[n].submit("rq" + str(n), 0.11, approved=True)["state"]
        except FilmError as e:
            assert "累计" in str(e)
            return "blocked"

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(submit, range(2))) == ["blocked", "pending"]
    assert sum(len(x.posts) for x in stubs) == 1
    assert clients[0].ledger("")["budget"] == dict(
        limit="0.15", settled="0", reserved="0.11", remaining="0.04", blocked=0, unresolved=0
    )
    assert sorted(x["state"] for x in clients[1].history()) == ["pending", "quoted"]


def test_quote_capped_on_disk_changes_and_completion(home):
    home.settings({"cloud_enabled": True, "cloud_budget": 3, "cloud_total": 1})
    stub = Stub()
    api = Cloud(home, stub)
    estimate(api)
    second = Home(home.root)
    second.settings({"cloud_total": 0.12})
    assert api.submit("A", 5, approved=True)["cap"] == 0.12 and stub.posts[0][1] == 0.12
    other = Cloud(second, stub)
    assert other.ledger("")["budget"]["remaining"] == "0"
    api.query("A", save_result=False)
    b = other.ledger("")["budget"]
    assert b["settled"] == "0.13" and b["reserved"] == "0" and b["remaining"] == "0"
    budget_quote(api, "B")
    with pytest.raises(FilmError, match="累计"):
        api.submit("B", 1, approved=True)
    second.settings({"cloud_enabled": False, "cloud_total": 1})
    with pytest.raises(FilmError, match="关闭"):
        api.submit("B", 1, approved=True)
    assert len(stub.posts) == 1 and api.get("B")["state"] == "quoted"


@pytest.mark.parametrize("scenario", ["unknown", "corrupt", "badcurrency", "conflict"])
def test_cumulative_handles_unknowns(home, scenario):
    home.settings({"cloud_total": 1})
    api = Cloud(home, Stub())
    estimate(api)
    if scenario == "corrupt":
        api.path("bad").write_text("{}")
    else:
        rec = api.attach("image", "remote", "B")
        if scenario != "unknown":
            rec.update(
                state="complete",
                usage={"amount": 0.02, "currency": "USD" if scenario == "badcurrency" else "CNY"},
            )
            api.save(rec)
            if scenario == "conflict":
                rec = api.attach("image", "remote", "C")
                api.save(dict(rec, state="complete", usage={"amount": 0.05, "currency": "CNY"}))
    b = api.ledger("")["budget"]
    assert b["blocked"] == 1 and b["remaining"] is None
    with pytest.raises(FilmError, match="累计"):
        api.submit("A", 0.1, approved=True)
    assert not api.http.posts and api.get("A")["state"] == "quoted"
    home.settings({"cloud_total": 0})
    assert api.submit("A", 0.1, approved=True)["state"] == "pending"


def test_uncertain_reservation_dedup_and_release(home):
    home.settings({"cloud_total": 0.21})
    stub = Stub()
    stub.raise_submission = NetworkError("timeout", uncertain=True)
    api = Cloud(home, stub)
    estimate(api)
    assert api.submit("A", 1, approved=True)["state"] == "uncertain"
    assert api.ledger("")["budget"]["reserved"] == "0.21"
    api.attach("image", "server-a", "A")
    api.attach("image", "server-a", "B")
    assert api.ledger("")["budget"]["blocked"] == 0
    api.query("B", save_result=False)
    b = api.ledger("")["budget"]
    assert b["settled"] == "0.13" and b["reserved"] == "0" and b["remaining"] == "0.08"
    assert len(stub.posts) == 1


def test_denial_releases_reservation(home):
    home.settings({"cloud_total": 0.3, "cloud_budget": 0.15})
    stub = Stub()
    api = Cloud(home, stub)
    estimate(api)
    stub.raise_submission = NetworkError("denied", 400)
    with pytest.raises(NetworkError):
        api.submit("A", 5, approved=True)
    assert api.ledger("")["budget"]["remaining"] == "0.3"
    stub.raise_submission = None
    budget_quote(api, "B")
    assert api.submit("B", 5, approved=True)["cap"] == 0.15
    assert api.ledger("")["budget"]["remaining"] == "0.15"


def test_zero_cost_cny_quote_still_needs_confirmation(home):
    home.settings({"cloud_total": 0.000001})
    stub = Stub()
    stub.cost = "0"
    api = Cloud(home, stub)
    estimate(api)
    with pytest.raises(FilmError):
        api.submit("A", 0.000001)
    assert not stub.posts
    assert api.submit("A", 0.1, approved=True)["cap"] == 0.000001


def test_save_settings_detects_other_window(home):
    svc = Studio(home)
    old = svc.config()["snapshot"]
    alt = Home(home.root)
    alt.settings({"last_project": "new"})
    d = svc.configure(dict(values={"cloud_total": 1}, snapshot=old))
    assert home.config["last_project"] == "new"
    alt.settings({"cloud_total": 5})
    with pytest.raises(FilmError, match="另一窗口"):
        svc.configure(dict(values={"cloud_total": 3}, snapshot=d["snapshot"]))
    assert svc.operate("config", {})["values"]["cloud_total"] == 5
    with pytest.raises(FilmError, match="密钥"):
        svc.configure(dict(values={"cloud_enabled": True}, credentials={"zzai": "bad key"}))
    assert not Home(home.root).config.get("cloud_enabled")
    alt.settings({"cloud_enabled": True})
    svc.operate("config", {})
    svc.authorize()
    alt.settings({"cloud_total": 0})
    with pytest.raises(FilmError, match="其他窗口"):
        svc.authorize()


@pytest.mark.parametrize(
    "change",
    [
        {"cloud_total": True},
        {"cloud_total": -1},
        {"cloud_total": 100001},
        {"engine": "workbench"},
        {"device": "broken"},
        {"assets": ["a\0b"]},
    ],
)
def test_invalid_settings_refused(home, change):
    with pytest.raises(FilmError):
        home.settings(change)
    assert not home.settings_path.exists()
