"""Çeviri kapsamı ve küçülebilen arayüz testleri."""
import ast
import os
import re
import tempfile
import unittest
from pathlib import Path

_TMP = tempfile.mkdtemp()
os.environ["XDG_CONFIG_HOME"] = os.path.join(_TMP, "config")
os.environ["XDG_DATA_HOME"] = os.path.join(_TMP, "data")
os.environ["XDG_RUNTIME_DIR"] = os.path.join(_TMP, "run")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.makedirs(os.environ["XDG_RUNTIME_DIR"], exist_ok=True)

from derkenar import config, core, i18n  # noqa: E402
from derkenar.capture import Capture  # noqa: E402

PKG = Path(__file__).resolve().parent.parent / "derkenar"
TURKISH = re.compile(r"[ğışçöüĞİŞÇÖÜ]")
# arayüzde her dilde kendi adıyla görünen ya da kullanıcı verisi olan metinler
ALLOWED = {"Türkçe", "Derkenar", "Derkenar — Önizleme"}


def literal_keys() -> set[str]:
    """Kaynak koddaki t("...") çağrılarının ve t(...)'ye giden liste/tuple metinlerinin hepsi."""
    keys = set()
    for path in PKG.rglob("*.py"):
        if path.name == "i18n.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "t" and node.args:
                arg = node.args[0]
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    keys.add(arg.value)
            # _combo/_check/group(...) çağrılarına verilen Türkçe etiketler
            if isinstance(node, ast.Call) and getattr(node.func, "attr", getattr(node.func, "id", "")) in ("_combo", "_check", "group"):
                for sub in ast.walk(node):
                    if isinstance(sub, ast.Constant) and isinstance(sub.value, str) and TURKISH.search(sub.value):
                        keys.add(sub.value)
    return keys


class CoverageTests(unittest.TestCase):
    def test_every_key_has_english(self):
        missing = sorted(k for k in literal_keys() if k not in i18n.EN and TURKISH.search(k))
        self.assertEqual(missing, [], "İngilizce karşılığı olmayan metinler")

    def test_english_has_no_turkish(self):
        bad = [v for v in i18n.EN.values() if TURKISH.search(v)]
        self.assertEqual(bad, [])

    def test_resolve(self):
        old = os.environ.pop("DERKENAR_LANG", None)
        try:
            os.environ["LANG"] = "tr_TR.UTF-8"
            os.environ.pop("LANGUAGE", None); os.environ.pop("LC_ALL", None); os.environ.pop("LC_MESSAGES", None)
            self.assertEqual(i18n.resolve("auto"), "tr")
            os.environ["LANG"] = "de_DE.UTF-8"
            self.assertEqual(i18n.resolve("auto"), "en")
            self.assertEqual(i18n.resolve("tr"), "tr")
        finally:
            if old:
                os.environ["DERKENAR_LANG"] = old


class DocumentLanguageTests(unittest.TestCase):
    def tearDown(self):
        i18n.set_language("tr")

    def _cfg(self):
        c = dict(config.DEFAULTS); c["rules"] = []; c["folder"] = tempfile.mkdtemp(); c["format"] = "txt"
        return c

    def test_english_document(self):
        i18n.set_language("en")
        c = self._cfg()
        p = core.process(Capture(text="Some selected text here.", url="https://a.com/"), c, "append")
        self.assertEqual(p.name, "notes.txt")
        self.assertIn("Source: https://a.com/", p.read_text(encoding="utf-8"))
        self.assertEqual(core.localize_images("x", Path(c["folder"]) / "Doc.md"), "x")
        self.assertTrue(str(Path(c["folder"]) / "Doc_files").endswith("_files"))

    def test_turkish_document(self):
        i18n.set_language("tr")
        c = self._cfg()
        p = core.process(Capture(text="Seçili bir metin burada.", url="https://a.com/"), c, "append")
        self.assertEqual(p.name, "notlar.txt")
        self.assertIn("Kaynak: https://a.com/", p.read_text(encoding="utf-8"))


def visible_texts(root):
    from PyQt6.QtWidgets import (QAbstractButton, QComboBox, QGroupBox, QLabel, QLineEdit,
                                 QListWidget, QTableWidget)
    out = []
    for w in [root] + root.findChildren(object):
        if isinstance(w, QLabel):
            out.append(re.sub(r"<[^>]+>", "", w.text()))
        elif isinstance(w, QAbstractButton):
            out.append(w.text())
        elif isinstance(w, QGroupBox):
            out.append(w.title())
        elif isinstance(w, QLineEdit):
            out.append(w.placeholderText())
        elif isinstance(w, QComboBox):
            out += [w.itemText(i) for i in range(w.count())]
        elif isinstance(w, QListWidget):
            out += [w.item(i).toolTip() for i in range(w.count())]
        elif isinstance(w, QTableWidget):
            out += [w.horizontalHeaderItem(i).text() for i in range(w.columnCount())]
    return [x for x in out if x and x not in ALLOWED]


class UiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PyQt6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def tearDown(self):
        i18n.set_language("tr")

    def _window(self, lang):
        from derkenar.ui.app import Controller
        from derkenar.ui.main_window import MainWindow
        i18n.set_language(lang)
        config.HISTORY_PATH.unlink(missing_ok=True)   # kullanıcı verisi (kayıt başlıkları) ölçüme karışmasın
        return MainWindow(Controller())

    def test_english_ui_has_no_turkish(self):
        w = self._window("en")
        bad = [x for x in visible_texts(w) if TURKISH.search(x)]
        self.assertEqual(bad, [])

    def test_english_tray_menu(self):
        from PyQt6.QtWidgets import QMenu
        from derkenar.ui.app import Controller, Tray
        i18n.set_language("en")
        tray = Tray(Controller(), self.app)
        texts = [a.text() for m in [tray.menu] + tray.menu.findChildren(QMenu) for a in m.actions()]
        bad = [x for x in texts if TURKISH.search(x) and x not in ALLOWED]
        self.assertEqual(bad, [])
        self.assertIn("Quit", texts)

    def test_turkish_ui(self):
        w = self._window("tr")
        self.assertIn("Ayarlar", visible_texts(w))

    def test_default_size_is_smaller(self):
        from derkenar.ui.main_window import DEFAULT_SIZE
        from derkenar.ui.preview_dialog import DEFAULT_SIZE as PREVIEW_SIZE
        self.assertAlmostEqual(DEFAULT_SIZE.width() * DEFAULT_SIZE.height() / (1000 * 660), 0.49, delta=0.05)  # her kenar ~%70
        self.assertLessEqual(PREVIEW_SIZE.width(), 760 * 0.72)
        w = self._window("tr")
        self.assertEqual((w.width(), w.height()), (DEFAULT_SIZE.width(), DEFAULT_SIZE.height()))

    def test_shrinks_and_adapts(self):
        from PyQt6.QtCore import Qt
        w = self._window("tr")
        w.show()
        w.resize(w.minimumSize())
        self.app.processEvents()
        self.assertLessEqual(w.width(), 400)          # gerçekten bu kadar küçülebiliyor
        self.assertLessEqual(w.nav.width(), 50)       # sol menü simgelere indi
        from derkenar.ui.main_window import HistoryPage
        page = w.findChild(HistoryPage)
        self.assertEqual(page.split.orientation(), Qt.Orientation.Vertical)
        w.resize(1000, 660)
        self.app.processEvents()
        self.assertGreater(w.nav.width(), 100)
        self.assertEqual(page.split.orientation(), Qt.Orientation.Horizontal)
        w.hide()


if __name__ == "__main__":
    unittest.main()
