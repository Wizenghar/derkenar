"""Basit çeviri: kaynak metinler Türkçedir, İngilizce karşılıklar EN sözlüğündedir.

Dil seçimi: ayarlardaki "language" (auto | tr | en). "auto" sistem dilini kullanır
(Türkçe değilse İngilizce). DERKENAR_LANG ortam değişkeni her şeyi geçersiz kılar.
"""

from __future__ import annotations

import os

LANGUAGES = [("auto", "Otomatik (sistem dili)"), ("tr", "Türkçe"), ("en", "English")]

_current: str | None = None


def system_language() -> str:
    for var in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        val = os.environ.get(var, "")
        if val:
            return "tr" if val.lower().startswith("tr") else "en"
    return "en"


def resolve(setting: str) -> str:
    forced = os.environ.get("DERKENAR_LANG", "")
    if forced in ("tr", "en"):
        return forced
    return setting if setting in ("tr", "en") else system_language()


def set_language(setting: str) -> None:
    global _current
    _current = resolve(setting)


def current() -> str:
    global _current
    if _current is None:
        from . import config

        _current = resolve(config.load().get("language", "auto"))
    return _current


def t(text: str) -> str:
    if current() == "tr":
        return text
    return EN.get(text, text)


EN: dict[str, str] = {
    # genel / çekirdek
    "Kayıt": "Note",
    "seçim": "selection",
    "sayfa": "page",
    "pano": "clipboard",
    "Kaynak": "Source",
    "Tarih": "Date",
    "Etiketler": "Tags",
    "_dosyalar": "_files",
    "notlar": "notes",
    # yakalama / cli / host
    "wl-paste bulunamadı. 'sudo pacman -S wl-clipboard' ile kurun.":
        "wl-paste not found. Install it with 'sudo pacman -S wl-clipboard'.",
    "Derkenar: hata": "Derkenar: error",
    "Seçim yok. Sayfanın tamamı için tarayıcıda Alt+Shift+S kullanın.":
        "Nothing selected. Use Alt+Shift+S in the browser to save the whole page.",
    "Derkenar: kaydedilemedi": "Derkenar: could not save",
    "Kaydedildi": "Saved",
    "bilinmeyen hata": "unknown error",
    "bilinmeyen komut": "unknown command",
    "geçersiz mesaj": "invalid message",
    "Sayfada kaydedilecek içerik bulunamadı.": "No content to save was found on the page.",
    "Seçili metni veya sayfayı klasöre kaydeder.": "Saves selected text or a web page to a folder.",
    "seçili metni kaydet": "save the selected text",
    "file: ayrı dosya, append: tek dosyaya ekle (varsayılan: ayarlardaki)":
        "file: separate file, append: add to a single file (default: from settings)",
    "seçim yerine panodaki içeriği kaydet": "save the clipboard content instead of the selection",
    "tepsi uygulamasını başlat": "start the tray application",
    "ana pencereyi aç": "open the main window",
    "{app} zaten çalışıyor; pencere açıldı.": "{app} is already running; window opened.",
    # pano izleme / denetleyici
    "Pano izleme durdu ({code}).": "Clipboard monitoring stopped ({code}).",
    "Pano izleme kapatıldı": "Clipboard monitoring turned off",
    "Kaydedilemedi": "Could not save",
    "Kaydedilecek metin bulunamadı.": "No text to save was found.",
    # tepsi
    "Ana pencereyi aç": "Open main window",
    "Varsayılan kayıt şekli": "Default save mode",
    "Ayrı dosya": "Separate file",
    "Tek dosyaya ekle": "Add to single file",
    "Biçim": "Format",
    "Markdown (.md)": "Markdown (.md)",
    "Sade metin (.txt)": "Plain text (.txt)",
    "İçerik": "Content",
    "Temiz (sadece makale)": "Clean (article only)",
    "Ham (tüm metin)": "Raw (all text)",
    "Pano izleme (her Ctrl+C'yi ekle)": "Clipboard monitoring (add every Ctrl+C)",
    "Kaydetmeden önce önizle": "Preview before saving",
    "Kayıt klasörünü aç": "Open save folder",
    "Dil": "Language",
    "Çıkış": "Quit",
    " — pano izleniyor": " — monitoring clipboard",
    # ana pencere: ortak
    "Klasör seç": "Choose folder",
    "Klasör seç…": "Choose folder…",
    # Kayıtlar
    "Kayıtlar": "Saved",
    "Son kaydettikleriniz. Çift tıklayarak dosyayı açabilirsiniz.":
        "Your recent saves. Double-click to open a file.",
    "Kayıtlarda ara (başlık, site, içerik)…": "Search saves (title, site, content)…",
    "Yenile": "Refresh",
    "Kayıt klasörü": "Save folder",
    "Başlık": "Title",
    "Tür": "Type",
    "Site": "Site",
    "Seçim": "Selection",
    "Sayfa": "Page",
    "Pano": "Clipboard",
    "Eklendi": "Appended",
    "Dosyayı aç": "Open file",
    "Klasörde göster": "Show in folder",
    "Henüz kayıt yok.\n\nBir metni seçip Meta+S'ye basın ya da tarayıcıda Alt+Shift+S ile sayfanın tamamını kaydedin.":
        "Nothing saved yet.\n\nSelect some text and press Meta+S, or press Alt+Shift+S in the browser to save the whole page.",
    # Ayarlar
    "Ayarlar": "Settings",
    "Değişiklikler anında kaydedilir.": "Changes are saved immediately.",
    "Kayıt yeri": "Save location",
    "Varsayılan klasör:": "Default folder:",
    "Ekleme dosyası:": "Append file:",
    "Tek dosyaya ekleme modunda kayıtlar bu dosyaya (.md veya .txt) eklenir. Siteye özel klasörler için Site kuralları sayfasına bakın.":
        "In single-file mode, saves are appended to this file (.md or .txt). See the Site rules page for per-site folders.",
    "Kayıt biçimi": "Save format",
    "Varsayılan kayıt şekli:": "Default save mode:",
    "Biçim:": "Format:",
    "Sayfa içeriği:": "Page content:",
    "Markdown (.md): başlık, liste ve bağlantılar korunur": "Markdown (.md): keeps headings, lists and links",
    "Sade metin (.txt): biçim işaretleri olmadan": "Plain text (.txt): no formatting marks",
    "Temiz: menü, reklam, yorum ve footer atılır": "Clean: removes menus, ads, comments and footers",
    "Ham: sayfadaki tüm metin": "Raw: all text on the page",
    "Seçenekler": "Options",
    "Belgeye kaynak bilgisi ekle (başlık, adres, tarih)": "Add source info to the document (title, address, date)",
    "Kaydetmeden önce önizleme penceresi göster": "Show a preview window before saving",
    "Pano kayıtlarında da önizleme göster": "Also preview clipboard saves",
    "Görselleri yerel klasöre indir (sadece Markdown)": "Download images to a local folder (Markdown only)",
    "Pano izleme": "Clipboard monitoring",
    "Pano izlemeyi aç: her Ctrl+C ekleme dosyasına anında yazılır":
        "Monitor the clipboard: every Ctrl+C is written to the append file immediately",
    "Bundan kısa kopyaları atla:": "Skip copies shorter than:",
    " karakter": " characters",
    "Parola yöneticilerinden (KeePassXC vb.) yapılan kopyalamalar hiçbir zaman kaydedilmez.":
        "Copies from password managers (KeePassXC etc.) are never saved.",
    "Görünüm": "Appearance",
    "Dil:": "Language:",
    "Otomatik (sistem dili)": "Automatic (system language)",
    # Site kuralları
    "Site kuralları": "Site rules",
    "Site (alan adı)": "Site (domain)",
    "Klasör": "Folder",
    "Kural ekle": "Add rule",
    "Sil": "Remove",
    "Bir adres yazın, hangi klasöre gideceğini görün: https://tr.wikipedia.org/wiki/…":
        "Type an address to see which folder it goes to: https://en.wikipedia.org/wiki/…",
    "Kuralı dene": "Test rules",
    "Belirli sitelerden gelen kayıtları otomatik olarak başka klasörlere yönlendirin. “wikipedia.org” yazarsanız tr.wikipedia.org gibi alt alan adları da eşleşir; birden fazla kural eşleşirse en özel olan kullanılır. Hücrelere çift tıklayarak düzenleyin.":
        "Automatically send saves from certain sites to other folders. “wikipedia.org” also matches subdomains such as en.wikipedia.org; if several rules match, the most specific one wins. Double-click a cell to edit.",
    "→ {folder}  (site kuralı)": "→ {folder}  (site rule)",
    "→ {folder}  (varsayılan klasör)": "→ {folder}  (default folder)",
    # Kısayollar
    "Kısayollar": "Shortcuts",
    "Derkenar'ı klavyeden nasıl kullanacağınız.": "How to use Derkenar from the keyboard.",
    "Her programda (eklentisiz)": "In any application (no extension)",
    "Seçimi ayrı dosyaya kaydet": "Save selection to a separate file",
    "Seçimi tek dosyaya ekle": "Add selection to the single file",
    "Bir metni fareyle seçip kısayola basmanız yeterli; kopyalamanız gerekmez. Tarayıcı, PDF okuyucu ve metin düzenleyici dahil her yerde çalışır.":
        "Just select text with the mouse and press the shortcut; no need to copy. Works everywhere, including browsers, PDF readers and text editors.",
    "Sistem Ayarları'nda değiştir…": "Change in System Settings…",
    "Tarayıcıda (Derkenar eklentisi)": "In the browser (Derkenar extension)",
    "Seçimi veya sayfanın tamamını ayrı dosyaya kaydet:": "Save selection or whole page to a separate file:",
    "Seçimi veya sayfanın tamamını tek dosyaya ekle:": "Add selection or whole page to the single file:",
    "Sağ tık menüsünde de “Derkenar” bulunur. Kısayolları değiştirmek için: Brave'de <i>brave://extensions/shortcuts</i>, Firefox'ta <i>about:addons → dişli simgesi → Eklenti kısayollarını yönet</i>.":
        "“Derkenar” is also in the right-click menu. To change the shortcuts: in Brave <i>brave://extensions/shortcuts</i>, in Firefox <i>about:addons → gear icon → Manage Extension Shortcuts</i>.",
    "<i>atanmamış (Sistem Ayarları'ndan atayın)</i>": "<i>not assigned (assign in System Settings)</i>",
    # önizleme
    "Derkenar — Önizleme": "Derkenar — Preview",
    "virgülle ayırın: araştırma, iş, okunacak": "comma-separated: research, work, to-read",
    "  ·  <i>site kuralı uygulandı</i>": "  ·  <i>site rule applied</i>",
    "Başlık:": "Title:",
    "Etiketler:": "Tags:",
    "Klasör:": "Folder:",
    "Kayıt:": "Save as:",
    "Kaynak:": "Source:",
    "Ctrl+Enter: Kaydet  ·  Esc: İptal": "Ctrl+Enter: Save  ·  Esc: Cancel",
    "Kaydet": "Save",
    "İptal": "Cancel",
    "Kayıt klasörü seç": "Choose save folder",
    "Biçimi değiştir": "Change format",
    "Metinde yaptığınız düzenlemeler biçim değişince sıfırlanacak. Devam edilsin mi?":
        "Your edits to the text will be lost when the format changes. Continue?",
}
