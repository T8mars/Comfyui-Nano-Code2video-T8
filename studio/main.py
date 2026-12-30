"""Private Qt WebEngine window. All resources local, no HTTP daemon or browser required."""
from __future__ import annotations
import os
import sys
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PySide6.QtCore import QObject, Slot, Signal, Qt, QUrl, QEvent, QTimer
from PySide6.QtWidgets import QApplication, QMainWindow, QMessageBox, QFileDialog
from PySide6.QtGui import QIcon, QDesktopServices, QColor
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineSettings, QWebEngineUrlRequestInterceptor
from PySide6.QtWebEngineWidgets import QWebEngineView
from . import startup_stage
startup_stage("tools")
from .service import Studio, HERE
from .dispatch import RenderQueue
from nano_film.common import Cancelled, RevisionConflict, safe_error, key, inside
from nano_film.project import require, ASSET_KINDS


class FilesOnly(QWebEngineUrlRequestInterceptor):
    """Only this document may run script. File access for decoded previews is scoped."""
    def __init__(self,svc,parent):
        super().__init__(parent)
        self.svc=svc
        self.allowed=set()
    def interceptRequest(self,req):
        url=req.requestUrl()
        if url.scheme() in ('qrc','blob','data','about'):
            return
        if not url.isLocalFile() or url.host():
            req.block(True)
            return
        try:
            target=Path(url.toLocalFile()).resolve()
            if target.is_relative_to(HERE):
                return
            if target.suffix.lower() in ('.webm','.png','.jpg','.jpeg','.webp','.wav','.mp3','.ogg'):
                if target in self.allowed:
                    return
                home=self.svc.home
                if any(target.is_relative_to(root) for root in
                       (home.directory('cache'),home.directory('exports'),home.folder('cloud')/'results')):
                    return
        except (OSError,ValueError):
            pass
        req.block(True)


class Page(QWebEnginePage):
    def acceptNavigationRequest(self,url,kind,main):
        return url.isLocalFile() and not url.host() and Path(url.toLocalFile()).resolve()==HERE/'index.html'
    def createWindow(self,kind):
        return None
    def javaScriptConsoleMessage(self,level,message,line,file):
        if sys.stderr:
            print(f'UI {line}: {safe_error(message)[:320]}',file=sys.stderr,flush=True)


FILTERS={
    'media':'可用素材 ('+' '.join('*.'+e for v in ASSET_KINDS.values() for e in v)+')',
    'exchange':'Nano-Code2video 项目 (*.nfilm *.json)',
    'tool':'应用程序 (*.exe)',
    'gguf':'本地文本模型 (*.gguf)',
    'font':'字体 (*.ttf *.ttc *.otf)',
    'reference':'图片或视频 (*.png *.jpg *.jpeg *.webp *.mp4 *.mov *.mkv *.avi)',
}


class Desk(QObject):
    response=Signal(str)
    event=Signal(str)
    dropped=Signal(str)

    def __init__(self,win):
        super().__init__(win)
        self.win=win
        self.svc=win.svc
        self.pool=ThreadPoolExecutor(max_workers=4,thread_name_prefix='desk')
        self.queue=RenderQueue(self.svc,self.reply,self.render)
        self.stops={}
        self.closing=False
        self.pending=False

    def reply(self,rid,payload=None,error=None):
        if self.closing:
            return
        self.response.emit(json.dumps(dict(id=rid,result=payload,error=safe_error(error) if error else '',
                                           retryable=isinstance(error,(RevisionConflict,OSError))),
                                      ensure_ascii=False,allow_nan=False))

    def push(self,payload):
        if not self.closing:
            self.event.emit(json.dumps(payload,ensure_ascii=False,allow_nan=False))

    def picker(self,kind):
        if kind=='folder':
            path=QFileDialog.getExistingDirectory(self.win,'选择本机目录')
            picks=[path] if path else []
        elif kind in ('media','reference'):
            picks,_=QFileDialog.getOpenFileNames(self.win,'选择素材','',FILTERS[kind])
        else:
            file,_=QFileDialog.getOpenFileName(self.win,'选择文件','',FILTERS[kind])
            picks=[file] if file else []
        return [self.svc.allow(f) for f in picks]

    def open_folder(self,d):
        home=self.svc.home
        if d.get('area')=='home':
            path=home.root
        elif d.get('area')=='cloud':
            path=home.folder('cloud')/'results'
        elif d.get('area')=='cache':
            path=home.directory('cache')
        elif d.get('area')=='docs':
            path=home.base/'docs'
        elif d.get('area')=='guide':
            path=home.base/'docs'/'使用手册.html'
            if not path.is_file():
                path=home.base/'docs'/'handbook.html'
            require(path.is_file() and QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))),'请在 docs 目录打开本地使用手册')
            return True
        else:
            path=home.directory('exports')
            if d.get('project'):
                path=inside(path,key(d['project']))
            if d.get('job'):
                path=inside(path,key(d['job']))
        path.mkdir(parents=True,exist_ok=True)
        require(path.is_dir() and QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))),'无法打开文件夹')
        return True

    @Slot(str)
    def call(self,raw):
        rid='?'
        try:
            if self.closing:
                return
            req=json.loads(raw)
            rid=key(req['id'])
            op=req['action']
            d=req.get('data',{})
            if op=='external':
                from .updates import LINKS
                url=LINKS.get(d.get('name'))
                if not url or not QDesktopServices.openUrl(QUrl(url)):
                    raise ValueError('无法打开链接，请检查默认浏览器')
                return self.reply(rid,True)
            if op=='pick':
                return self.reply(rid,self.picker(d['kind']))
            if op=='folder':
                return self.reply(rid,self.open_folder(d))
            if op=='clipboard':
                QApplication.clipboard().setText(d['text'])
                return self.reply(rid,True)
            if op=='dirty':
                self.pending=bool(d['value'])
                return self.reply(rid,True)
            if op=='boot':
                startup_stage("project")
            if op=='exitStudio':
                self.reply(rid,True)
                QTimer.singleShot(0, self.win.close)
                return
            if op=='stopAll':
                self.queue.stop_all()
                return self.reply(rid,True)
            if op=='cancel':
                if d.get('job'):
                    self.svc.stop(d['job'])
                elif d.get('rid'):
                    request=key(d['rid'])
                    stop=self.stops.get(request)
                    if stop is not None:
                        stop.set()
                    else:
                        self.queue.cancel(request)
                return self.reply(rid,True)
            if op=='render':
                self.queue.submit(rid,d)
                return
            self.stops[rid]=threading.Event()
            self.pool.submit(self.work,rid,op,d)
        except Exception as exc:
            self.reply(rid,error=exc)

    def render(self,job):
        ident=job['id']
        try:
            report=self.svc.produce(job,lambda ev:self.push(dict(job=ident,project=job['project'],event=ev)))
            self.push(dict(job=ident,project=job['project'],report=report))
        except Exception as exc:
            self.push(dict(job=ident,project=job['project'],error=safe_error(exc),cancelled=isinstance(exc,Cancelled)))

    def work(self,rid,op,d):
        def check():
            if self.stops[rid].is_set() or self.closing:
                raise Cancelled('已停止本地等待')
        try:
            r=self.svc.operate(op,d,check,lambda ev:self.push(dict(id=rid,event=ev)))
            if op=='boot' and os.environ.get('QT_QUICK_BACKEND')=='software':
                r['softwareUI']=True
            if op=='asset' and 'image' in r:
                self.win.guard.allowed.add(Path(r['image']).resolve())
            self.reply(rid,r)
        except Exception as exc:
            self.reply(rid,error=exc)
        finally:
            self.stops.pop(rid,None)

    def close(self):
        self.closing=True
        self.queue.close()
        for ev in list(self.stops.values()):
            ev.set()
        self.pool.shutdown(wait=False,cancel_futures=True)


class Window(QMainWindow):
    def __init__(self,svc=None):
        super().__init__()
        self.svc=svc or Studio()
        self.setWindowTitle('Nano-Code2video Studio  ·  T8star-Aix')
        self.setWindowIcon(QIcon(str(HERE/'mark.svg')))
        # The logical work area can be smaller than the layout at high DPI.
        # Let the window fit first, then zoom only below the normal viewport.
        self.setMinimumSize(744,492)
        available=QApplication.primaryScreen().availableGeometry()
        self.resize(min(1600,int(available.width()*.94)),min(1000,int(available.height()*.91)))
        self.profile=QWebEngineProfile(self)
        self.guard=FilesOnly(self.svc,self.profile)
        self.profile.setUrlRequestInterceptor(self.guard)
        self.view=QWebEngineView(self)
        self.setCentralWidget(self.view)
        self.page=Page(self.profile,self.view)
        self.view.setPage(self.page)
        self.page.setBackgroundColor(QColor('#fff7fb'))
        self.view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.desk=Desk(self)
        self.channel=QWebChannel(self.page)
        self.channel.registerObject('desk',self.desk)
        self.page.setWebChannel(self.channel)
        for flag,enabled in [
            ('LocalContentCanAccessFileUrls',True),('LocalContentCanAccessRemoteUrls',False),
            ('JavascriptCanOpenWindows',False),('JavascriptCanAccessClipboard',False),
            ('AllowRunningInsecureContent',False),('ScreenCaptureEnabled',False),
            ('NavigateOnDropEnabled',False),('PlaybackRequiresUserGesture',False)]:
            self.page.settings().setAttribute(getattr(QWebEngineSettings.WebAttribute,flag),enabled)
        self.setAcceptDrops(True)
        QApplication.instance().installEventFilter(self)
        self.view.load(QUrl.fromLocalFile(str(HERE/'index.html')))

    def eventFilter(self,obj,ev):
        if obj is self.view and ev.type()==QEvent.Type.Resize:
            size=ev.size()
            zoom=max(0.25,min(1.0,size.width()/930,size.height()/615))
            if abs(self.page.zoomFactor()-zoom)>0.0001:
                self.page.setZoomFactor(zoom)
        if ev.type() in (QEvent.Type.DragEnter,QEvent.Type.Drop,QEvent.Type.DragMove) and ev.mimeData().hasUrls():
            files=[u.toLocalFile() for u in ev.mimeData().urls() if u.isLocalFile() and not u.host()]
            if files:
                ev.setDropAction(Qt.DropAction.CopyAction)
                ev.accept()
                if ev.type()==QEvent.Type.Drop:
                    self.desk.dropped.emit(json.dumps([self.svc.allow(f) for f in files],ensure_ascii=False))
                return True
        return super().eventFilter(obj,ev)

    def closeEvent(self,event):
        if self.desk.pending or self.desk.queue.pending or self.svc._jobs or self.desk.stops:
            answer=QMessageBox.question(self,'关闭工作台',
                 '仍有未保存的改动或执行中的任务。关闭将停止本地工作并保留已完成帧，已提交的云任务不会取消。继续关闭吗？',
                 QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)
            if answer!=QMessageBox.StandardButton.Yes:
                event.ignore()
                return
        self.desk.close()
        QApplication.instance().removeEventFilter(self)
        self.view.stop()
        self.page.deleteLater()
        event.accept()


def main():
    if '--self-test' in sys.argv:
        import tempfile
        from nano_film.common import Home
        from nano_film.media import probe
        from .startup import ReadyWindow

        class DiagnosticStudio(Studio):
            def boot(self):
                data=super().boot()
                data["updates"]["auto"]=False
                return data

        app=QApplication([sys.argv[0]])
        with tempfile.TemporaryDirectory(prefix='Nano-Code2video-') as temp:
            home=Home(temp)
            source=(home.base/'start.py').is_file() and (home.base/'nodes_t8.py').is_file()
            if not source:
                for name in ('blender','ffmpeg','ffprobe','llama'):
                    require(Path(home.tool(name)).is_relative_to(home.base),'缺少私有工具 '+name)
            if not source or home.tool('ffprobe',False):
                info=probe(home,HERE/'media'/'aura.webm')
                require(info['width']>0 and info['audio'],'内置样片读取失败')
            win=Window(DiagnosticStudio(home))
            win.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
            win.show()
            timer=QTimer(win)
            def ok(v):
                if v and timer.isActive() and ReadyWindow.painted(win.view):
                    timer.stop()
                    win.desk.close()
                    win.page.deleteLater()
                    QTimer.singleShot(150,lambda:app.exit(0))
            # A successful JS callback can precede the first nonblank frame.
            # Exercise the same controls a user needs to close the editor.
            probe_js=ReadyWindow.probe+""" === "ready" && (() => {
                const a = document.querySelector('#a');
                const button = document.querySelector('#terminate');
                const r = button.getBoundingClientRect();
                return a.videoWidth === 960 && a.readyState >= 2 &&
                    button.contains(document.elementFromPoint(r.x+r.width/2, r.y+r.height/2));
            })()"""
            timer.timeout.connect(lambda:win.page.runJavaScript(probe_js,ok))
            timer.start(350)
            QTimer.singleShot(150000,lambda:app.exit(2))
            return app.exec()
    app=QApplication(sys.argv)
    app.setApplicationName('Nano-Code2video Studio')
    app.setOrganizationName('T8star-Aix')
    startup_stage("library")
    svc=Studio()
    startup_stage("page")
    win=Window(svc)
    if os.environ.get("NANOLIZE_BOOT") == "1":
        from .startup import ReadyWindow
        win.startup = ReadyWindow(win,app)
        return app.exec()
    if app.primaryScreen().availableGeometry().width()<1440:
        win.showMaximized()
    else:
        win.show()
    return app.exec()
