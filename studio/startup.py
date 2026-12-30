"""Reveal the portable window only after the editor is populated and has painted."""
from __future__ import annotations

import time
from PySide6.QtCore import QObject, QTimer, Qt
from . import startup_stage


class ReadyWindow(QObject):
    """Keep the native launcher responsive while WebEngine creates its first frame."""

    probe = """(() => {
        if (document.body?.dataset.failed === 'yes') return 'error';
        if (document.body?.dataset.ready !== 'yes' || document.querySelector('#splash')) return 'loading';
        const populated = ['#shots .shot', '#film > *', '#inspector > *', '#terminate']
            .every(s => document.querySelector(s));
        if (!populated) return 'loading';
        const live = document.querySelector('#liveControls');
        if (live && !live.hidden && document.querySelector('#liveCanvas')?.hidden &&
            document.querySelector('#screenHint')?.hidden) return 'preview';
        const preview = document.querySelector('#a');
        return preview && preview.currentSrc && preview.readyState < 2 && !preview.error
            ? 'preview' : 'ready';
    })()"""

    def __init__(self, win, app):
        super().__init__(win)
        self.win = win
        self.app = app
        self.done = False
        self.checking = False
        self.loaded = False
        self.waiting_for_preview = None
        self.waiting_for_paint = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.deadline = time.monotonic() + 180
        win.page.loadFinished.connect(self.loaded_page)
        win.page.renderProcessTerminated.connect(self.terminated)
        # Construct a real rendering surface without exposing an empty pink window.
        win.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        win.show()
        self.timer.start(150)

    def loaded_page(self, ok):
        if self.done:
            return
        if not ok:
            self.fail(3)
        else:
            self.loaded = True

    def terminated(self, status, code):
        if not self.done:
            self.fail(3)

    def poll(self):
        if self.done:
            return
        if time.monotonic() > self.deadline:
            self.fail(4 if self.loaded else 3)
        elif self.loaded and not self.checking:
            self.checking = True
            self.win.page.runJavaScript(self.probe, self.checked)

    def checked(self, value):
        self.checking = False
        if self.done:
            return
        if value == 'error':
            self.fail(4)
            return
        if value == 'preview':
            # User projects can contain unavailable or slow external media.
            if self.waiting_for_preview is None:
                self.waiting_for_preview = time.monotonic()
            if time.monotonic() - self.waiting_for_preview < 3.0:
                return
        elif value != 'ready':
            return
        if not self.painted(self.win.view):
            # The DOM and project are ready. A renderer that stays blank now
            # should trigger the launcher's one software retry, not a project error.
            if self.waiting_for_paint is None:
                self.waiting_for_paint = time.monotonic()
            elif time.monotonic() - self.waiting_for_paint >= 10:
                self.fail(3)
            return
        self.finish()
        self.win.hide()
        self.win.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, False)
        if self.app.primaryScreen().availableGeometry().width() < 1440:
            self.win.showMaximized()
        else:
            self.win.show()
        self.win.raise_()
        self.win.activateWindow()
        from .updates import confirm_ready
        confirm_ready(self.win.desk.svc.home.base)
        startup_stage('ready')

    @staticmethod
    def painted(view):
        image = view.grab().toImage().scaled(52, 32)
        if image.isNull():
            return False
        # A solid background or an empty renderer is not a usable first frame.
        shades = [image.pixelColor(x, y).lightness()
                  for y in range(image.height()) for x in range(image.width())]
        return max(shades) - min(shades) > 45 and len(set(shades)) > 12

    def finish(self):
        self.done = True
        self.timer.stop()
        self.win.page.loadFinished.disconnect(self.loaded_page)
        self.win.page.renderProcessTerminated.disconnect(self.terminated)

    def fail(self, code):
        self.finish()
        self.win.desk.close()
        self.win.hide()
        self.win.page.deleteLater()
        QTimer.singleShot(100, lambda: self.app.exit(code))
