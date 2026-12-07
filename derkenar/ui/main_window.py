"""Ana pencere: Kayıtlar, Ayarlar, Site kuralları, Kısayollar.

Pencere küçüldükçe düzen uyarlanır: dar genişlikte sol menü simgelere iner, Kayıtlar
sayfasında önizleme tablonun altına geçer ve ikincil sütunlar gizlenir; diğer sayfalar
kaydırılabilir.
"""

from __future__ import annotations

import shutil
import subprocess
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import QSize, Qt, QUrl
from PyQt6.QtGui import QDesktopServices, QFont, QIcon
from PyQt6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QFileDialog, QFormLayout,
                             QFrame, QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                             QListWidget, QListWidgetItem, QMainWindow, QPushButton, QScrollArea,
                             QSizePolicy, QSpinBox, QSplitter, QStackedWidget, QTableWidget,
                             QTableWidgetItem, QTextBrowser, QToolButton, QVBoxLayout, QWidget)

from .. import APP_NAME, config, core, i18n
from ..i18n import t
from .app import Controller, open_path, show_in_folder

DEFAULT_SIZE = QSize(700, 460)        # önceki 1000x660 boyutunun ~%70'i
MINIMUM_SIZE = QSize(380, 300)
COMPACT_WIDTH = 620                   # bunun altında sol menü sadece simge
STACK_WIDTH = 640                     # Kayıtlar sayfası bunun altında dikey düzene geçer

SHORTCUTS = [
    ("derkenar-file.desktop", "Seçimi ayrı dosyaya kaydet", "Meta+S"),
    ("derkenar-append.desktop", "Seçimi tek dosyaya ekle", "Meta+Shift+S"),
]


# ---------------------------------------------------------------- yardımcılar

def page_header(title: str, subtitle: str = "") -> QWidget:
    w = QWidget()
    lay = QVBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 6)
    lay.setSpacing(2)
    lbl = QLabel(title)
    f = lbl.font()
    f.setPointSizeF(f.pointSizeF() * 1.3)
    f.setWeight(QFont.Weight.DemiBold)
    lbl.setFont(f)
    lay.addWidget(lbl)
    if subtitle:
        lay.addWidget(hint_label(subtitle))
    return w


def wrapping_label(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setWordWrap(True)
    lbl.setMinimumWidth(60)
    return lbl


def hint_label(text: str) -> QLabel:
    lbl = wrapping_label(text)
    lbl.setEnabled(False)
    return lbl


class WrapCheck(QWidget):
    """Metni dar pencerede alt satıra kayan onay kutusu (QCheckBox metni kaydırmaz)."""

    def __init__(self, text: str):
        super().__init__()
        self.box = QCheckBox()
        self.label = wrapping_label(text)
        self.label.setBuddy(self.box)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.box, 0, Qt.AlignmentFlag.AlignTop)
        lay.addWidget(self.label, 1)
        self.label.mousePressEvent = lambda _e: self.box.isEnabled() and self.box.toggle()


def compact_form(parent=None) -> QFormLayout:
    form = QFormLayout(parent)
    form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
    form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
    return form


def shrinkable_combo() -> QComboBox:
    c = QComboBox()
    c.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    c.setMinimumContentsLength(10)
    return c


def scrollable(page: QWidget) -> QScrollArea:
    area = QScrollArea()
    area.setWidget(page)
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    return area


def folder_picker(edit: QLineEdit, parent: QWidget) -> QWidget:
    row = QWidget()
    lay = QHBoxLayout(row)
    lay.setContentsMargins(0, 0, 0, 0)
    btn = QToolButton(icon=QIcon.fromTheme("folder-open"))
    btn.setToolTip(t("Klasör seç"))
    edit.setMinimumWidth(60)

    def pick():
        d = QFileDialog.getExistingDirectory(parent, t("Klasör seç"), str(config.expand(edit.text())))
        if d:
            edit.setText(d.replace(str(Path.home()), "~", 1))
            edit.editingFinished.emit()

    btn.clicked.connect(pick)
    lay.addWidget(edit, 1)
    lay.addWidget(btn)
    return row


# ---------------------------------------------------------------- Kayıtlar

class HistoryPage(QWidget):
    def __init__(self, ctl: Controller):
        super().__init__()
        self.ctl = ctl
        self.records: list[dict] = []

        self.search = QLineEdit()
        self.search.setPlaceholderText(t("Kayıtlarda ara (başlık, site, içerik)…"))
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(80)
        self.search.addAction(QIcon.fromTheme("search"), QLineEdit.ActionPosition.LeadingPosition)
        self.search.textChanged.connect(self._fill)
        refresh = QToolButton(icon=QIcon.fromTheme("view-refresh"))
        refresh.setToolTip(t("Yenile"))
        refresh.clicked.connect(self.reload)
        open_folder = QToolButton(icon=QIcon.fromTheme("folder-open"))
        open_folder.setText(t("Kayıt klasörü"))
        open_folder.setToolTip(t("Kayıt klasörü"))
        open_folder.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        open_folder.clicked.connect(lambda: open_path(config.expand(self.ctl.cfg["folder"])))
        self.open_folder = open_folder
        top = QHBoxLayout()
        top.addWidget(self.search, 1)
        top.addWidget(refresh)
        top.addWidget(open_folder)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels([t("Başlık"), t("Site"), t("Tarih"), t("Tür")])
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.setWordWrap(False)
        self.table.setMinimumSize(120, 80)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for i in (1, 2, 3):
            hh.setSectionResizeMode(i, QHeaderView.ResizeMode.ResizeToContents)
        self.table.itemSelectionChanged.connect(self._show_selected)
        self.table.doubleClicked.connect(lambda _i: self._open_file())

        # önizleme paneli
        self.p_title = wrapping_label("")
        f = self.p_title.font()
        f.setPointSizeF(f.pointSizeF() * 1.1)
        f.setWeight(QFont.Weight.DemiBold)
        self.p_title.setFont(f)
        self.p_meta = wrapping_label("")
        self.p_meta.setOpenExternalLinks(True)
        self.p_meta.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        self.browser = QTextBrowser()
        self.browser.setOpenExternalLinks(True)
        self.browser.setFrameShape(QFrame.Shape.NoFrame)
        self.browser.setMinimumSize(100, 60)
        self.btn_open = QPushButton(QIcon.fromTheme("document-open"), t("Dosyayı aç"))
        self.btn_open.clicked.connect(self._open_file)
        self.btn_show = QPushButton(QIcon.fromTheme("folder-open"), t("Klasörde göster"))
        self.btn_show.clicked.connect(self._show_folder)
        btns = QHBoxLayout()
        btns.addWidget(self.btn_open)
        btns.addWidget(self.btn_show)
        btns.addStretch(1)
        right = QWidget()
        self.right_layout = QVBoxLayout(right)
        self.right_layout.setContentsMargins(10, 0, 0, 0)
        self.right_layout.addWidget(self.p_title)
        self.right_layout.addWidget(self.p_meta)
        self.right_layout.addWidget(self.browser, 1)
        self.right_layout.addLayout(btns)

        self.empty = hint_label(t("Henüz kayıt yok.\n\nBir metni seçip Meta+S'ye basın ya da tarayıcıda "
                                  "Alt+Shift+S ile sayfanın tamamını kaydedin."))
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.split = QSplitter(Qt.Orientation.Horizontal)
        self.split.setChildrenCollapsible(False)
        self.split.addWidget(self.table)
        self.split.addWidget(right)
        self.split.setStretchFactor(0, 3)
        self.split.setStretchFactor(1, 2)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(page_header(t("Kayıtlar"), t("Son kaydettikleriniz. Çift tıklayarak dosyayı açabilirsiniz.")))
        lay.addLayout(top)
        lay.addWidget(self.split, 1)
        lay.addWidget(self.empty, 1)

        ctl.saved.connect(self._on_saved)
        self.reload()

    # dar/geniş düzen
    def resizeEvent(self, e):
        super().resizeEvent(e)
        w = self.width()
        orient = Qt.Orientation.Horizontal if w >= STACK_WIDTH else Qt.Orientation.Vertical
        if self.split.orientation() != orient:
            self.split.setOrientation(orient)
            self.right_layout.setContentsMargins(*((10, 0, 0, 0) if orient == Qt.Orientation.Horizontal else (0, 6, 0, 0)))
            total = w if orient == Qt.Orientation.Horizontal else self.split.height()
            self.split.setSizes([int(total * 0.58), int(total * 0.42)])
        narrow = self.table.width() < 430
        self.table.setColumnHidden(1, narrow)
        self.table.setColumnHidden(3, narrow or self.table.width() < 520)
        self.open_folder.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly if w < 460
                                            else Qt.ToolButtonStyle.ToolButtonTextBesideIcon)

    def _on_saved(self, _path: str) -> None:
        self.reload()

    def reload(self) -> None:
        self.records = core.read_history()
        self._fill()

    def _fill(self) -> None:
        q = self.search.text().strip().lower()
        rows = [r for r in self.records
                if not q or q in (r.get("title", "") + " " + r.get("site", "") + " "
                                  + r.get("content", "") + " " + " ".join(r.get("tags", []))).lower()]
        self.table.setRowCount(0)
        for r in rows:
            i = self.table.rowCount()
            self.table.insertRow(i)
            try:
                when = datetime.fromisoformat(r["time"]).strftime("%d.%m.%Y %H:%M" if i18n.current() == "tr" else "%Y-%m-%d %H:%M")
            except (KeyError, ValueError):
                when = ""
            kind = t({"selection": "Seçim", "page": "Sayfa", "clipboard": "Pano"}.get(r.get("kind"), "Seçim"))
            mode = t("Ayrı dosya") if r.get("mode") == "file" else t("Eklendi")
            title = QTableWidgetItem(r.get("title", ""))
            title.setIcon(QIcon.fromTheme("text-markdown" if r.get("fmt") == "md" else "text-plain"))
            title.setData(Qt.ItemDataRole.UserRole, r)
            title.setToolTip(f"{r.get('title', '')}\n{r.get('path', '')}")
            for col, item in enumerate([title, QTableWidgetItem(r.get("site", "") or "—"),
                                        QTableWidgetItem(when), QTableWidgetItem(f"{kind} · {mode}")]):
                self.table.setItem(i, col, item)
        has = bool(self.records)
        self.split.setVisible(has)
        self.empty.setVisible(not has)
        if rows:
            self.table.selectRow(0)
        else:
            self._clear_preview()

    def _current(self) -> dict | None:
        items = self.table.selectedItems()
        return items[0].data(Qt.ItemDataRole.UserRole) if items else None

    def _clear_preview(self) -> None:
        self.p_title.clear()
        self.p_meta.clear()
        self.browser.clear()
        self.btn_open.setEnabled(False)
        self.btn_show.setEnabled(False)

    def _show_selected(self) -> None:
        r = self._current()
        if not r:
            self._clear_preview()
            return
        self.p_title.setText(r.get("title", ""))
        parts = []
        if r.get("url"):
            parts.append(f"<a href='{r['url']}'>{r.get('site') or r['url']}</a>")
        parts.append(Path(r.get("path", "")).name)
        if r.get("tags"):
            parts.append(" ".join("#" + tag for tag in r["tags"]))
        self.p_meta.setText("  ·  ".join(parts))
        content = r.get("content", "")
        if r.get("fmt") == "md":
            self.browser.setMarkdown(content)
        else:
            self.browser.setPlainText(content)
        exists = Path(r.get("path", "")).exists()
        self.btn_open.setEnabled(exists)
        self.btn_show.setEnabled(exists)

    def _open_file(self) -> None:
        r = self._current()
        if r and Path(r.get("path", "")).exists():
            open_path(r["path"])

    def _show_folder(self) -> None:
        r = self._current()
        if r:
            show_in_folder(r["path"])


# ---------------------------------------------------------------- Ayarlar

class SettingsPage(QWidget):
    def __init__(self, ctl: Controller):
        super().__init__()
        self.ctl = ctl
        cfg = ctl.cfg

        self.folder = QLineEdit(cfg["folder"])
        self.folder.editingFinished.connect(self._folder_changed)
        self.append_file = QLineEdit(cfg["append_file"])
        self.append_file.setPlaceholderText(t("notlar"))
        self.append_file.setMinimumWidth(60)
        self.append_file.editingFinished.connect(self._append_changed)
        g1 = QGroupBox(t("Kayıt yeri"))
        f1 = compact_form(g1)
        f1.addRow(t("Varsayılan klasör:"), folder_picker(self.folder, self))
        f1.addRow(t("Ekleme dosyası:"), self.append_file)
        f1.addRow(hint_label(t("Tek dosyaya ekleme modunda kayıtlar bu dosyaya (.md veya .txt) eklenir. "
                               "Siteye özel klasörler için Site kuralları sayfasına bakın.")))

        self.mode = self._combo([("Ayrı dosya", "file"), ("Tek dosyaya ekle", "append")], cfg["default_mode"], "default_mode")
        self.fmt = self._combo([("Markdown (.md): başlık, liste ve bağlantılar korunur", "md"),
                                ("Sade metin (.txt): biçim işaretleri olmadan", "txt")], cfg["format"], "format")
        self.clean = self._combo([("Temiz: menü, reklam, yorum ve footer atılır", "temiz"),
                                  ("Ham: sayfadaki tüm metin", "ham")], cfg["clean"], "clean")
        g2 = QGroupBox(t("Kayıt biçimi"))
        f2 = compact_form(g2)
        f2.addRow(t("Varsayılan kayıt şekli:"), self.mode)
        f2.addRow(t("Biçim:"), self.fmt)
        f2.addRow(t("Sayfa içeriği:"), self.clean)

        self._check_rows: dict[str, WrapCheck] = {}
        self.frontmatter = self._check("Belgeye kaynak bilgisi ekle (başlık, adres, tarih)", "frontmatter")
        self.preview = self._check("Kaydetmeden önce önizleme penceresi göster", "preview")
        self.preview_clip = self._check("Pano kayıtlarında da önizleme göster", "preview_on_clipboard")
        self.images = self._check("Görselleri yerel klasöre indir (sadece Markdown)", "download_images")
        g3 = QGroupBox(t("Seçenekler"))
        v3 = QVBoxLayout(g3)
        for key in ("frontmatter", "preview", "preview_on_clipboard", "download_images"):
            v3.addWidget(self._check_rows[key])

        self.watch = self._check("Pano izlemeyi aç: her Ctrl+C ekleme dosyasına anında yazılır", "clipboard_watch")
        self.minlen = QSpinBox()
        self.minlen.setRange(1, 10000)
        self.minlen.setSuffix(t(" karakter"))
        self.minlen.setValue(cfg["clipboard_min_length"])
        self.minlen.valueChanged.connect(lambda v: ctl.update(clipboard_min_length=v))
        g4 = QGroupBox(t("Pano izleme"))
        f4 = compact_form(g4)
        f4.addRow(self._check_rows["clipboard_watch"])
        f4.addRow(t("Bundan kısa kopyaları atla:"), self.minlen)
        f4.addRow(hint_label(t("Parola yöneticilerinden (KeePassXC vb.) yapılan kopyalamalar hiçbir zaman kaydedilmez.")))

        self.language = self._combo(i18n.LANGUAGES, cfg["language"], "language")
        g5 = QGroupBox(t("Görünüm"))
        f5 = compact_form(g5)
        f5.addRow(t("Dil:"), self.language)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(page_header(t("Ayarlar"), t("Değişiklikler anında kaydedilir.")))
        for g in (g1, g2, g3, g4, g5):
            lay.addWidget(g)
        lay.addStretch(1)
        ctl.settings_changed.connect(self._sync)
        self._check_rows["preview_on_clipboard"].setEnabled(cfg["preview"])

    def _folder_changed(self) -> None:
        self.ctl.update(folder=self.folder.text().strip() or config.DEFAULTS["folder"])

    def _append_changed(self) -> None:
        name = self.append_file.text().strip()
        self.ctl.update(append_file=core.safe_filename(name) if name else "")

    def _check(self, label, key) -> QCheckBox:
        row = WrapCheck(t(label))
        self._check_rows[key] = row
        c = row.box
        c.setChecked(self.ctl.cfg[key])
        c.toggled.connect(lambda v: self.ctl.update(**{key: v}))
        return c

    def _combo(self, items, current, key) -> QComboBox:
        c = shrinkable_combo()
        for label, value in items:
            # dil adları (Türkçe, English) her dilde kendi adıyla gösterilir
            c.addItem(label if key == "language" and value != "auto" else t(label), value)
            c.setItemData(c.count() - 1, c.itemText(c.count() - 1), Qt.ItemDataRole.ToolTipRole)
        c.setCurrentIndex(max(0, c.findData(current)))
        c.currentIndexChanged.connect(lambda _i: self.ctl.update(**{key: c.currentData()}))
        return c

    def _sync(self, cfg: dict) -> None:
        combos = {"default_mode": self.mode, "format": self.fmt, "clean": self.clean, "language": self.language}
        for key, combo in combos.items():
            if combo.currentData() != cfg[key]:
                combo.blockSignals(True)
                combo.setCurrentIndex(combo.findData(cfg[key]))
                combo.blockSignals(False)
        checks = {"frontmatter": self.frontmatter, "preview": self.preview,
                  "preview_on_clipboard": self.preview_clip, "download_images": self.images,
                  "clipboard_watch": self.watch}
        for key, box in checks.items():
            if box.isChecked() != cfg[key]:
                box.blockSignals(True)
                box.setChecked(cfg[key])
                box.blockSignals(False)
        self._check_rows["preview_on_clipboard"].setEnabled(cfg["preview"])
        if not self.folder.hasFocus():
            self.folder.setText(cfg["folder"])


# ---------------------------------------------------------------- Site kuralları

class RulesPage(QWidget):
    def __init__(self, ctl: Controller):
        super().__init__()
        self.ctl = ctl
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels([t("Site (alan adı)"), t("Klasör")])
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.setColumnWidth(0, 170)
        self.table.setAlternatingRowColors(True)
        self.table.setMinimumHeight(110)
        for rule in ctl.cfg["rules"]:
            self._add_row(rule["site"], rule["folder"])
        self.table.itemChanged.connect(self._item_changed)

        add = QPushButton(QIcon.fromTheme("list-add"), t("Kural ekle"))
        add.clicked.connect(self._new_rule)
        pick = QPushButton(QIcon.fromTheme("folder-open"), t("Klasör seç…"))
        pick.clicked.connect(self._pick_folder)
        rm = QPushButton(QIcon.fromTheme("list-remove"), t("Sil"))
        rm.clicked.connect(self._remove)
        btns = QHBoxLayout()
        for b in (add, pick, rm):
            b.setMinimumWidth(0)
            btns.addWidget(b)
        btns.addStretch(1)

        self.test_url = QLineEdit()
        self.test_url.setPlaceholderText(t("Bir adres yazın, hangi klasöre gideceğini görün: https://tr.wikipedia.org/wiki/…"))
        self.test_url.setClearButtonEnabled(True)
        self.test_url.setMinimumWidth(60)
        self.test_result = hint_label("")
        self.test_url.textChanged.connect(self._test)
        g = QGroupBox(t("Kuralı dene"))
        gl = QVBoxLayout(g)
        gl.addWidget(self.test_url)
        gl.addWidget(self.test_result)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(page_header(
            t("Site kuralları"),
            t("Belirli sitelerden gelen kayıtları otomatik olarak başka klasörlere yönlendirin. "
              "“wikipedia.org” yazarsanız tr.wikipedia.org gibi alt alan adları da eşleşir; "
              "birden fazla kural eşleşirse en özel olan kullanılır. Hücrelere çift tıklayarak düzenleyin.")))
        lay.addWidget(self.table, 1)
        lay.addLayout(btns)
        lay.addWidget(g)

    def _add_row(self, site: str, folder: str) -> int:
        self.table.blockSignals(True)
        i = self.table.rowCount()
        self.table.insertRow(i)
        s = QTableWidgetItem(site)
        s.setIcon(QIcon.fromTheme("globe", QIcon.fromTheme("internet-web-browser")))
        self.table.setItem(i, 0, s)
        f = QTableWidgetItem(folder)
        f.setIcon(QIcon.fromTheme("folder"))
        self.table.setItem(i, 1, f)
        self.table.blockSignals(False)
        return i

    def rules(self) -> list[dict]:
        out = []
        for i in range(self.table.rowCount()):
            site = (self.table.item(i, 0).text() if self.table.item(i, 0) else "").strip()
            folder = (self.table.item(i, 1).text() if self.table.item(i, 1) else "").strip()
            if site:
                out.append({"site": site, "folder": folder})
        return out

    def _item_changed(self, _item) -> None:
        self._save()

    def _save(self) -> None:
        self.ctl.update(rules=self.rules())
        self._test()

    def _new_rule(self) -> None:
        i = self._add_row("", self.ctl.cfg["folder"])
        self.table.setCurrentCell(i, 0)
        self.table.editItem(self.table.item(i, 0))

    def _pick_folder(self) -> None:
        i = self.table.currentRow()
        if i < 0:
            return
        cur = self.table.item(i, 1).text() if self.table.item(i, 1) else ""
        d = QFileDialog.getExistingDirectory(self, t("Klasör seç"), str(config.expand(cur or self.ctl.cfg["folder"])))
        if d:
            self.table.item(i, 1).setText(d.replace(str(Path.home()), "~", 1))

    def _remove(self) -> None:
        i = self.table.currentRow()
        if i >= 0:
            self.table.removeRow(i)
            self._save()

    def _test(self) -> None:
        url = self.test_url.text().strip()
        if not url:
            self.test_result.clear()
            return
        if "://" not in url:
            url = "https://" + url
        folder = core.match_rule(url, self.rules())
        if folder:
            self.test_result.setText(t("→ {folder}  (site kuralı)").format(folder=folder))
        else:
            self.test_result.setText(t("→ {folder}  (varsayılan klasör)").format(folder=self.ctl.cfg["folder"]))


# ---------------------------------------------------------------- Kısayollar

class ShortcutsPage(QWidget):
    def __init__(self):
        super().__init__()
        self.labels: dict[str, QLabel] = {}
        g = QGroupBox(t("Her programda (eklentisiz)"))
        f = compact_form(g)
        for desktop, label, _default in SHORTCUTS:
            val = QLabel()
            self.labels[desktop] = val
            f.addRow(wrapping_label(t(label) + ":"), val)
        f.addRow(hint_label(t("Bir metni fareyle seçip kısayola basmanız yeterli; kopyalamanız gerekmez. "
                              "Tarayıcı, PDF okuyucu ve metin düzenleyici dahil her yerde çalışır.")))
        open_kcm = QPushButton(QIcon.fromTheme("preferences-desktop-keyboard-shortcut"), t("Sistem Ayarları'nda değiştir…"))
        open_kcm.clicked.connect(self._open_kcm)
        f.addRow(open_kcm)

        g2 = QGroupBox(t("Tarayıcıda (Derkenar eklentisi)"))
        f2 = compact_form(g2)
        f2.addRow(wrapping_label(t("Seçimi veya sayfanın tamamını ayrı dosyaya kaydet:")), QLabel("<b>Alt+Shift+S</b>"))
        f2.addRow(wrapping_label(t("Seçimi veya sayfanın tamamını tek dosyaya ekle:")), QLabel("<b>Alt+Shift+A</b>"))
        f2.addRow(hint_label(t("Sağ tık menüsünde de “Derkenar” bulunur. Kısayolları değiştirmek için: "
                               "Brave'de <i>brave://extensions/shortcuts</i>, Firefox'ta "
                               "<i>about:addons → dişli simgesi → Eklenti kısayollarını yönet</i>.")))

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(page_header(t("Kısayollar"), t("Derkenar'ı klavyeden nasıl kullanacağınız.")))
        lay.addWidget(g)
        lay.addWidget(g2)
        lay.addStretch(1)
        self.refresh()

    def refresh(self) -> None:
        for desktop, _label, _default in SHORTCUTS:
            val = ""
            if shutil.which("kreadconfig6"):
                try:
                    val = subprocess.run(
                        ["kreadconfig6", "--file", "kglobalshortcutsrc", "--group", "services",
                         "--group", desktop, "--key", "_launch"],
                        capture_output=True, text=True, timeout=3).stdout.strip()
                except (OSError, subprocess.TimeoutExpired):
                    val = ""
            key = val.split(",")[0].replace("\\t", " / ").strip() if val else ""
            self.labels[desktop].setText(f"<b>{key}</b>" if key and key != "none"
                                         else t("<i>atanmamış (Sistem Ayarları'ndan atayın)</i>"))

    def showEvent(self, e):
        self.refresh()
        super().showEvent(e)

    @staticmethod
    def _open_kcm() -> None:
        try:
            subprocess.Popen(["systemsettings", "kcm_keys"])
        except FileNotFoundError:
            QDesktopServices.openUrl(QUrl("settings://kcm_keys"))


# ---------------------------------------------------------------- pencere

class MainWindow(QMainWindow):
    def __init__(self, ctl: Controller):
        super().__init__()
        self.ctl = ctl
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(QIcon.fromTheme("document-save-as"))
        self.setMinimumSize(MINIMUM_SIZE)
        self.resize(DEFAULT_SIZE)
        self._compact: bool | None = None

        self.nav = QListWidget()
        self.nav.setIconSize(QSize(20, 20))
        self.nav.setFrameShape(QFrame.Shape.NoFrame)
        self.nav.setSpacing(1)
        self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.stack = QStackedWidget()
        self.stack.setMinimumWidth(200)
        pages = [
            ("Kayıtlar", "view-history", HistoryPage(ctl), False),
            ("Ayarlar", "configure", SettingsPage(ctl), True),
            ("Site kuralları", "globe", RulesPage(ctl), True),
            ("Kısayollar", "preferences-desktop-keyboard-shortcut", ShortcutsPage(), True),
        ]
        self._titles: list[str] = []
        self._wraps: list[QVBoxLayout] = []
        for title, icon, page, scroll in pages:
            item = QListWidgetItem(QIcon.fromTheme(icon, QIcon.fromTheme("internet-web-browser")), t(title))
            item.setToolTip(t(title))
            item.setSizeHint(QSize(0, 32))
            self.nav.addItem(item)
            self._titles.append(t(title))
            wrap = QWidget()
            wl = QVBoxLayout(wrap)
            wl.addWidget(scrollable(page) if scroll else page)
            self._wraps.append(wl)
            self.stack.addWidget(wrap)
        self.nav.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.nav.setCurrentRow(0)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.VLine)
        sep.setFrameShadow(QFrame.Shadow.Sunken)
        central = QWidget()
        lay = QHBoxLayout(central)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self.nav)
        lay.addWidget(sep)
        lay.addWidget(self.stack, 1)
        self.setCentralWidget(central)
        self._apply_compact(DEFAULT_SIZE.width() < COMPACT_WIDTH)

    def _apply_compact(self, compact: bool) -> None:
        if compact == self._compact:
            return
        self._compact = compact
        for i in range(self.nav.count()):
            item = self.nav.item(i)
            has_icon = not item.icon().isNull()
            item.setText("" if compact and has_icon else (self._titles[i][:2] if compact else self._titles[i]))
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter if compact else
                                  Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.nav.setFixedWidth(46 if compact else 150)
        m = 8 if compact else 14
        for wl in self._wraps:
            wl.setContentsMargins(m, m, m, m)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._apply_compact(self.width() < COMPACT_WIDTH)

    def closeEvent(self, e):
        # pencere kapanınca program tepside çalışmaya devam eder (tepsi yoksa kapanır)
        from PyQt6.QtWidgets import QApplication, QSystemTrayIcon

        if not QSystemTrayIcon.isSystemTrayAvailable():
            e.accept()
            QApplication.quit()
            return
        e.ignore()
        self.hide()
