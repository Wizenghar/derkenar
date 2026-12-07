"""HTML temizleme ve Markdown / sade metin dönüşümü."""

from __future__ import annotations

import re
import warnings
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

warnings.filterwarnings("ignore", module="urllib3")

from bs4 import BeautifulSoup, Comment, NavigableString, Tag  # noqa: E402
from markdownify import markdownify  # noqa: E402

REMOVE_TAGS = ["script", "style", "noscript", "iframe", "form", "input", "button", "select",
               "textarea", "svg", "canvas", "template", "link", "meta", "object", "embed"]
BLOCK_TAGS = {"p", "div", "section", "article", "main", "header", "footer", "aside", "nav",
              "blockquote", "pre", "figure", "figcaption", "table", "tr", "ul", "ol", "dl",
              "dt", "dd", "hr", "address", "details", "summary"}
HEADING_TAGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
TRACKING_PREFIXES = ("utm_", "fbclid", "gclid", "mc_cid", "mc_eid", "igshid", "yclid", "_hsenc", "_hsmi")


def strip_tracking(url: str) -> str:
    try:
        parts = urlsplit(url)
    except ValueError:
        return url
    if not parts.query:
        return url
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
             if not k.lower().startswith(TRACKING_PREFIXES)]
    return urlunsplit(parts._replace(query=urlencode(query)))


def _soup(html: str) -> BeautifulSoup:
    return BeautifulSoup(html, "lxml")


def clean_html(html: str, base_url: str = "") -> str:
    """Seçim/ham sayfa HTML'inden betik, stil, form vb. öğeleri atar; bağlantıları düzeltir."""
    soup = _soup(html)
    for tag in soup.find_all(REMOVE_TAGS):
        tag.decompose()
    for c in soup.find_all(string=lambda s: isinstance(s, Comment)):
        c.extract()
    # gizli öğeler (önce topla, sonra sil: silinen öğenin alt öğeleri tekrar işlenmesin)
    hidden = [t for t in soup.find_all(True)
              if t.has_attr("hidden") or t.get("aria-hidden") == "true"
              or "display:none" in (t.get("style") or "").replace(" ", "").lower()]
    for tag in hidden:
        if not tag.decomposed:
            tag.decompose()
    for tag in soup.find_all(True):
        for attr in ("href", "src"):
            if tag.has_attr(attr):
                val = tag[attr].strip()
                if base_url and not val.startswith(("data:", "#", "mailto:", "javascript:")):
                    val = urljoin(base_url, val)
                tag[attr] = strip_tracking(val)
        if tag.name == "img" and not tag.get("src"):
            # tembel yüklenen görseller
            for alt in ("data-src", "data-original", "data-lazy-src"):
                if tag.get(alt):
                    tag["src"] = urljoin(base_url, tag[alt]) if base_url else tag[alt]
                    break
        if tag.name == "a" and str(tag.get("href", "")).startswith("javascript:"):
            del tag["href"]
    body = soup.body or soup
    return body.decode_contents() if isinstance(body, Tag) else str(body)


def extract_article(html: str, url: str = "") -> str | None:
    """Sayfanın ana içeriğini (menü, reklam, yorum, footer olmadan) HTML olarak döndürür."""
    import trafilatura

    result = trafilatura.extract(
        html, url=url or None, output_format="html", include_formatting=True,
        include_links=True, include_images=True, include_tables=True, include_comments=False,
    )
    if not result:
        return None
    return clean_html(result, url)


def page_title(html: str) -> str:
    try:
        import trafilatura

        meta = trafilatura.extract_metadata(html)
        if meta and meta.title:
            return meta.title.strip()
    except Exception:
        pass
    soup = _soup(html)
    if soup.title and soup.title.string:
        return soup.title.string.strip()
    h1 = soup.find("h1")
    return h1.get_text(" ", strip=True) if h1 else ""


def first_heading(html: str) -> str:
    h = _soup(html).find(list(HEADING_TAGS))
    return h.get_text(" ", strip=True) if h else ""


def _tidy(text: str) -> str:
    lines = [ln.rstrip() for ln in text.replace("\r\n", "\n").replace("\xa0", " ").split("\n")]
    text = "\n".join(lines)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip() + "\n"


def to_markdown(html: str) -> str:
    md = markdownify(html, heading_style="ATX", bullets="-", strip=["span", "font"],
                     escape_underscores=False, escape_misc=False)
    # boş bağlantı ve görselleri temizle
    md = re.sub(r"\[\s*\]\([^)]*\)", "", md)
    return _tidy(md)


def to_plain_text(html: str) -> str:
    """Biçim işaretleri olmadan, okunur paragraflar halinde düz metin üretir."""
    soup = _soup(html)
    for img in soup.find_all(["img", "picture", "video", "audio", "source"]):
        img.decompose()
    for br in soup.find_all("br"):
        br.replace_with(NavigableString("\n"))
    for li in soup.find_all("li"):
        li.insert(0, NavigableString("• "))
        li.insert_before(NavigableString("\n"))
        li.insert_after(NavigableString("\n"))
    for cell in soup.find_all(["td", "th"]):
        cell.insert_after(NavigableString("\t"))
    for tag in soup.find_all(BLOCK_TAGS | HEADING_TAGS | {"li"}):
        tag.insert_before(NavigableString("\n\n" if tag.name not in {"tr", "li"} else "\n"))
        tag.insert_after(NavigableString("\n\n" if tag.name not in {"tr", "li"} else "\n"))
    text = soup.get_text()
    # satır içi boşlukları sadeleştir
    out = []
    for line in text.split("\n"):
        line = re.sub(r"[ \t\xa0]+", " ", line).strip()
        out.append(line)
    text = "\n".join(out)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"(• [^\n]*)\n\n(?=• )", r"\1\n", text)  # liste öğelerini bitiştir
    return _tidy(text)


def text_to_html(text: str) -> str:
    """Düz metni paragraflara bölünmüş basit HTML'e çevirir (HTML'i olmayan seçimler için)."""
    from html import escape

    paras = re.split(r"\n\s*\n", text.strip())
    return "".join("<p>" + escape(p).replace("\n", "<br>") + "</p>" for p in paras if p.strip())


def render(html: str, fmt: str) -> str:
    return to_markdown(html) if fmt == "md" else to_plain_text(html)
