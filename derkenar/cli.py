"""Komut satırı: `derkenar save`, `derkenar tray`, `derkenar show`."""

from __future__ import annotations

import argparse
import sys

from . import config, core, ipc
from .capture import CaptureError, read
from .i18n import t


def cmd_save(args) -> int:
    try:
        cap = read(primary=not args.clipboard)
    except CaptureError as e:
        ipc.notify(t("Derkenar: hata"), str(e), "dialog-error")
        print(e, file=sys.stderr)
        return 2
    if cap is None or cap.is_empty():
        msg = t("Seçim yok. Sayfanın tamamı için tarayıcıda Alt+Shift+S kullanın.")
        ipc.notify("Derkenar", msg, "dialog-information")
        print(msg, file=sys.stderr)
        return 1
    if args.clipboard:
        cap.kind, cap.source = "selection", "shortcut"

    reply = ipc.send({"cmd": "save", "mode": args.mode, "capture": cap.to_dict()})
    if reply is not None:
        if not reply.get("ok"):
            print(reply.get("error", t("bilinmeyen hata")), file=sys.stderr)
            return 2
        return 0

    # tepsi çalışmıyor: doğrudan kaydet
    try:
        path = core.process(cap, config.load(), args.mode)
    except Exception as e:  # noqa: BLE001
        ipc.notify(t("Derkenar: kaydedilemedi"), str(e), "dialog-error")
        print(e, file=sys.stderr)
        return 2
    ipc.notify(t("Kaydedildi"), str(path))
    print(path)
    return 0


def cmd_tray(_args) -> int:
    from .ui.app import run

    return run()


def cmd_show(_args) -> int:
    if ipc.send({"cmd": "show"}) is None:
        from .ui.app import run

        return run(show_window=True)
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="derkenar", description=t("Seçili metni veya sayfayı klasöre kaydeder."))
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("save", help=t("seçili metni kaydet"))
    s.add_argument("--mode", choices=["file", "append"], default=None,
                   help=t("file: ayrı dosya, append: tek dosyaya ekle (varsayılan: ayarlardaki)"))
    s.add_argument("--clipboard", action="store_true", help=t("seçim yerine panodaki içeriği kaydet"))
    s.set_defaults(func=cmd_save)
    tray = sub.add_parser("tray", help=t("tepsi uygulamasını başlat"))
    tray.set_defaults(func=cmd_tray)
    w = sub.add_parser("show", help=t("ana pencereyi aç"))
    w.set_defaults(func=cmd_show)
    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
