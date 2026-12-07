import io
import json
import os
import struct
import tempfile
import unittest
from pathlib import Path
from unittest import mock

# testler gerçek ayar/geçmiş dosyalarına dokunmasın
_TMP = tempfile.mkdtemp()
os.environ["XDG_CONFIG_HOME"] = os.path.join(_TMP, "config")
os.environ["XDG_DATA_HOME"] = os.path.join(_TMP, "data")
os.environ["XDG_RUNTIME_DIR"] = os.path.join(_TMP, "run")
os.makedirs(os.environ["XDG_RUNTIME_DIR"], exist_ok=True)

from derkenar import config, convert, core, i18n, native_host  # noqa: E402
from derkenar.capture import Capture  # noqa: E402


def setUpModule():
    i18n.set_language("tr")

ARTICLE = """<html><head><title>Örnek Haber | Site</title></head><body>
<nav><a href="/">Ana sayfa</a> <a href="/spor">Spor</a> MENÜMETNİ</nav>
<article><h1>Büyük Başlık</h1>
<p>""" + "Bu, makalenin ilk paragrafıdır ve yeterince uzun olmalıdır. " * 12 + """</p>
<h2>Alt Başlık</h2>
<p>""" + "İkinci paragrafta <a href='/link?utm_source=x&id=5'>bir bağlantı</a> ve <b>kalın</b> yazı var. " * 10 + """</p>
<ul><li>Birinci madde</li><li>İkinci madde</li></ul>
<img src="/resim.png" alt="resim">
</article>
<aside>REKLAMMETNİ</aside>
<footer>FOOTERMETNİ Telif hakkı</footer>
<script>var gizli = 1;</script>
</body></html>"""


def cfg(**kw):
    c = dict(config.DEFAULTS)
    c["rules"] = []
    c["folder"] = kw.pop("folder", tempfile.mkdtemp())
    c.update(kw)
    return c


class ConvertTests(unittest.TestCase):
    def test_article_clean_removes_boilerplate(self):
        html = convert.extract_article(ARTICLE, "https://ornek.com/haber")
        md = convert.to_markdown(html)
        self.assertIn("Alt Başlık", md)
        for junk in ("MENÜMETNİ", "REKLAMMETNİ", "FOOTERMETNİ", "gizli"):
            self.assertNotIn(junk, md)
        self.assertIn("https://ornek.com/link?id=5", md)      # mutlak adres, utm temizlendi
        self.assertNotIn("utm_source", md)

    def test_markdown_keeps_structure(self):
        md = convert.to_markdown("<h2>Başlık</h2><p>a <b>kalın</b> <a href='https://x.com'>l</a></p><ul><li>m</li></ul>")
        self.assertIn("## Başlık", md)
        self.assertIn("**kalın**", md)
        self.assertIn("[l](https://x.com)", md)
        self.assertIn("- m", md)

    def test_plain_text_has_no_markup(self):
        html = convert.extract_article(ARTICLE, "https://ornek.com/haber")
        txt = convert.to_plain_text(html)
        for mark in ("#", "**", "](", "<", "resim.png"):
            self.assertNotIn(mark, txt)
        self.assertIn("Alt Başlık\n\n", txt)
        self.assertIn("• Birinci madde\n• İkinci madde", txt)

    def test_selection_cleaning(self):
        html = convert.clean_html('<p>Merhaba <script>x()</script><span style="display:none">GİZLİ</span>dünya</p>'
                                  '<a href="/a">bağ</a>', "https://site.org/yol/")
        self.assertNotIn("x()", html)
        self.assertNotIn("GİZLİ", html)
        self.assertIn('href="https://site.org/a"', html)

    def test_nested_hidden_elements(self):
        html = convert.clean_html('<div hidden><p aria-hidden="true"><span style="display: none">x</span></p></div><p>görünür</p>')
        self.assertIn("görünür", html)
        self.assertNotIn("x</span>", html)

    def test_raw_mode_keeps_everything(self):
        c = cfg(clean="ham")
        prep = core.prepare(Capture(html=ARTICLE, url="https://ornek.com/h", kind="page"), c, "file")
        self.assertIn("MENÜMETNİ", prep.content)
        self.assertNotIn("gizli", prep.content)


class RuleTests(unittest.TestCase):
    rules = [{"site": "wikipedia.org", "folder": "~/Vikipedi"},
             {"site": "tr.wikipedia.org", "folder": "~/TrVikipedi"},
             {"site": "https://www.github.com/", "folder": "~/Kod"}]

    def test_match(self):
        self.assertEqual(core.match_rule("https://en.wikipedia.org/wiki/X", self.rules), "~/Vikipedi")
        self.assertEqual(core.match_rule("https://tr.wikipedia.org/wiki/X", self.rules), "~/TrVikipedi")
        self.assertEqual(core.match_rule("https://github.com/a/b", self.rules), "~/Kod")
        self.assertIsNone(core.match_rule("https://notwikipedia.org/", self.rules))
        self.assertIsNone(core.match_rule("", self.rules))

    def test_rule_routes_save(self):
        target = tempfile.mkdtemp()
        c = cfg(rules=[{"site": "ornek.com", "folder": target}])
        path = core.process(Capture(html=ARTICLE, url="https://www.ornek.com/h", kind="page"), c, "file")
        self.assertEqual(path.parent, Path(target))


class WriterTests(unittest.TestCase):
    def test_safe_filename(self):
        self.assertEqual(core.safe_filename('Ağ/Çözüm: "test"?'), "Ağ Çözüm test")
        self.assertEqual(core.safe_filename("   "), "Kayıt")
        self.assertLessEqual(len(core.safe_filename("uzun " * 100)), 120)

    def test_file_mode_and_numbering(self):
        c = cfg()
        cap = Capture(html="<p>Merhaba dünya, bu bir seçimdir.</p>", url="https://a.com/x", title="Aynı Başlık")
        p1 = core.process(cap, c, "file")
        p2 = core.process(cap, c, "file")
        self.assertNotEqual(p1, p2)
        self.assertTrue(p2.name.endswith("Aynı Başlık (2).md"))
        text = p1.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\ntitle: \"Aynı Başlık\"\nurl: \"https://a.com/x\""))
        self.assertIn("Merhaba dünya", text)

    def test_page_title_prefers_h1_without_duplicate(self):
        c = cfg()
        page = ARTICLE.replace("<title>Örnek Haber | Site</title>", "<title>Büyük Başlık - Site</title>")
        p = core.process(Capture(html=page, url="https://ornek.com/h", kind="page"), c, "file")
        self.assertTrue(p.name.endswith("Büyük Başlık.md"))
        self.assertEqual(p.read_text(encoding="utf-8").count("# Büyük Başlık"), 1)

    def test_txt_header(self):
        c = cfg(format="txt")
        p = core.process(Capture(text="Düz metin seçimi burada.", url="https://a.com/"), c, "file")
        self.assertEqual(p.suffix, ".txt")
        lines = p.read_text(encoding="utf-8").splitlines()
        self.assertTrue(any(ln.startswith("Kaynak: https://a.com/") for ln in lines[:2]))

    def test_append_mode(self):
        c = cfg(append_file="notlarım")
        core.process(Capture(text="Birinci kayıt metni.", title="Bir"), c, "append")
        path = core.process(Capture(text="İkinci kayıt metni.", title="İki"), c, "append")
        self.assertEqual(path.name, "notlarım.md")
        text = path.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("## Bir"))
        self.assertIn("\n---\n\n## İki", text)
        self.assertEqual(text.count("## "), 2)

    def test_clipboard_forces_append(self):
        c = cfg()
        prep = core.prepare(Capture(text="pano içeriği burada", kind="clipboard", source="clipboard"), c, "file")
        self.assertEqual(prep.mode, "append")

    def test_tags_and_history(self):
        c = cfg()
        prep = core.prepare(Capture(text="Etiketli içerik.", title="Etiket"), c, "file")
        prep.tags = ["iş", "okunacak"]
        path = core.save(prep, c)
        self.assertIn('tags: ["iş", "okunacak"]', path.read_text(encoding="utf-8"))
        hist = core.read_history()
        self.assertEqual(hist[0]["title"], "Etiket")
        self.assertEqual(hist[0]["path"], str(path))

    def test_localize_images(self):
        folder = Path(tempfile.mkdtemp())
        doc = folder / "Belge.md"
        png = b"\x89PNG\r\n\x1a\n" + b"0" * 20
        with mock.patch.object(core, "_download", side_effect=lambda u: (png, "image/png") if "ok" in u else None):
            md = core.localize_images("![a](https://x.com/ok.png) ![b](https://x.com/eksik.png) ![c](/ok2.png)",
                                      doc, "https://x.com/sayfa")
        self.assertIn("![a](Belge_dosyalar/", md)
        self.assertIn("![b](https://x.com/eksik.png)", md)       # inmeyen görsel olduğu gibi kalır
        self.assertEqual(len(list((folder / "Belge_dosyalar").iterdir())), 1)  # aynı içerik tek dosya

    def test_data_uri_image(self):
        data = core._download("data:image/png;base64,iVBORw0KGgo=")
        self.assertEqual(data[1], "image/png")
        self.assertIsNone(core._download("data:text/html,<b>x</b>"))


class ConfigTests(unittest.TestCase):
    def test_roundtrip(self):
        c = dict(config.DEFAULTS)
        c.update(folder='~/Belgeler/"Not"lar', preview=True, clipboard_min_length=5,
                 rules=[{"site": "a.com", "folder": "~/A"}])
        config.save(c)
        loaded = config.load()
        self.assertEqual(loaded["folder"], '~/Belgeler/"Not"lar')
        self.assertTrue(loaded["preview"])
        self.assertEqual(loaded["rules"], [{"site": "a.com", "folder": "~/A"}])


class NativeHostTests(unittest.TestCase):
    def _encode(self, msg):
        data = json.dumps(msg).encode()
        return struct.pack("=I", len(data)) + data

    def test_protocol_roundtrip(self):
        buf = io.BytesIO(self._encode({"cmd": "ping"}))
        self.assertEqual(native_host.read_message(buf), {"cmd": "ping"})
        self.assertIsNone(native_host.read_message(buf))
        out = io.BytesIO()
        native_host.write_message(out, {"ok": True, "path": "ğ"})
        raw = out.getvalue()
        (n,) = struct.unpack("=I", raw[:4])
        self.assertEqual(json.loads(raw[4:4 + n]), {"ok": True, "path": "ğ"})

    def test_save_without_tray(self):
        folder = tempfile.mkdtemp()
        c = cfg(folder=folder)
        config.save(c)
        reply = native_host.handle({"cmd": "save", "mode": "file",
                                    "capture": {"html": ARTICLE, "url": "https://ornek.com/h", "kind": "page"}})
        self.assertTrue(reply["ok"], reply)
        self.assertTrue(Path(reply["path"]).exists())
        self.assertIn("Büyük Başlık", Path(reply["path"]).read_text(encoding="utf-8"))

    def test_empty_capture(self):
        reply = native_host.handle({"cmd": "save", "capture": {"kind": "page"}})
        self.assertFalse(reply["ok"])


if __name__ == "__main__":
    unittest.main()
