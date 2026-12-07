"""Ayarlar: ~/.config/derkenar/config.toml dosyasını okur ve yazar."""

from __future__ import annotations

import json
import os
import tomllib
from copy import deepcopy
from pathlib import Path

CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "derkenar"
DATA_DIR = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "derkenar"
CONFIG_PATH = CONFIG_DIR / "config.toml"
HISTORY_PATH = DATA_DIR / "history.jsonl"

DEFAULTS: dict = {
    "folder": "~/Belgeler/Derkenar",   # varsayılan hedef klasör
    "append_file": "",                  # tek dosyaya ekleme dosyasının adı (uzantısız; boşsa notlar/notes)
    "default_mode": "file",             # file | append
    "format": "md",                     # md | txt
    "clean": "temiz",                   # temiz | ham
    "frontmatter": True,                # MD: YAML frontmatter, TXT: "Kaynak:" satırı
    "preview": False,                   # kaydetmeden önce önizleme penceresi
    "preview_on_clipboard": False,      # pano kayıtlarında da önizleme
    "download_images": False,           # MD'de görselleri yerel klasöre indir
    "clipboard_watch": False,           # her Ctrl+C'yi tek dosyaya ekle
    "clipboard_min_length": 20,         # bundan kısa pano kopyalarını atla
    "language": "auto",                 # auto | tr | en
    "rules": [],                        # [{"site": "wikipedia.org", "folder": "~/Notlar/Vikipedi"}]
}


def load() -> dict:
    cfg = deepcopy(DEFAULTS)
    try:
        with open(CONFIG_PATH, "rb") as f:
            data = tomllib.load(f)
    except FileNotFoundError:
        return cfg
    except (tomllib.TOMLDecodeError, OSError):
        return cfg
    for key, value in data.items():
        if key in DEFAULTS and type(value) is type(DEFAULTS[key]):
            cfg[key] = value
    cfg["rules"] = [
        {"site": str(r.get("site", "")).strip(), "folder": str(r.get("folder", "")).strip()}
        for r in cfg["rules"]
        if isinstance(r, dict)
    ]
    return cfg


def _toml_value(value) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    # JSON dizgileri TOML temel dizgileriyle uyumludur
    return json.dumps(str(value), ensure_ascii=False)


def dumps(cfg: dict) -> str:
    lines = ["# Derkenar ayarları (programın arayüzünden de değiştirilebilir)"]
    for key in DEFAULTS:
        if key == "rules":
            continue
        lines.append(f"{key} = {_toml_value(cfg.get(key, DEFAULTS[key]))}")
    for rule in cfg.get("rules", []):
        if not rule.get("site"):
            continue
        lines += ["", "[[rules]]",
                  f"site = {_toml_value(rule['site'])}",
                  f"folder = {_toml_value(rule.get('folder', ''))}"]
    return "\n".join(lines) + "\n"


def save(cfg: dict) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_PATH.with_suffix(".tmp")
    tmp.write_text(dumps(cfg), encoding="utf-8")
    os.replace(tmp, CONFIG_PATH)


def expand(path: str) -> Path:
    return Path(os.path.expandvars(os.path.expanduser(path.strip() or DEFAULTS["folder"])))
