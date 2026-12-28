"""Serialize disk admission without blocking the window or the render worker."""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from nano_film.common import Cancelled, FilmError


@dataclass
class _Request:
    job: str | None = None
    stopped: bool = False


class RenderQueue:
    """Track requests from the first click through the final worker notification."""

    def __init__(self, service, reply, render):
        self.service = service
        self.reply = reply
        self.render = render
        self._accept = ThreadPoolExecutor(max_workers=1, thread_name_prefix="queue")
        self._render = ThreadPoolExecutor(max_workers=1, thread_name_prefix="render")
        self._lock = threading.Lock()
        self._requests = {}
        self._closed = False

    @property
    def pending(self):
        with self._lock:
            return bool(self._requests)

    def submit(self, rid, data):
        with self._lock:
            if self._closed:
                raise Cancelled("工作台正在关闭")
            if rid in self._requests:
                raise FilmError("请勿重复提交同一任务")
            if len(self._requests) >= 12:
                raise FilmError("队列已满")
            request = self._requests[rid] = _Request()
            try:
                self._accept.submit(self._enqueue, rid, request, data)
            except Exception:
                self._requests.pop(rid)
                raise

    def _enqueue(self, rid, request, data):
        try:
            with self._lock:
                if request.stopped:
                    raise Cancelled("任务已取消")
            job = self.service.enqueue(data)
            with self._lock:
                request.job = job["id"]
                if request.stopped:
                    self.service.stop(request.job)
            # The caller must receive the id before the worker can mutate the job.
            ready = threading.Event()
            try:
                self._render.submit(self._run, rid, job, ready)
            except Exception:
                self.service.release(request.job)
                raise
        except Exception as exc:  # noqa: BLE001 - every submission needs a terminal RPC response
            with self._lock:
                self._requests.pop(rid)
            self.reply(rid, error=exc)
            return
        try:
            self.reply(rid, job)
        finally:
            ready.set()

    def _run(self, rid, job, ready):
        try:
            ready.wait()
            self.render(job)
        finally:
            with self._lock:
                self._requests.pop(rid)

    def cancel(self, rid):
        with self._lock:
            request = self._requests.get(rid)
            if request is not None:
                request.stopped = True
                if request.job:
                    self.service.stop(request.job)

    def stop_all(self):
        with self._lock:
            for request in self._requests.values():
                request.stopped = True
            self.service.stop()

    def close(self):
        with self._lock:
            if self._closed:
                return
            self._closed = True
        self.stop_all()
        # Drain cancelled admissions before retiring the renderer. Its cleanup
        # owns each persisted job's lease, including jobs already in the FIFO.
        self._accept.submit(self._render.shutdown, wait=False)
        self._accept.shutdown(wait=False)

    def join(self):
        self.close()
        self._accept.shutdown(wait=True)
        self._render.shutdown(wait=True)
