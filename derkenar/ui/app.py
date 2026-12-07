"""Tepsi uygulaması: soket sunucusu, pano izleme, önizleme ve ana pencere."""

from __future__ import annotations

import json
import signal
import subprocess
import sys
import traceback
from pathlib import Path

from PyQt6.QtCore import QObject, QRunnable, QThreadPool, QTimer, pyqtSignal
from PyQt6.QtGui import QAction, QActionGroup, QIcon
from PyQt6.QtNetwork import QLocalServer, QLocalSocket
from PyQt6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from .. import APP_ID, APP_NAME, config, core, i18n, ipc
from ..capture import Capture
from ..clipwatch import ClipboardWatcher
from ..i18n import t


def setup_icon_theme() -> None:
    """Simge temasını KDE ayarından (yoksa Breeze) kullan; sistem simge klasörlerini ekle."""
    import configparser
    import os

    paths = QIcon.themeSearchPaths()
    for p in (os.path.expanduser("~/.local/share/icons"), "/usr/share/icons"):
        if p not in paths and os.path.isdir(p):
            paths.append(p)
    QIcon.setThemeSearchPaths(paths)
    if QIcon.themeName() in ("", "hicolor"):
        theme = "breeze"
        kdeglobals = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "kdeglobals"
        try:
            cp = configparser.ConfigParser(interpolation=None, strict=False)
            cp.read(kdeglobals, encoding="utf-8")
            theme = cp.get("Icons", "Theme", fallback=theme)
        except (configparser.Error, OSError):
            pass
        QIcon.setThemeName(theme)


def app_icon() -> QIcon:
    local = Path(__file__).resolve().parent.parent.parent / "extension" / "icons" / "icon-128.png"
    icon = QIcon.fromTheme("document-save-as", QIcon(str(local)) if local.exists() else QIcon())
    return icon


def open_path(path: str | Path) -> None:
    subprocess.Popen(["xdg-open", str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def show_in_folder(path: str | Path) -> None:
    p = Path(path)
    try:
        subprocess.Popen(["dolphin", "--select", str(p)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except FileNotFoundError:
        open_path(p.parent)


# ---------------------------------------------------------------- arka plan işleri

class _Signals(QObject):
    done = pyqtSignal(object)
    error = pyqtSignal(str)


class Job(QRunnable):
    def __init__(self, fn, *args):
        super().__init__()
        self.fn, self.args = fn, args
        self.signals = _Signals()

    def run(self):
        try:
            result = self.fn(*self.args)
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            self.signals.error.emit(str(e))
        else:
            self.signals.done.emit(result)


# ---------------------------------------------------------------- denetleyici

class Controller(QObject):
    """Ayarları tutar ve tüm pencerelere değişiklikleri duyurur."""

    settings_changed = pyqtSignal(dict)
    language_changed = pyqtSignal()
    saved = pyqtSignal(str)          # kaydedilen dosya yolu
    message = pyqtSignal(str, str, str)  # başlık, metin, simge

    def __init__(self):
        super().__init__()
        self.cfg = config.load()
        self.pool = QThreadPool.globalInstance()
        self._jobs: set[Job] = set()
        self.watcher = ClipboardWatcher(self.cfg["clipboard_min_length"], self)
        self.watcher.captured.connect(self.on_clipboard)
        self.watcher.failed.connect(self._watch_failed)
        self._dialogs: list = []
        if self.cfg["clipboard_watch"]:
            QTimer.singleShot(500, self.watcher.start)

    # ayarlar
    def update(self, **changes) -> None:
        self.cfg.update(changes)
        config.save(self.cfg)
        if "clipboard_min_length" in changes:
            self.watcher.min_length = self.cfg["clipboard_min_length"]
        if "clipboard_watch" in changes:
            self.watcher.start() if self.cfg["clipboard_watch"] else self.watcher.stop()
        self.settings_changed.emit(self.cfg)
        if "language" in changes:
            i18n.set_language(self.cfg["language"])
            self.language_changed.emit()

    def _watch_failed(self, msg: str) -> None:
        if self.cfg["clipboard_watch"]:
            self.cfg["clipboard_watch"] = False
            config.save(self.cfg)
            self.settings_changed.emit(self.cfg)
            self.message.emit(t("Pano izleme kapatıldı"), msg, "dialog-warning")

    # iş çalıştırma
    def _run(self, fn, args, on_done, on_error=None):
        job = Job(fn, *args)
        self._jobs.add(job)

        def finish(*_):
            self._jobs.discard(job)

        job.signals.done.connect(on_done)
        job.signals.done.connect(finish)
        job.signals.error.connect(on_error or (lambda e: self.message.emit(t("Kaydedilemedi"), e, "dialog-error")))
        job.signals.error.connect(finish)
        self.pool.start(job)

    # kayıt akışı
    def request_save(self, cap: Capture, mode: str | None) -> None:
        cfg = dict(self.cfg)
        want_preview = cfg["preview"] and (cap.source != "clipboard" or cfg["preview_on_clipboard"])
        self._run(core.prepare, (cap, cfg, mode),
                  lambda prep: self._prepared(prep, want_preview))

    def _prepared(self, prep: core.Prepared, want_preview: bool) -> None:
        if not prep.content.strip():
            self.message.emit(APP_NAME, t("Kaydedilecek metin bulunamadı."), "dialog-information")
            return
        if want_preview:
            from .preview_dialog import PreviewDialog

            dlg = PreviewDialog(prep, self.cfg)
            self._dialogs.append(dlg)
            dlg.accepted.connect(lambda: self._save(dlg.result_prepared()))
            dlg.finished.connect(lambda _r: self._dialogs.remove(dlg))
            dlg.show_on_top()
        else:
            self._save(prep)

    def _save(self, prep: core.Prepared) -> None:
        self._run(core.save, (prep, dict(self.cfg)), self._saved)

    def _saved(self, path) -> None:
        self.saved.emit(str(path))

    def on_clipboard(self, cap: Capture) -> None:
        self.request_save(cap, "append")


# ---------------------------------------------------------------- tepsi

class Tray(QObject):
    def __init__(self, ctl: Controller, app: QApplication):
        super().__init__()
        self.ctl, self.app = ctl, app
        self.window = None
        self.last_path: str | None = None

        self.icon = QSystemTrayIcon(app_icon(), self)
        self.icon.setToolTip(APP_NAME)
        self.icon.activated.connect(self._activated)
        self.icon.messageClicked.connect(self._message_clicked)
        self._build_menu()
        self.icon.show()

        ctl.settings_changed.connect(self._sync)
        ctl.saved.connect(self._on_saved)
        ctl.message.connect(self.notify)
        ctl.language_changed.connect(self._language_changed)

    def _build_menu(self) -> None:
        m = QMenu()
        m.addAction(QIcon.fromTheme("window"), t("Ana pencereyi aç"), self.show_window)
        m.addSeparator()

        def group(title, key, options):
            sub = m.addMenu(t(title))
            grp = QActionGroup(sub)
            acts = {}
            for value, label in options:
                a = QAction(t(label), sub, checkable=True)
                a.triggered.connect(lambda _c, v=value: self.ctl.update(**{key: v}))
                grp.addAction(a)
                sub.addAction(a)
                acts[value] = a
            return acts

        self.mode_acts = group("Varsayılan kayıt şekli", "default_mode",
                               [("file", "Ayrı dosya"), ("append", "Tek dosyaya ekle")])
        self.fmt_acts = group("Biçim", "format", [("md", "Markdown (.md)"), ("txt", "Sade metin (.txt)")])
        self.clean_acts = group("İçerik", "clean", [("temiz", "Temiz (sadece makale)"), ("ham", "Ham (tüm metin)")])
        self.lang_acts = group("Dil", "language", i18n.LANGUAGES)
        m.addSeparator()
        self.watch_act = QAction(t("Pano izleme (her Ctrl+C'yi ekle)"), m, checkable=True)
        self.watch_act.triggered.connect(lambda c: self.ctl.update(clipboard_watch=c))
        m.addAction(self.watch_act)
        self.preview_act = QAction(t("Kaydetmeden önce önizle"), m, checkable=True)
        self.preview_act.triggered.connect(lambda c: self.ctl.update(preview=c))
        m.addAction(self.preview_act)
        m.addSeparator()
        m.addAction(QIcon.fromTheme("folder-open"), t("Kayıt klasörünü aç"),
                    lambda: open_path(config.expand(self.ctl.cfg["folder"])))
        m.addAction(QIcon.fromTheme("application-exit"), t("Çıkış"), self.app.quit)
        self.menu = m
        self.icon.setContextMenu(m)
        self._sync(self.ctl.cfg)

    def _sync(self, cfg: dict) -> None:
        self.mode_acts[cfg["default_mode"]].setChecked(True)
        self.fmt_acts[cfg["format"]].setChecked(True)
        self.clean_acts[cfg["clean"]].setChecked(True)
        self.lang_acts.get(cfg["language"], self.lang_acts["auto"]).setChecked(True)
        self.watch_act.setChecked(cfg["clipboard_watch"])
        self.preview_act.setChecked(cfg["preview"])
        self.icon.setToolTip(APP_NAME + (t(" — pano izleniyor") if cfg["clipboard_watch"] else ""))

    def _activated(self, reason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            if self.window and self.window.isVisible() and self.window.isActiveWindow():
                self.window.hide()
            else:
                self.show_window()

    def show_window(self) -> None:
        if self.window is None:
            from .main_window import MainWindow

            self.window = MainWindow(self.ctl)
        self.window.show()
        self.window.raise_()
        self.window.activateWindow()

    def _language_changed(self) -> None:
        # menüyü ve pencereyi yeni dilde yeniden kur (sinyali gönderen pencere silinmeden önce bitsin)
        QTimer.singleShot(0, self._rebuild)

    def _rebuild(self) -> None:
        old_menu = self.menu
        self._build_menu()
        old_menu.deleteLater()
        if self.window is not None:
            old, page = self.window, self.window.nav.currentRow()
            visible, geom = old.isVisible(), old.geometry()
            from .main_window import MainWindow

            self.window = MainWindow(self.ctl)
            self.window.setGeometry(geom)
            self.window.nav.setCurrentRow(page)
            old.hide()
            old.deleteLater()
            if visible:
                self.window.show()

    def notify(self, title: str, body: str, icon: str = "document-save") -> None:
        self.icon.showMessage(title, body, QIcon.fromTheme(icon, app_icon()), 5000)

    def _on_saved(self, path: str) -> None:
        self.last_path = path
        self.notify(t("Kaydedildi"), path)

    def _message_clicked(self) -> None:
        if self.last_path:
            show_in_folder(self.last_path)


# ---------------------------------------------------------------- soket sunucusu

class Server(QObject):
    def __init__(self, ctl: Controller, tray: Tray):
        super().__init__()
        self.ctl, self.tray = ctl, tray
        self.server = QLocalServer(self)
        self.server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self.server.newConnection.connect(self._new)
        self._buffers: dict[QLocalSocket, bytes] = {}

    def listen(self) -> bool:
        QLocalServer.removeServer(ipc.SOCKET_PATH)
        return self.server.listen(ipc.SOCKET_PATH)

    def _new(self) -> None:
        while self.server.hasPendingConnections():
            sock = self.server.nextPendingConnection()
            self._buffers[sock] = b""
            sock.readyRead.connect(lambda s=sock: self._read(s))
            sock.disconnected.connect(lambda s=sock: self._buffers.pop(s, None))

    def _read(self, sock: QLocalSocket) -> None:
        self._buffers[sock] = self._buffers.get(sock, b"") + bytes(sock.readAll())
        while b"\n" in self._buffers[sock]:
            line, rest = self._buffers[sock].split(b"\n", 1)
            self._buffers[sock] = rest
            reply = self._handle(line)
            sock.write(json.dumps(reply, ensure_ascii=False).encode() + b"\n")
            sock.flush()

    def _handle(self, line: bytes) -> dict:
        try:
            msg = json.loads(line.decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            return {"ok": False, "error": t("geçersiz mesaj")}
        cmd = msg.get("cmd")
        if cmd == "ping":
            return {"ok": True}
        if cmd == "quit":
            QTimer.singleShot(0, QApplication.quit)
            return {"ok": True}
        if cmd == "show":
            self.tray.show_window()
            return {"ok": True}
        if cmd == "save":
            cap = Capture.from_dict(msg.get("capture") or {})
            mode = msg.get("mode") if msg.get("mode") in ("file", "append") else None
            self.ctl.request_save(cap, mode)
            return {"ok": True, "queued": True}
        return {"ok": False, "error": t("bilinmeyen komut")}


# ---------------------------------------------------------------- giriş

def run(show_window: bool = False) -> int:
    if ipc.send({"cmd": "ping"}, timeout=1) is not None:
        ipc.send({"cmd": "show"})
        print(t("{app} zaten çalışıyor; pencere açıldı.").format(app=APP_NAME))
        return 0

    app = QApplication(sys.argv)
    app.setApplicationName(APP_ID)
    app.setApplicationDisplayName(APP_NAME)
    app.setDesktopFileName(APP_ID)
    setup_icon_theme()
    app.setWindowIcon(app_icon())
    app.setQuitOnLastWindowClosed(False)
    signal.signal(signal.SIGINT, signal.SIG_DFL)

    ctl = Controller()
    tray = Tray(ctl, app)
    server = Server(ctl, tray)
    if not server.listen():
        print("Soket açılamadı:", server.server.errorString(), file=sys.stderr)
    if show_window or not QSystemTrayIcon.isSystemTrayAvailable():
        tray.show_window()
    code = app.exec()
    ctl.watcher.stop()
    QLocalServer.removeServer(ipc.SOCKET_PATH)
    return code
