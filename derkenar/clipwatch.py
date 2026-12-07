"""Pano izleyici: `wl-paste --watch` ile her kopyalamayı yakalar."""

from __future__ import annotations

import hashlib
import shutil

from PyQt6.QtCore import QObject, QProcess, pyqtSignal

from .capture import Capture, read
from .i18n import t


class ClipboardWatcher(QObject):
    captured = pyqtSignal(object)   # Capture
    failed = pyqtSignal(str)

    def __init__(self, min_length: int = 20, parent=None):
        super().__init__(parent)
        self.min_length = min_length
        self._proc: QProcess | None = None
        self._last_hash = ""
        self._skip_first = True

    def is_running(self) -> bool:
        return self._proc is not None and self._proc.state() != QProcess.ProcessState.NotRunning

    def start(self) -> None:
        if self.is_running():
            return
        if not shutil.which("wl-paste"):
            self.failed.emit(t("wl-paste bulunamadı. 'sudo pacman -S wl-clipboard' ile kurun."))
            return
        self._skip_first = True
        self._proc = QProcess(self)
        self._proc.readyReadStandardOutput.connect(self._on_output)
        self._proc.finished.connect(self._on_finished)
        # her pano değişiminde bir satır yazar; içeriği ayrıca, tüm türleriyle okuruz
        self._proc.start("wl-paste", ["--watch", "echo", "degisti"])

    def stop(self) -> None:
        if self._proc is not None:
            self._proc.finished.disconnect(self._on_finished)
            self._proc.kill()
            self._proc.waitForFinished(1000)
            self._proc = None

    def _on_finished(self, code, _status) -> None:
        err = bytes(self._proc.readAllStandardError()).decode(errors="replace").strip() if self._proc else ""
        self._proc = None
        self.failed.emit((t("Pano izleme durdu ({code}).").format(code=code) + " " + err).strip())

    def _on_output(self) -> None:
        if self._proc is None:
            return
        lines = bytes(self._proc.readAllStandardOutput()).count(b"\n")
        if not lines:
            return
        if self._skip_first:
            # başlangıçta mevcut pano içeriği için de tetiklenir; onu atla ama hash'ini al
            self._skip_first = False
            cap = self._safe_read()
            if cap:
                self._last_hash = self._hash(cap)
            return
        cap = self._safe_read()
        if cap is None:
            return
        h = self._hash(cap)
        if h == self._last_hash:
            return
        self._last_hash = h
        text = (cap.text or "").strip()
        if len(text) < self.min_length and not (cap.html and len(cap.html) >= self.min_length and text):
            return
        self.captured.emit(cap)

    @staticmethod
    def _hash(cap: Capture) -> str:
        return hashlib.sha1(((cap.text or "") + "\0" + (cap.html or "")).encode()).hexdigest()

    @staticmethod
    def _safe_read() -> Capture | None:
        try:
            return read(primary=False)
        except Exception:  # noqa: BLE001
            return None
