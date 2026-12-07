"""Çekirdek: yakalanan içeriği temizler, hedefi belirler ve dosyaya yazar."""

from __future__ import annotations

import base64
import fcntl
import hashlib
import json
import mimetypes
import os
import re
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

from . import config, convert
from .i18n import t
from .capture import Capture

MAX_IMAGE_BYTES = 10 * 1024 * 1024
IMAGE_TIMEOUT = 15
USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) Derkenar/0.1"


@dataclass
class Prepared:
    """Önizlemeye ve kaydetmeye hazır içerik."""
    title: str
    url: str
    kind: str
    source: str
    html: str                       # temizlenmiş HTML (biçim değişirse yeniden üretmek için)
    mode: str                       # file | append
    fmt: str                        # md | txt
    folder: str                     # hedef klasör (kurala göre)
    tags: list[str] = field(default_factory=list)
    content: str = ""               # seçilen biçimde metin (önizlemede düzenlenebilir)

    def rerender(self) -> None:
        self.content = convert.render(self.html, self.fmt)


# ---------------------------------------------------------------- yardımcılar

def site_of(url: str) -> str:
    try:
        host = urlsplit(url).hostname or ""
    except ValueError:
        return ""
    return host.removeprefix("www.")


def match_rule(url: str, rules: list[dict]) -> str | None:
    """Alan adına göre klasör kuralı bulur; en uzun (en özel) eşleşme kazanır."""
    host = site_of(url).lower()
    if not host:
        return None
    best: tuple[int, str] | None = None
    for rule in rules:
        site = rule.get("site", "").strip().lower()
        site = re.sub(r"^https?://", "", site).split("/")[0].removeprefix("www.")
        folder = rule.get("folder", "").strip()
        if not site or not folder:
            continue
        if host == site or host.endswith("." + site):
            if best is None or len(site) > best[0]:
                best = (len(site), folder)
    return best[1] if best else None


def safe_filename(name: str, max_len: int = 120) -> str:
    name = re.sub(r"[\x00-\x1f/\\:*?\"<>|]+", " ", name)
    name = re.sub(r"\s+", " ", name).strip(" .")
    if len(name) > max_len:
        name = name[:max_len].rsplit(" ", 1)[0].strip(" .") or name[:max_len]
    return name or t("Kayıt")


def unique_path(path: Path) -> Path:
    if not path.exists():
        return path
    i = 2
    while True:
        cand = path.with_name(f"{path.stem} ({i}){path.suffix}")
        if not cand.exists():
            return cand
        i += 1


def _guess_title(cap: Capture, html: str) -> str:
    if cap.title.strip():
        return cap.title.strip()
    heading = convert.first_heading(html)
    if heading:
        return heading
    text = convert.to_plain_text(html) if html else (cap.text or "")
    for line in text.splitlines():
        line = line.strip("•  \t")
        if line:
            return line[:80]
    return t("Kayıt")


# ---------------------------------------------------------------- hazırlama

def prepare(cap: Capture, cfg: dict, mode: str | None = None, fmt: str | None = None) -> Prepared:
    mode = mode or cfg["default_mode"]
    fmt = fmt or cfg["format"]
    if cap.source == "clipboard":
        mode = "append"

    if cap.kind == "page" and cap.html:
        if not cap.title:
            cap.title = convert.page_title(cap.html)
        html = None
        if cfg["clean"] == "temiz":
            html = convert.extract_article(cap.html, cap.url)
        if not html:
            html = convert.clean_html(cap.html, cap.url)
    elif cap.html and cap.html.strip():
        html = convert.clean_html(cap.html, cap.url)
        if not convert.to_plain_text(html).strip() and cap.text:
            html = convert.text_to_html(cap.text)
    else:
        html = convert.text_to_html(cap.text or "")

    if cap.kind == "page" and cap.title:
        # "Kedi - Vikipedi" gibi başlıklarda makalenin kendi başlığını (Kedi) tercih et
        h1 = convert.first_heading(html)
        if h1 and h1 != cap.title and h1 in cap.title:
            cap.title = h1

    folder = match_rule(cap.url, cfg["rules"]) or cfg["folder"]
    prep = Prepared(title=_guess_title(cap, html), url=convert.strip_tracking(cap.url),
                    kind=cap.kind, source=cap.source, html=html, mode=mode, fmt=fmt,
                    folder=folder)
    prep.rerender()
    return prep


# ---------------------------------------------------------------- görseller

_IMG_RE = re.compile(r"!\[([^\]]*)\]\((<[^>]+>|[^)\s]+)(\s+\"[^\"]*\")?\)")


def _image_ext(content_type: str, url: str) -> str:
    ext = mimetypes.guess_extension((content_type or "").split(";")[0].strip()) or ""
    if not ext:
        ext = os.path.splitext(unquote(urlsplit(url).path))[1][:6]
    return {".jpe": ".jpg", ".jpeg": ".jpg"}.get(ext, ext) or ".img"


def _download(url: str) -> tuple[bytes, str] | None:
    if url.startswith("data:"):
        m = re.match(r"data:([^;,]+)?(;base64)?,(.*)", url, re.S)
        if not m or not (m.group(1) or "").startswith("image/"):
            return None
        raw = m.group(3)
        data = base64.b64decode(raw) if m.group(2) else unquote(raw).encode()
        return (data, m.group(1)) if len(data) <= MAX_IMAGE_BYTES else None
    if not url.startswith(("http://", "https://")):
        return None
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=IMAGE_TIMEOUT) as resp:
            ctype = resp.headers.get("Content-Type", "")
            if not ctype.startswith("image/"):
                return None
            data = resp.read(MAX_IMAGE_BYTES + 1)
            if len(data) > MAX_IMAGE_BYTES:
                return None
            return data, ctype
    except Exception:
        return None


def localize_images(md: str, doc_path: Path, base_url: str = "") -> str:
    """MD içindeki görselleri <belge>_dosyalar/ klasörüne indirir, bağlantıları göreli yapar."""
    assets = doc_path.parent / f"{doc_path.stem}{t('_dosyalar')}"
    cache: dict[str, str] = {}

    def repl(m: re.Match) -> str:
        alt, url, title = m.group(1), m.group(2).strip("<>"), m.group(3) or ""
        if base_url and not url.startswith(("data:", "http://", "https://")):
            url = urljoin(base_url, url)
        if url in cache:
            return f"![{alt}]({cache[url]}{title})"
        got = _download(url)
        if not got:
            return m.group(0)
        data, ctype = got
        assets.mkdir(parents=True, exist_ok=True)
        name = hashlib.sha1(data).hexdigest()[:12] + _image_ext(ctype, url)
        (assets / name).write_bytes(data)
        rel = f"<{assets.name}/{name}>" if " " in assets.name else f"{assets.name}/{name}"
        cache[url] = rel
        return f"![{alt}]({rel}{title})"

    return _IMG_RE.sub(repl, md)


# ---------------------------------------------------------------- yazma

def _yaml_str(s: str) -> str:
    return json.dumps(s, ensure_ascii=False)


def _starts_with_title(prep: Prepared) -> bool:
    first = next((ln.strip() for ln in prep.content.splitlines() if ln.strip()), "")
    return first.lstrip("# ").strip().casefold() == prep.title.strip().casefold()


def _header_file(prep: Prepared, now: datetime, with_meta: bool) -> str:
    dup = _starts_with_title(prep)          # içerik zaten başlıkla başlıyorsa tekrar yazma
    if not with_meta:
        if dup:
            return ""
        return f"# {prep.title}\n\n" if prep.fmt == "md" else f"{prep.title}\n\n"
    stamp = now.strftime("%Y-%m-%d %H:%M")
    if prep.fmt == "md":
        lines = ["---", f"title: {_yaml_str(prep.title)}"]
        if prep.url:
            lines.append(f"url: {_yaml_str(prep.url)}")
        lines.append(f"date: {now.isoformat(timespec='seconds')}")
        lines.append(f"type: {t({'selection': 'seçim', 'page': 'sayfa'}.get(prep.kind, 'pano'))}")
        if prep.tags:
            lines.append("tags: [" + ", ".join(_yaml_str(t) for t in prep.tags) + "]")
        lines += ["---", ""] + ([] if dup else [f"# {prep.title}", ""]) + [""]
        return "\n".join(lines)
    src = f"{t('Kaynak')}: {prep.url} — {stamp}" if prep.url else f"{t('Tarih')}: {stamp}"
    tags = f"\n{t('Etiketler')}: {', '.join(prep.tags)}" if prep.tags else ""
    if dup:
        return f"{src}{tags}\n\n"
    return f"{prep.title}\n{src}{tags}\n\n"


def _entry_append(prep: Prepared, now: datetime, content: str) -> str:
    stamp = now.strftime("%Y-%m-%d %H:%M")
    if prep.fmt == "md":
        meta = f"*{stamp}*"
        if prep.url:
            meta = f"*[{site_of(prep.url) or prep.url}]({prep.url}) — {stamp}*"
        if prep.tags:
            meta += "  " + " ".join("#" + re.sub(r"\s+", "-", t) for t in prep.tags)
        return f"\n---\n\n## {prep.title}\n\n{meta}\n\n{content.strip()}\n"
    src = f"{t('Kaynak')}: {prep.url} — {stamp}" if prep.url else f"{t('Tarih')}: {stamp}"
    tags = f"\n{t('Etiketler')}: {', '.join(prep.tags)}" if prep.tags else ""
    return f"\n{'=' * 60}\n{prep.title}\n{src}{tags}\n\n{content.strip()}\n"


def target_path(prep: Prepared, cfg: dict, now: datetime | None = None) -> Path:
    now = now or datetime.now()
    folder = config.expand(prep.folder)
    ext = "." + prep.fmt
    if prep.mode == "append":
        return folder / (safe_filename(cfg["append_file"] or t("notlar")) + ext)
    return unique_path(folder / f"{now:%Y-%m-%d} {safe_filename(prep.title)}{ext}")


def save(prep: Prepared, cfg: dict) -> Path:
    now = datetime.now()
    path = target_path(prep, cfg, now)
    path.parent.mkdir(parents=True, exist_ok=True)
    content = prep.content
    if prep.fmt == "md" and cfg["download_images"]:
        content = localize_images(content, path, prep.url)

    if prep.mode == "append":
        entry = _entry_append(prep, now, content)
        with open(path, "a", encoding="utf-8") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            if f.tell() == 0:
                entry = entry.lstrip("\n")
                if prep.fmt == "md":
                    entry = entry.removeprefix("---\n\n")
                else:
                    entry = entry.removeprefix("=" * 60 + "\n")
            f.write(entry)
            f.flush()
            fcntl.flock(f, fcntl.LOCK_UN)
    else:
        text = _header_file(prep, now, cfg["frontmatter"]) + content.strip() + "\n"
        tmp = path.with_name(f".{path.name}.tmp")
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)

    add_history(prep, path, now, content)
    return path


# ---------------------------------------------------------------- geçmiş

def add_history(prep: Prepared, path: Path, now: datetime, content: str) -> None:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    rec = {"time": now.isoformat(timespec="seconds"), "title": prep.title, "url": prep.url,
           "site": site_of(prep.url), "mode": prep.mode, "fmt": prep.fmt, "kind": prep.kind,
           "path": str(path), "tags": prep.tags, "content": content[:20000]}
    with open(config.HISTORY_PATH, "a", encoding="utf-8") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        fcntl.flock(f, fcntl.LOCK_UN)


def read_history(limit: int = 1000) -> list[dict]:
    try:
        lines = config.HISTORY_PATH.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return []
    out = []
    for line in reversed(lines[-limit:]):
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out


def process(cap: Capture, cfg: dict | None = None, mode: str | None = None) -> Path:
    """Önizlemesiz tek adımda kaydet."""
    cfg = cfg or config.load()
    return save(prepare(cap, cfg, mode), cfg)
