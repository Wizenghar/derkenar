"""Wayland panosundan ve birincil seçimden içerik okuma (wl-clipboard ile)."""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass, field

TEXT_TYPES = ("text/plain;charset=utf-8", "text/plain", "UTF8_STRING", "STRING", "TEXT")
URL_TYPES = ("text/x-moz-url-priv", "chromium/x-source-url")
PASSWORD_HINT = "x-kde-passwordManagerHint"


class CaptureError(Exception):
    pass


@dataclass
class Capture:
    """Kaydedilecek ham içerik."""
    html: str | None = None
    text: str | None = None
    url: str = ""
    title: str = ""
    kind: str = "selection"      # selection | page | clipboard
    source: str = "shortcut"     # shortcut | extension | clipboard
    extra: dict = field(default_factory=dict)

    def is_empty(self) -> bool:
        return not ((self.html or "").strip() or (self.text or "").strip())

    def to_dict(self) -> dict:
        return {"html": self.html, "text": self.text, "url": self.url, "title": self.title,
                "kind": self.kind, "source": self.source}

    @classmethod
    def from_dict(cls, d: dict) -> "Capture":
        return cls(html=d.get("html"), text=d.get("text"), url=d.get("url") or "",
                   title=d.get("title") or "", kind=d.get("kind") or "selection",
                   source=d.get("source") or "shortcut")


def _wl_paste(primary: bool, *args: str, timeout: float = 3.0) -> bytes:
    if not shutil.which("wl-paste"):
        from .i18n import t

        raise CaptureError(t("wl-paste bulunamadı. 'sudo pacman -S wl-clipboard' ile kurun."))
    cmd = ["wl-paste", "--no-newline"]
    if primary:
        cmd.append("--primary")
    cmd += list(args)
    try:
        res = subprocess.run(cmd, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return b""
    if res.returncode != 0:
        return b""
    return res.stdout


def list_types(primary: bool) -> list[str]:
    out = _wl_paste(primary, "--list-types").decode("utf-8", "replace")
    return [t.strip() for t in out.splitlines() if t.strip()]


def _decode(data: bytes) -> str:
    if data.startswith(b"\xff\xfe") or data.startswith(b"\xfe\xff"):
        return data.decode("utf-16", "replace")
    return data.decode("utf-8", "replace")


def read(primary: bool) -> Capture | None:
    """Birincil seçimi (primary=True) veya panoyu okur. Parola yöneticisi kopyalarında None döner."""
    types = list_types(primary)
    if not types or PASSWORD_HINT in types:
        return None
    cap = Capture(kind="selection" if primary else "clipboard",
                  source="shortcut" if primary else "clipboard")
    if "text/html" in types:
        cap.html = _decode(_wl_paste(primary, "--type", "text/html"))
    for t in TEXT_TYPES:
        if t in types:
            cap.text = _decode(_wl_paste(primary, "--type", t))
            break
    for t in URL_TYPES:
        if t in types:
            raw = _decode(_wl_paste(primary, "--type", t)).strip()
            first = raw.splitlines()[0].strip() if raw else ""
            if first.startswith(("http://", "https://")):
                cap.url = first
                break
    if cap.is_empty():
        return None
    return cap
