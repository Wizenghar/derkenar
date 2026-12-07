# Derkenar

Seçtiğiniz metni ya da tarayıcıdaki sayfanın tamamını, istediğiniz klasöre **temiz bir Markdown (.md) veya sade metin (.txt)** belgesi olarak kaydeder. Her kayıt ayrı bir dosyaya yazılabilir ya da tek bir dosyaya anlık olarak eklenebilir.

- **Eklentisiz:** herhangi bir programda metni fareyle seçip `Meta+S` tuşuna basın (kopyalamanız gerekmez).
- **Sayfanın tamamı:** tarayıcıda `Alt+Shift+S` ile kaydedilir (küçük bir eklenti gerekir). Menüler, reklamlar, yorumlar ve footer atılır.
- **Pano izleme:** açıksa, her `Ctrl+C` ile kopyaladığınız şey tek dosyaya anında eklenir. Parola yöneticisi kopyaları hiçbir zaman kaydedilmez.
- **Önizleme:** kaydetmeden önce başlığı, etiketleri, klasörü ve metni düzenleyebilirsiniz.
- **Site kuralları:** ör. `wikipedia.org` adresinden gelen kayıtlar otomatik olarak `~/Notlar/Vikipedi` klasörüne gider.
- **Görselleri yerel indirme:** Markdown kayıtlarında görseller belgenin yanındaki klasöre indirilir.
- **Türkçe / English:** arayüz, bildirimler ve kaydedilen belgelerdeki etiketler (Kaynak/Source vb.) seçilen dilde olur. *Ayarlar → Görünüm → Dil* veya tepsi menüsü → Dil. "Otomatik" sistem dilini kullanır. Eklenti tarayıcının dilini izler.
- **Küçülebilen arayüz:** pencere küçük (700×460) açılır ve 380×300'e kadar daraltılabilir. Dar pencerede sol menü simgelere iner, kayıt önizlemesi listenin altına geçer.

## Kurulum

```bash
cd ~/Projeler/derkenar
./install.sh
```

Betik şunları yapar:

1. Eksikse `wl-clipboard` ve `python-pyqt6` paketlerini kurar (sudo parolası istenebilir). Sistem PyQt6'sı KDE'nin Breeze görünümünü kullanır.
2. `~/.local/share/derkenar/venv` içine sistem paketlerini gören bir Python ortamı kurar.
3. Firefox ve Brave için tarayıcı köprüsünü (native host) kaydeder.
4. Uygulama menüsüne "Derkenar" girdisini ve otomatik başlatmayı ekler.
5. `Meta+S` ve `Meta+Shift+S` kısayollarını atar.
6. Tepsi uygulamasını başlatır.

Kısayollar hemen çalışmazsa oturumu kapatıp açın ya da *Sistem Ayarları → Klavye → Kısayollar* bölümünde "Derkenar" girdilerini kontrol edin.

Kaldırmak için `./uninstall.sh` çalıştırın. Kayıtlarınız ve ayarlarınız silinmez.

## Eklentiyi yükleme (sayfanın tamamını kaydetmek için)

### Brave / Chrome / Chromium
1. Adres çubuğuna `brave://extensions` yazın.
2. Sağ üstteki **Geliştirici modu**'nu açın.
3. **Paketlenmemiş öğe yükle** düğmesine tıklayıp `derkenar/extension` klasörünü seçin.

Eklenti kimliği sabittir (`kaojphbbnooepbdnhhfmjdgcgmomhgna`), köprü buna göre kuruludur.

### Firefox
Firefox imzasız eklentileri sadece geçici olarak yükleyebilir:
- **Hızlı deneme:** `about:debugging#/runtime/this-firefox` → **Geçici eklenti yükle** → `extension/manifest.json`. Firefox kapanınca eklenti kaldırılır.
- **Kalıcı kullanım (ücretsiz):** [addons.mozilla.org](https://addons.mozilla.org/developers/) üzerinden bir API anahtarı alın, ardından şu komutları çalıştırın:
  ```bash
  npx web-ext sign --channel=unlisted --source-dir extension \
      --api-key=KULLANICI --api-secret=GIZLI
  ```
  Oluşan `.xpi` dosyasını Firefox'a sürükleyip bırakın. "Unlisted" seçeneğiyle eklenti mağazada yayınlanmaz, sadece imzalanır.

## Kullanım

| Ne | Nasıl |
|---|---|
| Seçimi ayrı dosyaya kaydet (her programda) | Metni seç → `Meta+S` |
| Seçimi tek dosyaya ekle (her programda) | Metni seç → `Meta+Shift+S` |
| Sayfayı/seçimi ayrı dosyaya kaydet (tarayıcı) | `Alt+Shift+S` veya sağ tık → Derkenar |
| Sayfayı/seçimi tek dosyaya ekle (tarayıcı) | `Alt+Shift+A` veya sağ tık → Derkenar |
| Kopyaladığım her şeyi kaydet | Tepsi menüsü → Pano izleme |
| Ayarlar, kayıt geçmişi, site kuralları | Tepsi simgesine tıklayın (veya menüden "Derkenar") |

Terminalden: `derkenar save [--mode file|append] [--clipboard]`, `derkenar tray`, `derkenar show`.

### Biçimler
- **Markdown:** başlıklar (`#`), listeler, bağlantılar, kalın/italik yazılar ve tablolar korunur. En üstte YAML bilgisi (başlık, adres, tarih, etiketler) yer alır; Obsidian ile uyumludur.
- **Sade metin:** biçim işaretleri, bağlantı adresleri ve görseller kaldırılır, sadece okunur paragraflar kalır.
- **Temiz / Ham:** Temiz modda sadece makale gövdesi alınır. Ham modda sayfadaki tüm görünen metin alınır; bu mod, temiz modun bir şeyi kaçırdığı sayfalar için kullanılabilir.

## Dosyalar
- Ayarlar: `~/.config/derkenar/config.toml`
- Kayıt geçmişi: `~/.local/share/derkenar/history.jsonl`
- Testler: `~/.local/share/derkenar/venv/bin/python -m unittest discover -s tests`

## Bilinen sınırlar
- Seçimi kaydetme, Wayland'daki birincil seçimi okur (`wl-paste --primary`). Bazı programlar (ör. bazı Electron uygulamaları) birincil seçimi desteklemez; bu programlarda metni kopyalayıp `derkenar save --clipboard` kullanın.
- KDE kısayoluyla kaydedilen seçimlerde kaynak adresi her zaman bilinemez. Firefox'tan kopyalanan içerikte adres genelde bulunur. Adresin kesin kaydedilmesi için eklentiyi kullanın.
- Wayland'de önizleme penceresi bazen odak almadan açılabilir; pencereye bir kez tıklamanız yeterli.

## Lisans
[MIT](LICENSE)
