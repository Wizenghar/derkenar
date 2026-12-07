"""Tepsi uygulamasıyla iletişim (Unix soketi, satır başına bir JSON) ve bildirim yardımcıları."""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
from pathlib import Path

from . import APP_ID, APP_NAME

SOCKET_PATH = str(Path(os.environ.get("XDG_RUNTIME_DIR", f"/tmp/{os.getuid()}")) / f"{APP_ID}.sock")


def send(message: dict, timeout: float = 5.0) -> dict | None:
    """Tepsi uygulaması çalışıyorsa mesajı iletir ve yanıtı döndürür; çalışmıyorsa None."""
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(timeout)
            s.connect(SOCKET_PATH)
            s.sendall(json.dumps(message, ensure_ascii=False).encode() + b"\n")
            buf = b""
            while not buf.endswith(b"\n"):
                chunk = s.recv(65536)
                if not chunk:
                    break
                buf += chunk
    except (OSError, socket.timeout):
        return None
    try:
        return json.loads(buf.decode() or "null")
    except json.JSONDecodeError:
        return None


def notify(summary: str, body: str = "", icon: str = "document-save") -> None:
    """Tepsi uygulaması yokken masaüstü bildirimi gösterir."""
    if shutil.which("notify-send"):
        subprocess.Popen(["notify-send", "-a", APP_NAME, "-i", icon, summary, body],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
