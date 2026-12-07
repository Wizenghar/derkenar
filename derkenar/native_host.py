"""Tarayıcı eklentisi için native messaging host.

Mesaj biçimi (eklentiden): {"cmd": "save", "mode": "file"|"append"|null,
  "capture": {"html", "text", "url", "title", "kind": "page"|"selection"}}
Yanıt: {"ok": true, "queued": true} (tepsi uygulamasına iletildi) veya
       {"ok": true, "path": "..."} (doğrudan kaydedildi) veya {"ok": false, "error": "..."}
"""

from __future__ import annotations

import json
import struct
import sys

from . import config, core, ipc
from .capture import Capture
from .i18n import t


def read_message(stream) -> dict | None:
    raw_len = stream.read(4)
    if len(raw_len) < 4:
        return None
    (length,) = struct.unpack("=I", raw_len)
    data = stream.read(length)
    return json.loads(data.decode("utf-8"))


def write_message(stream, msg: dict) -> None:
    data = json.dumps(msg, ensure_ascii=False).encode("utf-8")
    stream.write(struct.pack("=I", len(data)))
    stream.write(data)
    stream.flush()


def handle(msg: dict) -> dict:
    if msg.get("cmd") == "ping":
        return {"ok": True, "tray": ipc.send({"cmd": "ping"}) is not None}
    if msg.get("cmd") != "save":
        return {"ok": False, "error": t("bilinmeyen komut")}
    cap = Capture.from_dict(msg.get("capture") or {})
    cap.source = "extension"
    if cap.is_empty():
        return {"ok": False, "error": t("Sayfada kaydedilecek içerik bulunamadı.")}
    mode = msg.get("mode") if msg.get("mode") in ("file", "append") else None
    reply = ipc.send({"cmd": "save", "mode": mode, "capture": cap.to_dict()}, timeout=30)
    if reply is not None:
        return reply
    try:
        path = core.process(cap, config.load(), mode)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": str(e)}
    return {"ok": True, "path": str(path)}


def main() -> int:
    stdin, stdout = sys.stdin.buffer, sys.stdout.buffer
    while True:
        try:
            msg = read_message(stdin)
        except (json.JSONDecodeError, UnicodeDecodeError) as e:
            write_message(stdout, {"ok": False, "error": f"{t('geçersiz mesaj')}: {e}"})
            continue
        if msg is None:
            return 0
        write_message(stdout, handle(msg))


if __name__ == "__main__":
    sys.exit(main())
