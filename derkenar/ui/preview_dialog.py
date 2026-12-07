"""Kaydetmeden önce önizleme ve düzenleme penceresi."""

from __future__ import annotations

from copy import copy

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QFontDatabase, QIcon, QKeySequence, QShortcut
from PyQt6.QtWidgets import (QBoxLayout, QComboBox, QDialog, QDialogButtonBox, QFileDialog,
                             QFormLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                             QPlainTextEdit, QSizePolicy, QToolButton, QVBoxLayout, QWidget)

from .. import config, core
from ..i18n import t

DEFAULT_SIZE = QSize(530, 450)     # önceki 760x640 boyutunun ~%70'i
MINIMUM_SIZE = QSize(340, 280)


class PreviewDialog(QDialog):
    def __init__(self, prep: core.Prepared, cfg: dict, parent=None):
        super().__init__(parent)
        self.prep = copy(prep)
        self.cfg = cfg
        self._rendering = False
        self._edited = False
        self.setWindowTitle(t("Derkenar — Önizleme"))
        self.setWindowIcon(QIcon.fromTheme("document-save-as"))
        self.setMinimumSize(MINIMUM_SIZE)
        self.resize(DEFAULT_SIZE)

        self.title = QLineEdit(prep.title)
        self.tags = QLineEdit(", ".join(prep.tags))
        self.tags.setPlaceholderText(t("virgülle ayırın: araştırma, iş, okunacak"))
        self.folder = QLineEdit(prep.folder)
        for w in (self.title, self.tags, self.folder):
            w.setMinimumWidth(60)
        browse = QToolButton(icon=QIcon.fromTheme("folder-open"))
        browse.setToolTip(t("Klasör seç"))
        browse.clicked.connect(self._browse)
        folder_row = QWidget()
        fl = QHBoxLayout(folder_row)
        fl.setContentsMargins(0, 0, 0, 0)
        fl.addWidget(self.folder, 1)
        fl.addWidget(browse)

        rule = core.match_rule(prep.url, cfg["rules"])
        source = prep.url or {"clipboard": t("Pano"), "shortcut": t("Seçim")}.get(prep.source, "")
        text = f"<a href='{prep.url}'>{core.site_of(prep.url)}</a>" if prep.url else source
        if rule:
            text += t("  ·  <i>site kuralı uygulandı</i>")
        src_label = QLabel(text)
        src_label.setOpenExternalLinks(True)
        src_label.setToolTip(prep.url)
        src_label.setWordWrap(True)
        src_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

        self.mode = self._combo([("Ayrı dosya", "file", "document-new"), ("Tek dosyaya ekle", "append", "list-add")])
        self.mode.setCurrentIndex(0 if prep.mode == "file" else 1)
        self.fmt = self._combo([("Markdown (.md)", "md", ""), ("Sade metin (.txt)", "txt", "")])
        self.fmt.setCurrentIndex(0 if prep.fmt == "md" else 1)
        self.fmt.currentIndexChanged.connect(self._fmt_changed)
        opts = QWidget()
        self.opts_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight, opts)
        self.opts_layout.setContentsMargins(0, 0, 0, 0)
        self.opts_layout.addWidget(self.mode, 1)
        self.opts_layout.addWidget(self.fmt, 1)

        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.addRow(t("Başlık:"), self.title)
        form.addRow(t("Etiketler:"), self.tags)
        form.addRow(t("Klasör:"), folder_row)
        form.addRow(t("Kayıt:"), opts)
        form.addRow(t("Kaynak:"), src_label)

        self.editor = QPlainTextEdit(prep.content)
        self.editor.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.editor.setMinimumHeight(60)
        self.editor.textChanged.connect(self._on_edit)

        self.hint = QLabel(t("Ctrl+Enter: Kaydet  ·  Esc: İptal"))
        self.hint.setEnabled(False)
        buttons = QDialogButtonBox()
        save = buttons.addButton(t("Kaydet"), QDialogButtonBox.ButtonRole.AcceptRole)
        save.setIcon(QIcon.fromTheme("document-save"))
        save.setDefault(True)
        buttons.addButton(t("İptal"), QDialogButtonBox.ButtonRole.RejectRole).setIcon(QIcon.fromTheme("dialog-cancel"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        bottom = QHBoxLayout()
        bottom.addWidget(self.hint)
        bottom.addStretch(1)
        bottom.addWidget(buttons)

        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(self.editor, 1)
        lay.addLayout(bottom)

        for seq in ("Ctrl+Return", "Ctrl+Enter"):
            QShortcut(QKeySequence(seq), self, activated=self.accept)
        self.title.returnPressed.connect(self.accept)
        self.tags.returnPressed.connect(self.accept)

    @staticmethod
    def _combo(items) -> QComboBox:
        c = QComboBox()
        c.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        c.setMinimumContentsLength(8)
        for label, value, icon in items:
            c.addItem(QIcon.fromTheme(icon) if icon else QIcon(), t(label), value)
        return c

    def resizeEvent(self, e):
        super().resizeEvent(e)
        narrow = self.width() < 440
        self.opts_layout.setDirection(QBoxLayout.Direction.TopToBottom if narrow else QBoxLayout.Direction.LeftToRight)
        self.hint.setVisible(self.width() >= 400)

    def show_on_top(self) -> None:
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.show()
        self.raise_()
        self.activateWindow()
        self.title.setFocus()
        self.title.selectAll()

    def _browse(self) -> None:
        start = str(config.expand(self.folder.text()))
        d = QFileDialog.getExistingDirectory(self, t("Kayıt klasörü seç"), start)
        if d:
            self.folder.setText(d)

    def _on_edit(self) -> None:
        if not self._rendering:
            self._edited = True

    def _fmt_changed(self) -> None:
        if self._edited:
            ans = QMessageBox.question(
                self, t("Biçimi değiştir"),
                t("Metinde yaptığınız düzenlemeler biçim değişince sıfırlanacak. Devam edilsin mi?"))
            if ans != QMessageBox.StandardButton.Yes:
                self.fmt.blockSignals(True)
                self.fmt.setCurrentIndex(0 if self.prep.fmt == "md" else 1)
                self.fmt.blockSignals(False)
                return
        self.prep.fmt = self.fmt.currentData()
        self.prep.rerender()
        self._rendering = True
        self.editor.setPlainText(self.prep.content)
        self._rendering = False
        self._edited = False

    def result_prepared(self) -> core.Prepared:
        p = copy(self.prep)
        p.title = self.title.text().strip() or p.title
        p.tags = [x.strip() for x in self.tags.text().split(",") if x.strip()]
        p.folder = self.folder.text().strip() or p.folder
        p.mode = self.mode.currentData()
        p.fmt = self.fmt.currentData()
        p.content = self.editor.toPlainText()
        return p
